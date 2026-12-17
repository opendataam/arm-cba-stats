"""Known errors of CBA publications and checks of values against the previous period and other sections."""

import csv
import re
from collections import defaultdict
from datetime import date

from . import config
from .series_meta import normalize

SOURCE_ERRORS_PATH = config.DATA_DIR / "metadata" / "source_errors.csv"
# repeats_previous_period flags only values equal to the series' previous period, so a rule stops flagging a value
# that CBA corrects; wrong_value flags every value of the matched series and periods. wrong_in_english takes the
# Armenian value where the two language versions disagree and another section confirms the Armenian one.
ERROR_KINDS = {"repeats_previous_period", "wrong_value", "wrong_in_english"}
FLAGGED_KINDS = {"repeats_previous_period", "wrong_value"}
EDGE_ZEROS = {"leading_zero", "trailing_zero", "all_zero_series"}

# A table column repeats the previous period when at least this many of its series, and at least this share of
# them, repeat their previous value exactly.
REPEATED_MIN_SERIES = 3
REPEATED_MIN_SHARE = 0.5
# Series that repeat more than this share of their values (policy rates, limits, early estimates) are not compared.
STATIC_SHARE = 0.2
# Two series of different sections are the same indicator when they share at least MATCH_MIN_KEYS periods with the
# same value rounded to two decimals and agree in at least MATCH_MIN_SHARE of at least MATCH_MIN_PERIODS common periods.
MATCH_MIN_KEYS = 6
MATCH_MIN_PERIODS = 12
MATCH_MIN_SHARE = 0.9


def load_source_errors(path=None) -> list[dict]:
    """Documented values that CBA published wrongly (data/metadata/source_errors.csv)."""
    path = path or SOURCE_ERRORS_PATH
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as stream:
        rules = [row for row in csv.DictReader(stream) if row.get("dataset_id")]
    for rule in rules:
        if rule.get("error_kind") not in ERROR_KINDS or not rule.get("evidence"):
            raise ValueError(f"Source-error rules need an error_kind of {sorted(ERROR_KINDS)} and evidence: {rule}")
        rule["period_from"] = date.fromisoformat(rule["period_from"])
        rule["period_to"] = date.fromisoformat(rule.get("period_to") or rule["period_from"].isoformat())
        if rule["period_to"] < rule["period_from"]:
            raise ValueError(f"Source-error rule ends before it starts: {rule}")
    return rules


def _matches(rule: dict, record: dict) -> bool:
    return (record["dataset_id"] == rule["dataset_id"]
            and (not rule.get("table_key") or record.get("table_key") == rule["table_key"])
            and (not rule.get("label_regex") or re.search(rule["label_regex"], normalize(record.get("label_en"))) is not None))


def take_armenian_value(observation: dict, sources: list[dict]) -> bool:
    """Make the Armenian value canonical where it differs from the English one; keep both in observation_source."""
    armenian = {source["source_value"] for source in sources if source["lang"] == "hy"}
    if len(armenian) != 1:
        return False
    value = armenian.pop()
    if abs(value - observation["value"]) <= 1e-9 * max(1.0, abs(value)):
        return False
    observation["value"] = value
    for source in sources:
        source["value_difference"] = source["source_value"] - value
    return True


def apply_source_errors(series: list[dict], observations: list[dict], rules: list[dict],
                        sources: list[dict] = ()) -> list[dict]:
    """Handle documented wrong values and return the source_error rows.

    repeats_previous_period and wrong_value set value_status 'source_error' and keep the value; wrong_in_english
    replaces the English value by the Armenian one, which is then the reported value. Every rule must change at
    least one value, so a rule that no longer applies (CBA corrected the table, or the labels changed) fails the
    build instead of being silently ignored.
    """
    by_series = defaultdict(list)
    for observation in observations:
        if observation.get("period_date") is not None:
            by_series[observation["series_id"]].append(observation)
    by_observation = defaultdict(list)
    if any(rule["error_kind"] == "wrong_in_english" for rule in rules):
        for source in sources:
            by_observation[source["observation_id"]].append(source)
    records, documented = [], set()
    for index, rule in enumerate(rules):
        flagged = 0
        for record in series:
            if not _matches(rule, record):
                continue
            items = sorted(by_series[record["series_id"]], key=lambda observation: observation["period_date"])
            for previous, observation in zip([None, *items], items, strict=False):
                status = observation.get("value_status", "reported")
                if (not rule["period_from"] <= observation["period_date"] <= rule["period_to"]
                        or status in EDGE_ZEROS or observation["observation_id"] in documented):
                    continue
                if rule["error_kind"] == "repeats_previous_period" and (
                        previous is None or observation["value"] == 0 or observation["value"] != previous["value"]):
                    continue
                if rule["error_kind"] == "wrong_in_english":
                    if not take_armenian_value(observation, by_observation[observation["observation_id"]]):
                        continue
                else:
                    observation["value_status"] = "source_error"
                documented.add(observation["observation_id"])
                records.append({"observation_id": observation["observation_id"], "series_id": record["series_id"],
                                "period_date": observation["period_date"], "error_kind": rule["error_kind"],
                                "evidence": rule["evidence"]})
                flagged += 1
        if not flagged:
            raise ValueError(f"Source-error rule {index + 2} of {SOURCE_ERRORS_PATH.name} flags no value: "
                             f"{rule['dataset_id']} {rule.get('label_regex') or ''} {rule['period_from']}")
    return records


# Published values of monthly, quarterly and annual series that may be compared with another period or section, with
# their decimal places in the unit of the series (value * scale_factor). daily series repeat the last value on
# weekends and holidays, and the Statistical overview is checked against its own editions (bulletin_revisions).
COMPARABLE_VALUES = """
    SELECT o.observation_id, o.series_id, s.dataset_id, s.table_key, s.frequency, s.measure_code, o.period_date,
           o.value, o.value * o.scale_factor AS value_in_unit, o.value_status,
           decimal_places(o.value) - CAST(round(log10(o.scale_factor)) AS INTEGER) AS places
    FROM observation o JOIN dim_series s USING (series_id)
    WHERE o.period_date IS NOT NULL AND o.value_status IN ('reported', 'source_error')
      AND s.frequency IN ('monthly', 'quarterly', 'annual') AND s.source_kind <> 'bulletin'
"""


def find_repeated_periods(connection) -> int:
    """Fill repeated_period: table columns in which most series repeat their previous value exactly."""
    connection.execute(f"""
        INSERT INTO repeated_period
        WITH comparable AS ({COMPARABLE_VALUES}),
        compared AS (
            -- values that are not zero or a round multiple of ten: such a value seldom repeats by chance
            SELECT *, value = previous_value AS repeated
            FROM (SELECT *, lag(value) OVER (PARTITION BY series_id ORDER BY period_date) AS previous_value
                  FROM comparable)
            WHERE previous_value IS NOT NULL AND value <> 0 AND NOT (value = round(value) AND value % 10 = 0)
        ),
        changing AS (
            SELECT series_id FROM compared GROUP BY series_id HAVING avg(repeated::INTEGER) <= {STATIC_SHARE}
        )
        SELECT dataset_id, table_key, frequency, measure_code, period_date,
               count(*) AS series_compared,
               count(*) FILTER (WHERE repeated) AS series_repeated,
               count(*) FILTER (WHERE repeated AND value_status = 'source_error') AS series_documented
        FROM compared JOIN changing USING (series_id)
        GROUP BY dataset_id, table_key, frequency, measure_code, period_date
        HAVING count(*) FILTER (WHERE repeated) >= {REPEATED_MIN_SERIES}
           AND count(*) FILTER (WHERE repeated) >= {REPEATED_MIN_SHARE} * count(*)
    """)
    return connection.execute("SELECT count(*) FROM repeated_period").fetchone()[0]


def match_series(connection) -> int:
    """Fill series_match: pairs of series of different sections that publish the same indicator."""
    connection.execute(f"""
        INSERT INTO series_match
        WITH comparable AS ({COMPARABLE_VALUES}),
        keyed AS (
            -- values distinctive enough to pair series by: two or more decimals, or whole numbers of four or more
            -- digits that are not round multiples of ten
            SELECT series_id, dataset_id, frequency, period_date, round(value_in_unit, 2) AS rounded
            FROM comparable
            WHERE (places >= 2 AND abs(value_in_unit) >= 1)
               OR (places <= 1 AND abs(value_in_unit) >= 1000 AND round(value_in_unit) % 10 <> 0)
        ),
        candidates AS (
            SELECT a.series_id, b.series_id AS other_series_id
            FROM keyed a JOIN keyed b ON a.frequency = b.frequency AND a.period_date = b.period_date
                                     AND a.rounded = b.rounded AND a.dataset_id < b.dataset_id
            GROUP BY a.series_id, b.series_id
            HAVING count(*) >= {MATCH_MIN_KEYS}
        )
        SELECT c.series_id, c.other_series_id, count(*) AS periods_compared,
               count(*) FILTER (WHERE values_agree(a.value_in_unit, b.value_in_unit, least(a.places, b.places)))
                   AS periods_equal
        FROM candidates c
        JOIN comparable a ON a.series_id = c.series_id
        JOIN comparable b ON b.series_id = c.other_series_id AND b.period_date = a.period_date
        GROUP BY c.series_id, c.other_series_id
        HAVING count(*) >= {MATCH_MIN_PERIODS} AND periods_equal >= {MATCH_MIN_SHARE} * count(*)
    """)
    return connection.execute("SELECT count(*) FROM series_match").fetchone()[0]
