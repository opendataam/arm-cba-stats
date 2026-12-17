"""Additive hierarchy of series within one source table.

CBA tables list aggregates and their components as flat rows: an aggregate may precede its components
(international investment position, external debt) or follow them (loans by region, SME loans), and the
balance of payments interleaves net, credit and debit rows. Labels do not reliably encode the tree, so it
is inferred from the values: a row is the parent of a contiguous run of rows directly above or below it
when it equals their sum in every informative period. Deeper groups are found first and collapsed into
their parent, so the run of an upper level consists of complete subtrees.
"""

from __future__ import annotations

import re
from collections import defaultdict

import numpy as np

from .series_meta import normalize

ADDITIVE_KINDS = {"monetary_amount", "count"}
MAX_CHILDREN = 60
WINDOW = 40
MIN_MATCHED_PERIODS = 3
MIN_MATCH_SHARE = 0.8  # source totals do not always add up; the share is kept in series_breakdown
SELECT_MATCH_SHARE = 0.95

# Interleaved breakdowns whose rows form one tree per dimension value: net, credit and debit entries of the
# balance of payments, its financial assets and liabilities, and the kinds of change in the investment position.
DIMENSIONS = {
    "cba_273": [(re.compile(r",\s*(net|credit|debit),\s*usd$"), None),
                (re.compile(r"net (acquisition of )?financial assets"), "assets"),
                (re.compile(r"net (incurrence of )?liabilities"), "liabilities")],
    "cba_47": [(re.compile(r",\s*(operation|other value change|change of exchange rate|price change),\s*usd$"), None)],
}
# Rows that annotate or balance other rows and are not additive components.
MEMO = re.compile(r"^(memorandum|of which|including|incl\.|in which|tourism-related services|net lending)\b")


def dimension(dataset_id: str, label: str) -> str:
    for pattern, key in DIMENSIONS.get(dataset_id, []):
        if match := pattern.search(label):
            return key or match.group(1)
    return ""


def is_memo(label: str) -> bool:
    """Memorandum and 'of which' rows annotate another row and are not additive components."""
    return any(MEMO.match(part.strip()) for part in re.split(r"\s+/\s+", normalize(label)))


def stem(label: str, dataset_id: str) -> str:
    text = normalize(label)
    for pattern, key in DIMENSIONS.get(dataset_id, []):
        text = pattern.sub(f" {key} " if key else "", text)
    text = re.sub(r"[\s,]*(\(%\)|%|mln|million|thousand|th\S*sand|units?)?[\s,]*(usd|amd|eur|piece)?\s*$", "", text)
    return re.sub(r"\W+", "", text)


def decimals(values: np.ndarray) -> int:
    nonzero = values[np.isfinite(values) & (values != 0)]
    if not len(nonzero):
        return 6
    places = [min(len(f"{abs(value):.6f}".rstrip("0").split(".")[1]), 6) for value in nonzero[:200]]
    return int(np.median(places))


def workbook_dimension(labels: list[str]) -> list[str] | None:
    """The trailing label component of a workbook table when it is a small recurring breakdown."""
    tails = [re.split(r"\s+/\s+", label)[-1] if " / " in label else None for label in labels]
    if None in tails:
        return None
    counts = defaultdict(int)
    for tail in tails:
        counts[tail] += 1
    if 2 <= len(counts) <= 8 and len(labels) >= 3 * len(counts) and min(counts.values()) >= 2:
        return tails
    return None


class Group:
    """Rows of one table that may form a single additive tree."""

    def __init__(self, ids: list[str], matrix: np.ndarray, valid: np.ndarray, stems: list[str]):
        self.ids = ids
        self.values = matrix  # rows x periods, NaN where the row has no observation
        # A period is checked only inside the parent's compiled range (no leading or trailing zero) and when at
        # least one component is compiled: a breakdown introduced in 2019 says nothing about its total in 2010.
        self.valid = valid
        self.stems = stems  # labels without unit and punctuation, for attaching all-zero rows
        self.decimals = [decimals(row) for row in matrix]
        # Decimal places per value: the row's usual places, or none for a whole value of a row that usually has
        # decimals. Statistical overview editions store the same table in whole units or with decimals, so one
        # series mixes both and its rounded months need the tolerance of units.
        filled = np.nan_to_num(matrix)
        whole = np.isfinite(matrix) & (filled != 0) & (np.abs(filled - np.round(filled)) < 5e-7)
        self.places = np.where(whole, 0, np.array(self.decimals, dtype=int)[:, None])
        self.zero = ~(np.nan_to_num(matrix) != 0).any(axis=1)
        self.sign: dict[int, int] = {}  # -1 for a subtracted component (imports in net exports)

    def tolerance(self, parent: int, run: list[int]) -> np.ndarray:
        """Per period: the rounding of the parent and every component at the fewest decimal places among them."""
        places = self.places[[parent, *run]].min(axis=0)
        return (len(run) + 1) * 0.5 * 10.0 ** -places

    def extends(self, parent: int, node: int) -> bool:
        return bool(self.stems[parent]) and self.stems[node] != self.stems[parent] \
            and self.stems[node].startswith(self.stems[parent])

    def matches(self, parent: int, run: list[int], after: bool, signs: list[int] | None = None) -> float | None:
        """Share of informative periods in which the parent equals the sum of the run, if acceptable."""
        fit = self.fit(parent, run, after, signs)
        return fit[0] if fit else None

    def refine_signs(self, parent: int, run: list[int], after: bool, signs: list[int],
                     fit: tuple[float, int]) -> tuple[list[int], float]:
        """Subtract a component when that makes the sum hold in at least MIN_MATCHED_PERIODS more periods.

        A component published as a positive amount but subtracted from its total ("Securities issued by the
        CBA (-)" in net domestic assets) shows its sign only where it is not zero; when it is zero in most periods,
        the sum with a plus sign holds in enough of them to be accepted.
        """
        share, close = fit
        for index, node in enumerate(run):
            if share >= 1.0 or self.zero[node]:
                continue
            flipped = [-sign if position == index else sign for position, sign in enumerate(signs)]
            better = self.fit(parent, run, after, flipped)
            if better and better[1] >= close + MIN_MATCHED_PERIODS:
                signs, (share, close) = flipped, better
        return signs, share

    def fit(self, parent: int, run: list[int], after: bool,
            signs: list[int] | None = None) -> tuple[float, int] | None:
        """Share and number of informative periods in which the parent equals the signed sum of the run."""
        nonzero = [position for position, node in enumerate(run) if not self.zero[node]]
        if not nonzero:
            return None
        # All-zero rows fit any sum: at the far end of a run they are accepted only when the label confirms them.
        far = run[nonzero[-1] + 1:] if after else run[:nonzero[0]]
        if not all(self.extends(parent, node) for node in far):
            return None
        # A component without a value in a period (not published) counts as zero.
        children = self.values[run]
        target = self.values[parent]
        compiled = self.valid[[node for node in run if not self.zero[node]]].any(axis=0)
        observed = np.isfinite(children).any(axis=0) & np.isfinite(target) & self.valid[parent] & compiled
        weights = np.array(signs or [1] * len(run), dtype=float)[:, None]
        total = (np.nan_to_num(children) * weights).sum(axis=0)
        tolerance = self.tolerance(parent, run) + 1e-9 * np.abs(target)
        informative = observed & ((target != 0) | (total != 0))
        checked = int(informative.sum())
        if checked < MIN_MATCHED_PERIODS:
            return None
        close = (np.abs(target - total) <= tolerance) & informative
        share = close.sum() / checked
        required = 1.0 if len(nonzero) == 1 else MIN_MATCH_SHARE
        if int((close & (target != 0)).sum()) >= MIN_MATCHED_PERIODS and share >= required:
            return float(share), int(close.sum())
        return None

    def absorb_zeros(self, nodes: list[int], parent: int, after: bool, parents: dict[int, tuple[int, int]],
                     breakdown: int) -> None:
        """Attach adjacent all-zero rows whose label extends the parent's label (zero items of a breakdown)."""
        while True:
            edge = nodes.index(parent) + (1 if after else -1)
            if not 0 <= edge < len(nodes):
                return
            node = nodes[edge]
            if not self.zero[node] or not self.extends(parent, node):
                return
            parents[node] = (parent, breakdown)
            nodes.remove(node)

    def sweep(self, nodes: list[int], parents: dict[int, tuple[int, int]], breakdowns: dict[int, int],
              after: bool) -> bool:
        """Collapse every parent with the closest, shortest matching run of complete subtrees.

        Aggregates listed before their components are processed from the end of the table and aggregates
        listed after them from the start, so that the run of each parent already consists of finished groups.
        A parent that already has components may take a further adjacent run: an alternative breakdown of the
        same total (transport by type and by mode, money by sources and by uses).
        """
        changed = False
        for parent in (list(reversed(nodes)) if after else list(nodes)):
            if parent not in nodes:
                continue
            position = nodes.index(parent)
            best = None  # (share, run, signs)
            for size in range(1 if parent not in breakdowns else 2, MAX_CHILDREN + 1):
                run = nodes[position + 1:position + 1 + size] if after else nodes[max(position - size, 0):position]
                if len(run) < size:
                    break
                # A difference is accepted only for a net row listed before its two components (net exports,
                # assets less liabilities); after them, "air = transport - sea" would turn a total into a component.
                for signs in ([1] * size, [1, -1]) if size == 2 and after else ([1] * size,):
                    fit = self.fit(parent, run, after, signs)
                    if fit is None:
                        continue
                    signs, share = self.refine_signs(parent, run, after, signs, fit)
                    if best is None or share > best[0]:
                        best = (share, run, signs)
                if best and best[0] == 1.0:
                    break
            if best:
                _, run, signs = best
                breakdowns[parent] = breakdowns.get(parent, 0) + 1
                for child, sign in zip(run, signs):
                    parents[child] = (parent, breakdowns[parent])
                    if sign < 0:
                        self.sign[child] = sign
                nodes[:] = [node for node in nodes if node not in set(run)]
                self.absorb_zeros(nodes, parent, after, parents, breakdowns[parent])
                changed = True
        return changed

    def attach_zero_rows(self, parents: dict[int, tuple[int, int]]) -> None:
        """Place remaining all-zero leaf rows under the preceding row whose label they extend.

        Only an all-zero row or an aggregate whose sum is already verified can take them: an all-zero child
        must not turn a non-zero row into an aggregate that does not add up.
        """
        aggregates = {parent for parent, _ in parents.values()}
        for node in range(len(self.ids)):
            if not self.zero[node] or node in aggregates:
                continue
            current = parents.get(node, (None, 0))[0]
            for candidate in range(node - 1, -1, -1):
                if self.extends(candidate, node):
                    between = range(candidate + 1, node)
                    if (self.zero[candidate] or candidate in aggregates) \
                            and (current is None or parents.get(candidate, (None, 0))[0] == current) \
                            and all(self.extends(candidate, other) for other in between):
                        parents[node] = (candidate, 1)
                    break

    def select(self, parent: int, window: list[int], after: bool) -> list[int] | None:
        """Components of a parent among nearby rows that are not adjacent.

        Rows of an incomplete breakdown (two of several insurance services) or of a supplementary item can sit
        between the components of an aggregate. A least-squares fit over all informative periods selects the
        rows whose sum equals the parent; it is accepted only when the weights are exactly 0 or 1, the row next
        to the parent is selected, and the sum then matches in every period.
        """
        target = self.values[parent]
        candidates = [node for node in window if not self.zero[node]]
        if not candidates:
            return None
        block = self.values[candidates]
        periods = np.isfinite(block).any(axis=0) & np.isfinite(target) & self.valid[parent] & self.valid[candidates].any(axis=0) \
            & (target != 0)
        limit = int(periods.sum()) - 2
        if limit < 2:
            return None
        candidates = candidates[:limit] if after else candidates[-limit:]
        block = np.nan_to_num(self.values[candidates][:, periods])
        weights = np.linalg.lstsq(block.T, target[periods], rcond=None)[0]
        rounded = np.round(weights)
        if np.abs(weights - rounded).max() > 0.02 or not set(rounded.tolist()) <= {0.0, 1.0}:
            return None
        chosen = [node for node, weight in zip(candidates, rounded) if weight == 1.0]
        nearest = candidates[0] if after else candidates[-1]
        if len(chosen) < 2 or nearest not in chosen or (self.matches(parent, chosen, after) or 0) < SELECT_MATCH_SHARE:
            return None
        return chosen

    def fallback(self, nodes: list[int], parents: dict[int, tuple[int, int]], breakdowns: dict[int, int]) -> bool:
        changed = False
        for after in (True, False):
            for parent in (range(len(self.ids) - 1, -1, -1) if after else range(len(self.ids))):
                if parent in breakdowns or self.zero[parent]:
                    continue
                ancestors, node = set(), parent
                while node in parents:
                    node = parents[node][0]
                    ancestors.add(node)
                window = [node for node in nodes if node not in ancestors and node != parent
                          and (node > parent if after else node < parent)][:WINDOW] if after else \
                    [node for node in nodes if node not in ancestors and node != parent and node < parent][-WINDOW:]
                chosen = self.select(parent, window, after)
                if chosen:
                    breakdowns[parent] = 1
                    for child in chosen:
                        parents[child] = (parent, 1)
                    nodes[:] = [node for node in nodes if node not in set(chosen)]
                    changed = True
        return changed

    def evidence(self, parent: int, children: list[int]) -> tuple[int, int, float | None]:
        """Informative periods, periods in which the parent equals the sum, and the largest difference."""
        target = self.values[parent]
        block = self.values[children]
        nonzero = [node for node in children if not self.zero[node]] or children
        compiled = self.valid[nonzero].any(axis=0)
        observed = np.isfinite(block).any(axis=0) & np.isfinite(target) & self.valid[parent] & compiled
        weights = np.array([self.sign.get(child, 1) for child in children], dtype=float)[:, None]
        total = (np.nan_to_num(block) * weights).sum(axis=0)
        informative = observed & ((target != 0) | (total != 0))
        difference = np.abs(target - total)
        close = (difference <= self.tolerance(parent, children) + 1e-9 * np.abs(target)) & informative
        largest = float(difference[informative].max()) if informative.any() else None
        return int(informative.sum()), int(close.sum()), largest

    def collapse(self) -> dict[int, tuple[int, int]]:
        """Return child index -> (parent index, breakdown number)."""
        nodes = list(range(len(self.ids)))
        parents: dict[int, tuple[int, int]] = {}
        breakdowns: dict[int, int] = {}
        while True:
            while self.sweep(nodes, parents, breakdowns, after=True) | self.sweep(nodes, parents, breakdowns, after=False):
                pass
            if not self.fallback(nodes, parents, breakdowns):
                break
        self.attach_zero_rows(parents)
        return parents


def infer_hierarchy(series: list[dict], observations: list[dict],
                    units: dict[str, dict]) -> tuple[dict[str, dict], list[dict]]:
    """Return per-series hierarchy fields and one evidence record per breakdown of an aggregate."""
    values: dict[str, dict] = defaultdict(dict)
    statuses: dict[str, dict] = defaultdict(dict)
    for observation in observations:
        key = observation["period_date"] or observation["period_label"]
        values[observation["series_id"]][key] = observation["value"] * observation.get("scale_factor", 1.0)
        statuses[observation["series_id"]][key] = observation.get("value_status", "reported")
    tables: dict[tuple, list[dict]] = defaultdict(list)
    for record in series:
        unit = units.get(record.get("unit_code") or "", {})
        if record.get("measure_code") == "value" and unit.get("value_kind") in ADDITIVE_KINDS:
            tables[(record["dataset_id"], record["table_key"], record.get("frequency"), record["unit_code"])].append(record)
    parent_of: dict[str, tuple[str, int]] = {}
    breakdowns: list[dict] = []
    subtracted: set[str] = set()
    for (dataset_id, _, _, _), records in tables.items():
        records.sort(key=lambda record: (record["table_index"], record["row_index"]))
        records = [record for record in records if not is_memo(record["label_en"] or "")]
        labels = [normalize(record["label_en"] or "") for record in records]
        if dataset_id in DIMENSIONS:
            keys = [dimension(dataset_id, label) for label in labels]
        elif records and records[0]["source_kind"] in ("workbook", "bulletin"):
            keys = workbook_dimension([record["label_en"] or "" for record in records]) or [""] * len(records)
        else:
            keys = [""] * len(records)
        groups: dict[str, list[dict]] = defaultdict(list)
        for key, record in zip(keys, records):
            groups[key].append(record)
        for members in groups.values():
            if len(members) < 3:
                continue
            ids = [record["series_id"] for record in members]
            periods = sorted({period for series_id in ids for period in values[series_id]}, key=str)
            matrix = np.array([[values[series_id].get(period, np.nan) for period in periods] for series_id in ids],
                              dtype=float)
            valid = np.array([[statuses[series_id].get(period) not in ("leading_zero", "trailing_zero")
                               for period in periods] for series_id in ids], dtype=bool)
            group = Group(ids, matrix, valid, [stem(record["label_en"] or "", dataset_id) for record in members])
            relations = group.collapse()
            components: dict[tuple[int, int], list[int]] = defaultdict(list)
            for child, (parent, breakdown) in relations.items():
                parent_of[ids[child]] = (ids[parent], breakdown)
                if group.sign.get(child, 1) < 0:
                    subtracted.add(ids[child])
                components[(parent, breakdown)].append(child)
            for (parent, breakdown), children in sorted(components.items()):
                checked, matched, largest = group.evidence(parent, sorted(children))
                breakdowns.append({"parent_series_id": ids[parent], "breakdown": breakdown,
                                   "n_components": len(children), "periods_checked": checked,
                                   "periods_matched": matched, "max_abs_difference": largest})
    aggregates = {parent for parent, _ in parent_of.values()}
    result = {}
    for record in series:
        level, node = 0, record["series_id"]
        while node in parent_of:
            node = parent_of[node][0]
            level += 1
        parent, breakdown = parent_of.get(record["series_id"], (None, None))
        result[record["series_id"]] = {"parent_series_id": parent, "hierarchy_breakdown": breakdown,
                                       "hierarchy_sign": (-1 if record["series_id"] in subtracted else 1) if parent else None,
                                       "hierarchy_level": level, "is_aggregate": record["series_id"] in aggregates}
    return result, breakdowns
