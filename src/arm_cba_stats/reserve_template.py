"""IMF template of international reserves and foreign currency liquidity (sections 223 and 36).

CBA publishes the template as one workbook per year (section 223, from September 2003) with one sheet per month,
and section 36 links a copy of the current year. Rows follow the IMF outline: sections (I.-IV.), subsections
(A., B.), items ((1) or 1.), sub-items ((a)), (i) items, dash items and "of which" rows; sections II and III break
values down by maturity in several columns. A series is keyed by the English outline path of its row and the
header path of its column, so a row that a template revision moves keeps its series.

The Armenian template lists the same rows in the same order, with decimal numbering and other value columns. Its
rows are paired by order with the English rows of the same month, and paired values must be equal. A month that
only the Armenian archive holds (2013) is read through a paired Armenian month with the same row labels.
"""

import logging
import re
from dataclasses import dataclass, field
from datetime import date

from . import series_meta
from .utils import clean_text
from .workbook_series import (
    Layout,
    PeriodParser,
    Series,
    cell_ref,
    column_paths,
    equal,
    load_grid,
    period_end,
)

log = logging.getLogger(__name__)

BODY_START = re.compile(r"^I\.\s")
BODY_END = re.compile(r"^(footnotes|մեկնաբանություններ|ծանոթագրություններ)", re.IGNORECASE)
LEVELS = (  # English outline markers, outermost first
    re.compile(r"^(?:I|II|III|IV)\.\s"),
    re.compile(r"^[A-B]\.\s"),
    re.compile(r"^(?:\(\d+\)|\d+\.)\s|^PRO MEMORIA", re.IGNORECASE),
    re.compile(r"^\([a-h]\)"),
    re.compile(r"^\((?:i|ii|iii|iv|v|vi)\)"),
)
DASHES = ("—", "–", "-")
# Footnote references after a label: "assets *, **,", "assets 1), 2)", "liabilities9)", "SDRs 1".
FOOTNOTE = re.compile(r"(?:[\s,]*(?:\*+|(?<!\()(?<!\d)\d{1,2}\)|(?<=[A-Za-zԱ-֏)])\s+\d{1,2}(?=$|[\s,])))+[\s,]*$")
CODE = re.compile(r"^(\((?:\d+|[a-h]|i|ii|iii|iv|v|vi)\)|(?:I|II|III|IV)\.|[A-B]\.|\d+\.)\s*")
TROY_OUNCES = re.compile(r"troy ounces")


@dataclass
class Row:
    row: int
    label: str                       # text of the label column, "" for a row continuing the label above
    sub: str | None                  # text between the label column and the values ("Principal", "Interest")
    indent: int                      # leading spaces of the label, which nest dash items
    values: list                     # [(col, value)] in column order
    section: int = 0                 # index of the template section (I.-IV.) the row belongs to


@dataclass
class Sheet:
    period: date
    raw_period: str
    name: str
    rows: list                       # labelled rows of the template body
    headers: dict                    # section -> {col: header path}
    file: dict
    heading: str = ""                # text above the template body: title, unit and the reporting form fields


@dataclass
class Pairing:
    english: Sheet                   # English sheet whose rows give the keys of the Armenian rows
    columns: dict = field(default_factory=dict)  # (section, Armenian col) -> English col


def label_text(text: str | None) -> str:
    text = FOOTNOTE.sub("", clean_text(text) or "")
    # Footnote numbers glued to a word: "credit lines9 provided by", "timeliness: 12", "ժամանակին12".
    text = re.sub(r"(?<=[a-zա-և])\d{1,2}(?=\s|$)|(?<=:)\s+\d{1,2}$", "", text)
    return text.strip()


def sheet_period(grid, rows_before: list[int], label_col: int, name: str) -> tuple[date, str] | None:
    """Month of the sheet: the date written above the first values, else the sheet name ("09.03", "01.2005")."""
    parse = PeriodParser("monthly")
    for row in rows_before:
        for col in range(label_col + 1, grid.max_col + 1):
            text, value, _ = grid.raw(row, col)
            if value is not None and 30000 < value < 60000:
                return parse(None, value), f"{value:g}"
            if text and (found := parse(clean_text(text), None)):
                return found, clean_text(text)
    match = re.search(r"(?:(\d{1,2})\.)?(\d{1,2})\.(\d{4}|\d{2})\)?\s*$", name or "")
    if match and 1 <= int(match.group(2)) <= 12:
        year = int(match.group(3))
        return period_end(year + 2000 if year < 100 else year, int(match.group(2)), "monthly"), name.strip()
    return None


def read_sheet(grid, label_col: int, name: str, file: dict, table) -> "Sheet | None":
    """Labelled rows, section header rows and month of one template sheet; None for a sheet without values."""
    start = next((row for row in range(1, grid.max_row + 1)
                  if BODY_START.match(clean_text(grid.raw(row, label_col)[0]) or "")), None)
    if start is None:
        return None
    rows, header_rows, before = [], {}, []
    section = -1
    for row in range(start, grid.max_row + 1):
        raw_label = grid.raw(row, label_col)[0] or ""
        label = label_text(raw_label)
        if BODY_END.match(label):
            break
        values, texts = [], []
        for col in range(label_col + 1, grid.max_col + 1):
            text, value, _ = grid.raw(row, col)
            if value is not None:
                values.append((col, float(value)))
            elif clean_text(text):
                texts.append((col, clean_text(text)))
        if label and LEVELS[0].match(label):
            section += 1
        if label:
            first_value = values[0][0] if values else grid.max_col + 1
            sub = next((label_text(text) for col, text in texts if col < first_value), None)
            rows.append(Row(row, label, sub, len(raw_label) - len(raw_label.lstrip()), values, section))
        elif texts and values:
            rows.append(Row(row, "", label_text(texts[0][1]), 0, values, section))
        elif values or texts:
            if section == 0 and not any(item.values for item in rows):
                before.append(row)  # the date row above the first values
            if texts and not values and not PeriodParser("monthly")(texts[0][1], None):
                header_rows.setdefault(section, []).append(row)
    if not any(item.values for item in rows):
        return None
    found = sheet_period(grid, before, label_col, name)
    if found is None:
        raise ValueError(f"Sheet {name!r} of {file['original_filename']} has no month")
    headers = {}
    for index, rows_of_section in header_rows.items():
        cols = sorted({col for item in rows if item.section == index for col, _ in item.values})
        if cols:
            headers[index] = column_paths(grid, Layout(first=1, header_rows=tuple(rows_of_section)), table, cols)
    heading = " ".join(clean_text(grid.text(row, col)) or "" for row in range(1, start) for col in range(1, grid.max_col + 1))
    return Sheet(found[0], found[1], name, rows, headers, file, re.sub(r"\s+", " ", heading))


def level(label: str) -> int | None:
    return next((index for index, pattern in enumerate(LEVELS) if pattern.match(label)), None)


def outline(rows: list[Row]) -> list[list[int]]:
    """Indices of each row's outline ancestors and itself; continuation rows hang under the row above."""
    paths, stack, outer = [], [], []  # stack of (level, index); outer: ancestry of the last labelled row
    for index, item in enumerate(rows):
        if not item.label:
            paths.append(outer + [index])
            continue
        found = level(item.label)
        if found is None:
            if item.label.startswith(DASHES):
                base = next((lvl for lvl, i in reversed(stack) if not rows[i].label.startswith(DASHES)), 0)
                found = base + 1 + (1 if item.indent else 0)
            elif item.label.casefold().startswith(("of which", "որոնցից")):
                found = stack[-1][0] + 1 if stack else 1
            else:
                found = stack[-1][0] if stack else 0
        while stack and stack[-1][0] >= found:
            stack.pop()
        stack.append((found, index))
        outer = [i for _, i in stack]
        paths.append(outer)
    return paths


def row_path(rows: list[Row], ancestry: list[int]) -> list[str]:
    path = [rows[index].label for index in ancestry if rows[index].label]
    if rows[ancestry[-1]].sub:
        path.append(rows[ancestry[-1]].sub)
    return path


def key_of(path: list[str], header: list[str]) -> tuple:
    """Outline codes of numbered rows, texts of the others and the innermost column header.

    Template revisions reword labels and headers ("Maturity breakdown (residual maturity, where applicable)") and
    move footnote marks, while the IMF numbering stays.
    """
    parts = [match.group(1) if (match := CODE.match(part)) else series_meta.normalize(part) for part in path]
    return (*parts, *((series_meta.normalize(header[-1]),) if header else ()))


def check_wording(wordings: dict, path: list[str]) -> None:
    """A numbered row keeps the first two words of its label across revisions, or its number was reassigned."""
    for depth, part in enumerate(path):
        if match := CODE.match(part):
            prefix = key_of(path[:depth + 1], [])
            words = series_meta.normalize(part[match.end():]).split()[:2]
            if wordings.setdefault(prefix, words) != words:
                raise ValueError(f"Row {' / '.join(prefix)} reads {part!r}, elsewhere {' '.join(wordings[prefix])}")


def pair_rows(english: Sheet, armenian: Sheet) -> Pairing | None:
    """Pair the rows of the two languages of one month by order; None when they cannot be the same rows."""
    if len(english.rows) != len(armenian.rows):
        return None
    pairing = Pairing(english)
    checked = differing = 0
    for en_row, hy_row in zip(english.rows, armenian.rows, strict=True):
        if en_row.section != hy_row.section or len(en_row.values) != len(hy_row.values):
            differing += 1
            continue
        for (en_col, en_value), (hy_col, hy_value) in zip(en_row.values, hy_row.values, strict=True):
            checked += 1
            differing += not equal(en_value, hy_value)
            if pairing.columns.setdefault((hy_row.section, hy_col), en_col) != en_col:
                return None
    # A few differing cells are reported by the cross-language check; many mean other rows.
    if checked == 0 or differing > max(2, checked // 10):
        return None
    return pairing


def read_template(connection, table, files: dict) -> tuple[list[Series], list[Series | None]]:
    """English series of all template workbooks of a table and the Armenian series aligned with them."""
    sheets = {"en": [], "hy": []}
    for en_name, hy_name in ((table.en_file, table.hy_file), *table.more_files):
        for lang, name, layout in (("en", en_name, table.en), ("hy", hy_name, table.hy)):
            file = files.get((lang, name)) if name else None
            if file is None:
                if lang == "en":
                    raise ValueError(f"English workbook {name} was not collected")
                continue
            for index, sheet in connection.execute("SELECT sheet_index, sheet_name FROM meta_sheet WHERE file_id = ? "
                                                   "ORDER BY sheet_index", [file["file_id"]]).fetchall():
                grid = load_grid(connection, file["file_id"], index)
                read = read_sheet(grid, layout.label_col, sheet, file, table)
                if read is None:
                    continue
                if lang == "en" and not re.search(table.unit_text, series_meta.normalize(read.heading)):
                    raise ValueError(f"Sheet {sheet!r} of {name} does not state {table.unit_text!r}")
                sheets[lang].append(read)

    def add(target: dict, key: tuple, path: list, sheet: Sheet, row: int, col: int, value: float) -> None:
        item = target.get(key)
        if item is None:
            item = Series(position=len(target) + 1, path=path)
            if any(TROY_OUNCES.search(series_meta.normalize(part)) for part in path):
                item.unit = "million_troy_ounce"
            target[key] = item
        ref = f"{sheet.name}!{cell_ref(row, col)}"
        if sheet.period in item.values:
            # The same month in another workbook (the current-year copy of section 36): a second source.
            if not equal(item.values[sheet.period][0], value):
                raise ValueError(f"{ref}: {sheet.period} of {item.label} differs from {item.values[sheet.period][2]}")
            item.extra.setdefault(sheet.period, []).append((sheet.file, value, sheet.raw_period, ref))
            return
        item.values[sheet.period] = (value, sheet.raw_period, ref)
        item.files[sheet.period] = sheet.file

    series, paths_of, english_by_period, wordings = {}, {}, {}, {}
    for sheet in sheets["en"]:
        paths = paths_of[id(sheet)] = outline(sheet.rows)
        seen = {}
        for index, item in enumerate(sheet.rows):
            path = row_path(sheet.rows, paths[index])
            if item.values:
                check_wording(wordings, path)
            for col, value in item.values:
                header = sheet.headers.get(item.section, {}).get(col, [])
                full = path + header
                key = key_of(path, header)
                if seen.setdefault(key, (index, col)) != (index, col):
                    raise ValueError(f"Sheet {sheet.name!r}: rows {sheet.rows[seen[key][0]].row} and {item.row} "
                                     f"give the same series {' / '.join(full)}")
                add(series, key, full, sheet, item.row, col, value)
        english_by_period.setdefault(sheet.period, sheet)

    def armenian_path(pairing: Pairing, sheet: Sheet, index: int, en_col: int, hy_col: int | None) -> list[str]:
        en_row, hy_row = pairing.english.rows[index], sheet.rows[index]
        labels = [sheet.rows[i].label for i in paths_of[id(pairing.english)][index] if sheet.rows[i].label]
        if hy_row.sub:
            labels.append(hy_row.sub)
        en_header = pairing.english.headers.get(en_row.section, {}).get(en_col, [])
        hy_header = sheet.headers.get(hy_row.section, {}).get(hy_col, []) if hy_col else []
        return labels + (hy_header if len(hy_header) == len(en_header) else [])

    def keyed(pairing: Pairing, sheet: Sheet):
        """(key, English path, row, col, value) of every value of a paired Armenian sheet."""
        english = pairing.english
        paths = paths_of[id(english)]
        for index, hy_row in enumerate(sheet.rows):
            en_row = english.rows[index]
            for hy_col, value in hy_row.values:
                en_col = pairing.columns.get((hy_row.section, hy_col))
                if en_col is None:
                    raise ValueError(f"Armenian sheet {sheet.name!r}: {cell_ref(hy_row.row, hy_col)} has no "
                                     f"English column")
                path = row_path(english.rows, paths[index])
                en_header = english.headers.get(en_row.section, {}).get(en_col, [])
                yield key_of(path, en_header), path + en_header, hy_row.row, hy_col, value

    armenian, verified, pending, labels_of = {}, {}, [], {}
    for sheet in sheets["hy"]:  # latest workbook first
        english = english_by_period.get(sheet.period)
        pairing = pair_rows(english, sheet) if english else None
        signature = tuple(series_meta.normalize(row.label or row.sub) for row in sheet.rows)
        if pairing is None:
            pending.append((sheet, signature, english is None))
            continue
        verified[signature] = pairing
        # Armenian labels of every English series of the month, from the latest paired month, also where the
        # Armenian row leaves the value empty.
        hy_cols = {(section, en_col): hy_col for (section, hy_col), en_col in pairing.columns.items()}
        for index, en_row in enumerate(english.rows):
            path = row_path(english.rows, paths_of[id(english)][index])
            for en_col, _ in en_row.values:
                en_header = english.headers.get(en_row.section, {}).get(en_col, [])
                labels_of.setdefault(key_of(path, en_header), armenian_path(
                    pairing, sheet, index, en_col, hy_cols.get((en_row.section, en_col))))
        for key, full, row, col, value in keyed(pairing, sheet):
            add(armenian, key, full, sheet, row, col, value)
    from_armenian = 0
    for sheet, signature, only_armenian in pending:
        pairing = verified.get(signature)
        if pairing is None or not only_armenian:
            log.warning("%s: Armenian sheet %r of %s is not paired with the English template", table.key, sheet.name,
                        sheet.file["original_filename"])
            continue
        # Only the Armenian archive holds this month: its values become the canonical observations.
        for key, full, row, col, value in keyed(pairing, sheet):
            if key not in series:
                raise ValueError(f"Armenian sheet {sheet.name!r}: {' / '.join(full)} is not an English series")
            add(series, key, full, sheet, row, col, value)
        from_armenian += 1
    if from_armenian:
        log.info("%s: %d months read from the Armenian archive only", table.key, from_armenian)
    aligned = []
    for key in series:
        item = armenian.get(key) or (Series(position=0, path=[]) if key in labels_of else None)
        if item is not None:
            item.path = labels_of.get(key, item.path)
        aligned.append(item)
    return list(series.values()), aligned
