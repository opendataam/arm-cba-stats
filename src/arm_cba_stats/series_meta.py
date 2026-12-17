"""Frequency, measure, unit and zero-edge semantics for generic CBA export series.

CBA JSON exports name every table "<measure>, <frequency>" and append the unit to the row label
("M2 mln, AMD", "Current account, Net, USD"). This module turns that text into explicit codes.
Units are taken from the English or Armenian label when the label states them. Labels that give
only a currency, or no unit at all, are resolved by documented dataset rules in
data/metadata/unit_rules.csv; anything still unresolved stays NULL and is reported by QC.
"""

import csv
import re
import statistics
from collections import Counter, defaultdict
from datetime import date
from itertools import pairwise

from . import config
from .utils import clean_text, stable_id

UNIT_RULES_PATH = config.DATA_DIR / "metadata" / "unit_rules.csv"
SCALE_BREAKS_PATH = config.DATA_DIR / "metadata" / "scale_breaks.csv"
ACCUMULATION_PATH = config.DATA_DIR / "metadata" / "accumulation.csv"
LABEL_CORRECTIONS_PATH = config.DATA_DIR / "metadata" / "label_corrections.csv"

FREQUENCIES = {"day": "daily", "month": "monthly", "quarter": "quarterly", "year": "annual", "not defined": "irregular"}
FREQUENCY_ABBR = {"daily": "d", "monthly": "m", "quarterly": "q", "annual": "a", "irregular": "x"}
MEASURES = {
    "value": "value",
    "weight": "weight",
    "base index": "base_index",
    "compared to the same period of the previous year, cumulative": "same_period_previous_year_cumulative",
}
MEASURE_ABBR = {
    "value": "val", "weight": "wgt", "base_index": "idx", "same_period_previous_year_cumulative": "yoyc",
    # Measures of workbook tables (workbook_series.py).
    "end_of_period": "eop", "period_average": "avg", "share_of_total": "shr", "same_period_previous_year": "yoy",
    "minimum": "min", "weighted_average": "wav", "maximum": "max", "standard_deviation": "std",
    "mean": "mea", "median": "med", "lower_quartile": "lq", "upper_quartile": "uq",
}
CHANGE_MEASURES = {"same_period_previous_year_cumulative"}

# unit_code: (base_unit, multiplier, value_kind, label_hy, label_en, label_ru)
UNITS = {
    "amd": ("AMD", 1.0, "monetary_amount", "ՀՀ դրամ", "Armenian dram", "армянский драм"),
    "thousand_amd": ("AMD", 1e3, "monetary_amount", "հազար ՀՀ դրամ", "Thousand Armenian dram", "тыс. армянских драмов"),
    "million_amd": ("AMD", 1e6, "monetary_amount", "մլն ՀՀ դրամ", "Million Armenian dram", "млн армянских драмов"),
    "billion_amd": ("AMD", 1e9, "monetary_amount", "մլրդ ՀՀ դրամ", "Billion Armenian dram", "млрд армянских драмов"),
    "usd": ("USD", 1.0, "monetary_amount", "ԱՄՆ դոլար", "US dollar", "доллар США"),
    "thousand_usd": ("USD", 1e3, "monetary_amount", "հազար ԱՄՆ դոլար", "Thousand US dollars", "тыс. долларов США"),
    "thousand_eur": ("EUR", 1e3, "monetary_amount", "հազար եվրո", "Thousand euro", "тыс. евро"),
    "million_usd": ("USD", 1e6, "monetary_amount", "մլն ԱՄՆ դոլար", "Million US dollars", "млн долларов США"),
    "amd_per_usd": ("AMD/USD", 1.0, "exchange_rate", "ՀՀ դրամ / ԱՄՆ դոլար", "Armenian dram per US dollar",
                    "армянских драмов за доллар США"),
    "percent": ("%", 1.0, "percentage", "տոկոս", "Percent", "процент"),
    "percent_change": ("%", 1.0, "percentage_change", "տոկոսային փոփոխություն", "Percent change", "изменение, %"),
    "percentage_point": ("p.p.", 1.0, "percentage_point", "տոկոսային կետ", "Percentage point", "процентный пункт"),
    "index_2010_100": ("index", 1.0, "index_level", "ինդեքս, 2010 = 100", "Index, 2010 = 100", "индекс, 2010 = 100"),
    "index_2015_100": ("index", 1.0, "index_level", "ինդեքս, 2015 = 100", "Index, 2015 = 100", "индекс, 2015 = 100"),
    "index_2008_100": ("index", 1.0, "index_level", "ինդեքս, 2008 = 100", "Index, 2008 = 100", "индекс, 2008 = 100"),
    "index_2009_100": ("index", 1.0, "index_level", "ինդեքս, 2009 = 100", "Index, 2009 = 100", "индекс, 2009 = 100"),
    "index_2011_100": ("index", 1.0, "index_level", "ինդեքս, 2011 = 100", "Index, 2011 = 100", "индекс, 2011 = 100"),
    "piece": ("piece", 1.0, "count", "հատ", "Number", "штук"),
    "thousand_piece": ("piece", 1e3, "count", "հազար հատ", "Thousand", "тыс. штук"),
    "million_piece": ("piece", 1e6, "count", "մլն հատ", "Million", "млн штук"),
    "person": ("person", 1.0, "count", "մարդ", "Persons", "человек"),
    "million_troy_ounce": ("troy ounce", 1e6, "quantity", "մլն տրոյական ունցիա", "Million fine troy ounces",
                           "млн тройских унций"),
    "ratio": ("ratio", 1.0, "ratio", "գործակից", "Ratio", "коэффициент"),
    # Units of the integrated specialist schemas, so that every v_observation.unit_code is in dim_unit.
    "percent_index": ("%", 1.0, "index_percent", "Գների ինդեքս (%)", "Price index (%)", "Индекс цен (%)"),
    "index_2018_100": ("index", 1.0, "index_level", "ինդեքս, 2018 = 100", "Index, 2018 = 100", "индекс, 2018 = 100"),
}

# Armenian letters that the source occasionally types inside English words ("thօսsand", "mlո", "օ/w").
HOMOGLYPHS = str.maketrans({"օ": "o", "Օ": "O", "ս": "u", "ո": "n"})
SCALE_EN = ((r"\b(?:bln|billion)\b", "billion"), (r"\b(?:mln|million)\b", "million"), (r"\bthousand\b", "thousand"))
SCALE_HY = (("մլրդ", "billion"), ("մլն", "million"), ("հազար", "thousand"))


CURRENCY_ALIASES = {"RUR": "RUB"}  # pre-1998 ruble code still used on one CBA sheet


def exchange_unit(code: str | None, amount: int = 1) -> str | None:
    """Unit 'Armenian dram per <amount> <currency>' for official exchange rates, registered on first use."""
    if not code or not re.fullmatch(r"[A-Za-z]{3}", code):
        return None
    code = CURRENCY_ALIASES.get(code.upper(), code.upper())
    unit_code = f"amd_per_{'' if amount == 1 else f'{amount}_'}{code.lower()}"
    if unit_code not in UNITS:
        quantity = f"{amount} {code}" if amount != 1 else code
        UNITS[unit_code] = (f"AMD/{code}", 1.0, "exchange_rate", f"ՀՀ դրամ / {quantity}",
                            f"Armenian dram per {quantity}", f"армянских драмов за {quantity}")
    return unit_code


def unit_records() -> list[dict]:
    return [{"unit_code": code, "base_unit": base, "multiplier": multiplier, "value_kind": kind,
             "label_hy": label_hy, "label_en": label_en, "label_ru": label_ru}
            for code, (base, multiplier, kind, label_hy, label_en, label_ru) in UNITS.items()]


def repair_latin(text: str | None) -> str | None:
    """Replace Armenian letters that look like Latin ones inside Latin words ("thօսsand" -> "thousand").

    Official English labels of some CBA exports were typed with Armenian օ, ս and ո; such labels look right but
    are not found by a text search. Armenian words are left unchanged.
    """
    if text is None:
        return None
    return re.sub(r"\S+", lambda match: match.group(0).translate(HOMOGLYPHS)
                  if re.search(r"[A-Za-z]", match.group(0)) else match.group(0), text)


# Cyrillic letters that look like Latin ones. CBA typed some English labels with them: a Latin word with a Cyrillic
# letter ("Тransportations") means the Latin letter it looks like, and a word typed wholly in such letters is a
# Russian abbreviation ("РА" for the Republic of Armenia, "АТМ"), which is transliterated ("RA", "ATM").
CYRILLIC_LOOKALIKES = str.maketrans({
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C", "Т": "T", "Х": "X",
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x",
})
CYRILLIC_TRANSLITERATION = str.maketrans({
    "А": "A", "В": "V", "Е": "E", "К": "K", "М": "M", "Н": "N", "О": "O", "Р": "R", "С": "S", "Т": "T", "Х": "Kh",
    "а": "a", "е": "e", "о": "o", "р": "r", "с": "s", "у": "u", "х": "kh",
})


def repair_english(text: str | None) -> str | None:
    """repair_latin for English labels, also replacing Cyrillic letters that look like Latin ones.

    A word is repaired only when every letter in it is Latin or such a Cyrillic letter, and only in a text with
    Latin words, so Russian words and Russian text are left unchanged. normalize() keeps only the Armenian repair,
    so series identifiers do not change.
    """
    text = repair_latin(text)
    if text is None or not re.search(r"[A-Za-z]", text):
        return text

    def word(match: re.Match) -> str:
        letters = [char for char in match.group(0) if char.isalpha()]
        cyrillic = [char for char in letters if ord(char) in CYRILLIC_LOOKALIKES]
        if not cyrillic or not all(ord(char) in CYRILLIC_LOOKALIKES or char.isascii() for char in letters):
            return match.group(0)
        mapping = CYRILLIC_TRANSLITERATION if len(cyrillic) == len(letters) else CYRILLIC_LOOKALIKES
        return match.group(0).translate(mapping)

    return fix_typos(re.sub(r"\S+", word, text))


# Misspellings in official English labels and titles of CBA. They are corrected in display labels only;
# normalize() and so series identifiers keep the published spelling.
ENGLISH_TYPOS = {
    "acommodation": "accommodation", "exteranl": "external", "liqudity": "liquidity", "mondatory": "mandatory",
    "ppublic": "public", "rezidents": "residents", "securites": "securities", "sevices": "services",
    "sysytem": "system",
}
TYPO_PATTERN = re.compile(r"\b(" + "|".join(ENGLISH_TYPOS) + r")\b", re.IGNORECASE)


def fix_typos(text: str | None) -> str | None:
    """Correct the known misspellings of ENGLISH_TYPOS, keeping an initial capital or an all-capital word."""
    if not text:
        return text

    def correct(match: re.Match) -> str:
        word, fixed = match.group(0), ENGLISH_TYPOS[match.group(0).casefold()]
        if word.isupper() and len(word) > 1:
            return fixed.upper()
        return fixed[0].upper() + fixed[1:] if word[0].isupper() else fixed

    return TYPO_PATTERN.sub(correct, text)


def normalize(text: str | None) -> str:
    """Casefolded, whitespace-normalized text; Armenian homoglyphs are repaired only inside Latin words."""
    return repair_latin(clean_text(text) or "").casefold()


def table_semantics(table_label: str | None) -> tuple[str | None, str | None]:
    """Return (measure_code, frequency) for an export table label such as 'value, quarter'."""
    label = normalize(table_label)
    if ", " not in label:
        return None, None
    measure, frequency = label.rsplit(", ", 1)
    return MEASURES.get(measure), FREQUENCIES.get(frequency)


def series_id(section_id: int, frequency: str | None, measure: str | None, table_label: str | None,
              row_label: str | None, occurrence: int) -> str:
    """Content-based identifier: unchanged when CBA inserts, removes or reorders other rows."""
    key = stable_id("series", section_id, normalize(table_label), normalize(row_label), occurrence)[:10]
    return f"cba_{section_id}_{FREQUENCY_ABBR.get(frequency, 'u')}_{MEASURE_ABBR.get(measure, 'unk')}_{key}"


def _scale_en(text: str) -> str | None:
    for pattern, scale in SCALE_EN:
        if re.search(pattern, text):
            return scale
    return None


def _currency_en(text: str) -> str | None:
    if re.search(r"\bus dollars?\b|\busd\s*\)?\s*$", text):
        return "usd"
    if re.search(r"\bamd\s*$", text):
        return "amd"
    if re.search(r"\(item\)|\bpieces?\s*$", text):
        return "piece"
    return None


def _scale_hy(text: str) -> str | None:
    for token, scale in SCALE_HY:
        if token in text:
            return scale
    return None


def _currency_hy(text: str) -> str | None:
    if "ամն դոլար" in text:
        return "usd"
    if "հհ դրամ" in text:
        return "amd"
    if re.search(r"\bհատ\b", text) or text.endswith(" հատ"):
        return "piece"
    return None


def parse_unit(label_en: str | None, label_hy: str | None, measure: str | None) -> str | None:
    """Unit stated by the source labels, or None when the labels do not state both scale and unit."""
    en = normalize(label_en)
    hy = normalize(label_hy)
    if measure == "base_index" or re.search(r"\bindex\b", en):
        match = re.search(r"((?:19|20)\d{2})\s*=\s*100", en)
        if match:
            return f"index_{match.group(1)}_100"
    if re.search(r"(?:\(%\)|%)\s*$", en) or re.search(r"(?:\(%\)|%)\s*$", hy):
        return "percent_change" if measure in CHANGE_MEASURES else "percent"
    if re.search(r"\bamd\s*/\s*usd\b", en):
        return "amd_per_usd"
    if re.match(r"^percentage\b", en):
        return "percent"
    if re.search(r"\bmultiplier\b", en):
        return "ratio"
    scale = _scale_en(en) or _scale_hy(hy)
    currency = _currency_en(en) or _currency_hy(hy)
    if currency == "piece":
        return "thousand_piece" if scale == "thousand" else "piece"
    if scale and currency:
        return f"{scale}_{currency}"
    return None


def load_unit_rules() -> list[dict]:
    if not UNIT_RULES_PATH.exists():
        return []
    with UNIT_RULES_PATH.open(encoding="utf-8", newline="") as stream:
        rules = [row for row in csv.DictReader(stream) if row.get("dataset_id") and not row["dataset_id"].startswith("#")]
    for rule in rules:
        if rule["unit_code"] not in UNITS:
            raise ValueError(f"Unknown unit_code {rule['unit_code']!r} in {UNIT_RULES_PATH}")
        if rule["unit_basis"] not in ("cross_check", "inferred", "correction"):
            raise ValueError(f"Unit rules must use unit_basis cross_check, inferred or correction: {rule}")
    return rules


def resolve_unit(dataset_id: str, label_en: str | None, label_hy: str | None, measure: str | None,
                 rules: list[dict]) -> tuple[str | None, str | None, str | None]:
    """Return (unit_code, unit_basis, unit_note).

    Source labels take precedence over cross_check and inferred rules, which only fill units that labels do not
    state. A correction rule replaces a unit that the label states wrongly, as the values prove.
    """
    def matching(rule: dict) -> bool:
        return rule["dataset_id"] == dataset_id and (
            not rule.get("label_regex") or bool(re.search(rule["label_regex"], normalize(label_en))))

    for rule in rules:
        if rule["unit_basis"] == "correction" and matching(rule):
            return rule["unit_code"], rule["unit_basis"], rule["evidence"]
    unit = parse_unit(label_en, label_hy, measure)
    if unit:
        if unit not in UNITS:
            raise ValueError(f"Parsed unit {unit!r} for {label_en!r} is missing from UNITS")
        return unit, "label", None
    for rule in rules:
        if rule["unit_basis"] != "correction" and matching(rule):
            return rule["unit_code"], rule["unit_basis"], rule["evidence"]
    return None, None, None


def export_table_key(table_label: str | None) -> str:
    """Stable key of a JSON export table, e.g. 'export/value_quarter'."""
    return "export/" + (re.sub(r"[^0-9a-z]+", "_", normalize(table_label)).strip("_") or "unlabelled")


def load_scale_breaks() -> list[dict]:
    """Documented periods in which CBA published a series at another scale than its unit."""
    if not SCALE_BREAKS_PATH.exists():
        return []
    with SCALE_BREAKS_PATH.open(encoding="utf-8", newline="") as stream:
        rules = [row for row in csv.DictReader(stream) if row.get("dataset_id")]
    for rule in rules:
        rule["before"] = date.fromisoformat(rule["before"])
        rule["scale_factor"] = float(rule["scale_factor"])
        if rule["scale_factor"] <= 0 or not rule.get("evidence"):
            raise ValueError(f"Scale-break rules need a positive factor and evidence: {rule}")
    return rules


# Sign of the period values of a year-to-date flow: income, expenses, premiums and claims cannot be negative,
# profits, losses, net provisions and net income can.
FLOW_SIGNS = {"non_negative", "signed"}


def load_series_rules() -> tuple[list[dict], list[dict]]:
    """Documented accumulation rules and label corrections (data/metadata/accumulation.csv, label_corrections.csv)."""
    rules = []
    for path in (ACCUMULATION_PATH, LABEL_CORRECTIONS_PATH):
        if not path.exists():
            rules.append([])
            continue
        with path.open(encoding="utf-8", newline="") as stream:
            rows = [row for row in csv.DictReader(stream) if row.get("dataset_id")]
        if any(not row.get("evidence") for row in rows):
            raise ValueError(f"Every rule of {path.name} needs evidence")
        rules.append(rows)
    accumulation, corrections = rules
    if any(rule["accumulation"] != "year_to_date" for rule in accumulation):
        raise ValueError("The only documented accumulation is year_to_date")
    if any(rule.get("flow_sign") not in FLOW_SIGNS for rule in accumulation):
        raise ValueError(f"Every accumulation rule needs a flow_sign of {sorted(FLOW_SIGNS)}")
    return accumulation, corrections


def apply_series_rules(series: list[dict], accumulation: list[dict], corrections: list[dict]) -> dict[str, int]:
    """Set dim_series.accumulation and correct labels that CBA publishes wrongly; every rule must match a series.

    Labels are matched by their normalized published English text, so series identifiers do not change; the
    published labels stay in source_text and observation_source.
    """
    counts = {"year_to_date": 0, "label_corrections": 0}
    used = set()
    for record in series:
        label = normalize(record.get("label_en"))
        matched = [index for index, rule in enumerate(accumulation)
                   if record["dataset_id"] == rule["dataset_id"] and re.search(rule["label_regex"], label)]
        if len(matched) > 1:
            raise ValueError(f"Accumulation rules {matched} all match series {record['series_id']}")
        for index in matched:
            record.update(accumulation=accumulation[index]["accumulation"], flow_sign=accumulation[index]["flow_sign"])
            counts["year_to_date"] += 1
            used.add(("accumulation", index))
        for index, rule in enumerate(corrections):
            if record["dataset_id"] == rule["dataset_id"] and label == normalize(rule["label_en"]):
                record.update(label_en=rule["label_en_corrected"], label_hy=rule["label_hy_corrected"],
                              label_ru=rule["label_ru_corrected"], label_note=rule["evidence"])
                counts["label_corrections"] += 1
                used.add(("correction", index))
    unused = [("accumulation", index) for index in range(len(accumulation))] + \
        [("correction", index) for index in range(len(corrections))]
    if missing := [key for key in unused if key not in used]:
        raise ValueError(f"Series rules that match no series: {missing}")
    return counts


def apply_scale_breaks(series: list[dict], observations: list[dict], rules: list[dict]) -> int:
    """Set observation.scale_factor so that value * scale_factor is expressed in the series unit."""
    by_id = {record["series_id"]: record for record in series}
    adjusted = 0
    for observation in observations:
        # Statistical overview observations arrive with the scale of the edition they were taken from.
        observation.setdefault("scale_factor", 1.0)
        record = by_id[observation["series_id"]]
        for rule in rules:
            if (record["dataset_id"] == rule["dataset_id"]
                    and (not rule.get("measure_code") or record["measure_code"] == rule["measure_code"])
                    and (not rule.get("label_regex") or re.search(rule["label_regex"], normalize(record["label_en"])))
                    and observation["period_date"] is not None and observation["period_date"] < rule["before"]):
                observation["scale_factor"] = rule["scale_factor"]
                adjusted += 1
                break
    return adjusted


def edge_zero_status(values: list[float]) -> list[str]:
    """Classify each value of a chronologically ordered series.

    CBA exports write 0 both for a true zero and for periods outside an indicator's compiled range
    (for example BPM6 items before 2013). Zero runs at the start or end of a series and series that are
    entirely zero are flagged so that analysts can treat them as missing.
    """
    nonzero = [index for index, value in enumerate(values) if value != 0]
    if not nonzero:
        return ["all_zero_series"] * len(values)
    first, last = nonzero[0], nonzero[-1]
    return ["leading_zero" if index < first else "trailing_zero" if index > last else "reported"
            for index in range(len(values))]


# Value kinds whose levels are checked for implausible values, and kinds that can never be zero.
PLAUSIBILITY_KINDS = {"percentage", "percentage_point", "ratio", "exchange_rate", "index_level"}
NONZERO_KINDS = {"exchange_rate", "index_level"}
# Extremes and the dispersion of individual deals jump by nature, and growth indices swing with base effects.
UNCHECKED_MEASURES = {"maximum", "minimum", "standard_deviation", "lower_quartile", "upper_quartile"}
SPIKE_MIN_VALUES = 8
# Amounts and counts are checked only for a shifted decimal point (see tenfold_jump_status).
AMOUNT_KINDS = {"monetary_amount", "count"}
TENFOLD_RATIO = (9.0, 11.0)
TENFOLD_NEIGHBOUR_SPREAD = 1.1
TENFOLD_MIN_LEVEL = 100.0


def implausible_status(values: list[float], nonzero: bool) -> list[str | None]:
    """Flag values of a chronologically ordered series that cannot be right as published (None: plausible).

    implausible_zero: a zero in a series that cannot be zero (an exchange rate or an index level); CBA writes 0
    for a month without deals. implausible_spike: an isolated value far outside the usual range of the series
    (more than three interquartile ranges beyond the quartiles) that departs from the mean of both neighbours by
    more than 30% of it, by ten times the median step of the series and by five times the difference between
    the neighbours, so that a level shift, an alternation or a trend is not flagged. A departure of one unit of
    the last digit the series is published with is rounding: a share printed 0.00 among 0.01 is no spike.
    """
    status: list[str | None] = ["implausible_zero" if nonzero and value == 0 else None for value in values]
    kept = [index for index, flag in enumerate(status) if flag is None]
    levels = [values[index] for index in kept]
    if len(levels) < SPIKE_MIN_VALUES:
        return status
    places = [len(f"{abs(value):.6f}".rstrip("0").split(".")[1]) for value in levels if value]
    unit = 10.0 ** -statistics.median_low(places) if places else 0.0
    typical = statistics.median(abs(b - a) for a, b in pairwise(levels))
    first_quartile, _, third_quartile = statistics.quantiles(levels, n=4, method="inclusive")
    spread = third_quartile - first_quartile
    low, high = first_quartile - 3 * spread, third_quartile + 3 * spread
    for position in range(1, len(levels) - 1):
        previous, value, following = levels[position - 1:position + 2]
        neighbours = (previous + following) / 2
        departure = abs(value - neighbours)
        if (not low <= value <= high and departure > 10 * typical and departure > 5 * abs(following - previous)
                and departure > 0.3 * abs(neighbours) and departure > unit * (1 + 1e-9)):
            status[kept[position]] = "implausible_spike"
    return status


def tenfold_jump_status(values: list[float], periods: list[date] | None = None) -> list[str | None]:
    """Flag a value of an amount or count that is ten times larger or smaller than both its neighbours.

    Amounts and counts swing by nature, so only the signature of a shifted decimal point is flagged: the value is
    9 to 11 times (or a ninth to an eleventh of) the mean of the neighbouring periods, which agree within 10%, and
    all three are positive and at least 100. A jump that recurs in the same calendar month in two other years
    (contracts that expire every December) is seasonal and is not flagged.
    """
    status: list[str | None] = [None] * len(values)
    low, high = TENFOLD_RATIO

    def direction(position: int, strict: bool) -> int:
        previous, value, following = values[position - 1:position + 2]
        if min(previous, following) < TENFOLD_MIN_LEVEL or value <= 0:
            return 0
        if strict and max(previous, following) / min(previous, following) > TENFOLD_NEIGHBOUR_SPREAD:
            return 0
        if strict:
            neighbours = (previous + following) / 2
            return 1 if low <= value / neighbours <= high else -1 if low <= neighbours / value <= high else 0
        return 1 if value > 5 * max(previous, following) else -1 if value < min(previous, following) / 5 else 0

    seasonal: Counter = Counter()
    if periods is not None:
        for position in range(1, len(values) - 1):
            if found := direction(position, strict=False):
                seasonal[(periods[position].month, found)] += 1
    for position in range(1, len(values) - 1):
        found = direction(position, strict=True)
        if found and (periods is None or seasonal[(periods[position].month, found)] < 3):
            status[position] = "implausible_spike"
    return status


def flag_implausible(series: list[dict], observations: list[dict], units: dict[str, dict]) -> dict[str, int]:
    """Set value_status of implausible reported values in place (the value is kept); return counts by status."""
    checked = {}
    for record in series:
        kind = units.get(record.get("unit_code") or "", {}).get("value_kind")
        if record.get("measure_code") in UNCHECKED_MEASURES:
            continue
        if kind in PLAUSIBILITY_KINDS:
            checked[record["series_id"]] = kind in NONZERO_KINDS
        elif kind in AMOUNT_KINDS:
            checked[record["series_id"]] = None
    by_series = defaultdict(list)
    for observation in observations:
        if (observation["series_id"] in checked and observation.get("value_status", "reported") == "reported"
                and observation.get("value") is not None and observation.get("period_date") is not None):
            by_series[observation["series_id"]].append(observation)
    counts: Counter = Counter()
    for series_id, items in by_series.items():
        items.sort(key=lambda observation: observation["period_date"])
        values = [observation["value"] * observation.get("scale_factor", 1.0) for observation in items]
        statuses = (tenfold_jump_status(values, [observation["period_date"] for observation in items])
                    if checked[series_id] is None
                    else implausible_status(values, checked[series_id]))
        for observation, status in zip(items, statuses, strict=True):
            if status:
                observation["value_status"] = status
                counts[status] += 1
    return dict(counts)
