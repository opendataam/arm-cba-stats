"""Operation-level market workbooks (sections 286, 290 and 292) as market_operation.

Like the REPO workbook (repo.py), the workbooks of the secondary government-bond market, the interbank credit
market and FX swaps list operations, not time series: every row aggregates the deals of one day with the same
currency and, depending on the market, counterparty types, security or term. They are stored as
market_operation, one row per source row, and v_market_daily derives daily totals by market and currency.

One language version is canonical per market. The interbank and swap workbooks repeat the same rows in both
languages, so the English workbook is canonical and the Armenian rows are matched to it. The Armenian bond
workbook starts in January 2025 while the English one starts in January 2026, so the Armenian workbook is
canonical for bonds and English counterparty names come from the declared category dictionary. Rows of the
other language are matched by date, currency, counterparties, security, amounts, deals and term; rows that
find no partner are counted in meta_market_table.unmatched_other and reported by QC.

Rates are stored in Excel as fractions formatted as percentages (0.0805 is shown as 8.05%) and are kept here in
percent, as in repo_operation.
"""

import logging
import re
from dataclasses import dataclass
from datetime import date

from .repo import excel_date, load_rows
from .series_meta import normalize
from .utils import clean_text, stable_id

log = logging.getLogger(__name__)

# Counterparty categories: normalized Armenian or English source label -> (English, Russian).
CATEGORIES = {
    "bank": ("Bank", "банк"), "բանկ": ("Bank", "банк"),
    "resident": ("Resident", "резидент"), "ռեզիդենտ": ("Resident", "резидент"),
    "non resident": ("Non Resident", "нерезидент"), "non resodent": ("Non Resident", "нерезидент"),
    "ոչ ռեզիդենտ": ("Non Resident", "нерезидент"),
    "fund": ("Fund", "фонд"), "ֆոնդեր": ("Fund", "фонд"),
    "investment organization": ("Investment Organization", "инвестиционная организация"),
    "ներդրումային ընկերություն": ("Investment Organization", "инвестиционная организация"),
    "insurance organization": ("Insurance Organization", "страховая организация"),
    "ապահովագրական նկերություններ": ("Insurance Organization", "страховая организация"),
    "ապահովագրական ընկերություններ": ("Insurance Organization", "страховая организация"),
    "credit organization": ("Credit Organization", "кредитная организация"),
    "վարկային կազմակերպություն": ("Credit Organization", "кредитная организация"),
    "asset manager": ("Asset Manager", "управляющий активами"),
    "ակտիվի կառավարիչ": ("Asset Manager", "управляющий активами"),
    "interbank": ("Interbank", "межбанковские"), "միջբանկ": ("Interbank", "межбанковские"),
    "other": ("Other", "прочие"), "այլ": ("Other", "прочие"),
}
FIELDS = ("operation_date", "currency", "counterparty_1", "counterparty_2", "isin", "maturity_date", "term_days",
          "nominal_value", "amount", "amount_amd", "deals", "rate_weighted_average", "rate_maximum", "rate_minimum")
RATES = ("rate_weighted_average", "rate_maximum", "rate_minimum")


@dataclass(frozen=True)
class Market:
    name: str
    section: int
    en_file: str
    hy_file: str
    canonical: str                   # language whose rows make the table: "en" or "hy"
    first: int                       # first data row
    columns: dict                    # field -> 1-based column, equal in both language versions
    headers: dict                    # language -> {(row, col): expected start of the normalized header}


MARKETS = (
    Market(
        name="government_bonds", section=286, en_file="2.1 Bonds_time_series_eng.xlsx",
        hy_file="2.1 Bonds_time_series_arm.xls", canonical="hy", first=2,
        columns={"operation_date": 1, "currency": 2, "counterparty_1": 3, "counterparty_2": 4, "isin": 5,
                 "maturity_date": 6, "nominal_value": 7, "amount_amd": 8, "deals": 9, "rate_weighted_average": 10,
                 "rate_maximum": 11, "rate_minimum": 12},
        headers={
            "en": {(1, 1): "date", (1, 2): "iso code", (1, 3): "side 1", (1, 4): "side 2", (1, 5): "isin",
                   (1, 6): "maturity date", (1, 7): "nominal value", (1, 8): "turnover value (amd)",
                   (1, 9): "quantity", (1, 10): "weighted average", (1, 11): "maximum", (1, 12): "minimum"},
            "hy": {(1, 1): "ամսաթիվ", (1, 2): "iso կոդը", (1, 3): "կողմ 1", (1, 4): "կողմ 2",
                   (1, 5): "թողարկման համար", (1, 6): "մարման ամսաթիվ", (1, 7): "անվանական արժեք",
                   (1, 8): "գործարքի ծավալ (դրամ)", (1, 9): "գործարքի քանակ", (1, 10): "միջին կշռված",
                   (1, 11): "առավելագույն", (1, 12): "նվազագույն"},
        }),
    Market(
        name="interbank_loans", section=290, en_file="2.1 Interbank loans_Time_series_eng.xls",
        hy_file="2.1 Interbank loans_Time_series_arm.xls", canonical="en", first=7,
        columns={"operation_date": 1, "currency": 2, "amount": 3, "rate_weighted_average": 4, "rate_maximum": 5,
                 "rate_minimum": 6, "deals": 7, "term_days": 8},
        headers={
            "en": {(5, 1): "date", (5, 2): "currency iso code", (5, 3): "volume", (5, 4): "interest rate",
                   (6, 4): "weighted average", (6, 5): "maximum", (6, 6): "minimum", (5, 7): "quantity",
                   (5, 8): "number of days"},
            "hy": {(5, 1): "ամսաթիվ", (5, 2): "գործարքի արժույթի iso", (5, 3): "գործարքի գումար",
                   (6, 4): "միջին կշռված", (6, 5): "առավելագույն", (6, 6): "նվազագույն",
                   (5, 7): "գործարքի քանակ", (5, 8): "գործարքի ժամկետ"},
        }),
    Market(
        name="fx_swaps", section=292, en_file="2.2 Swap_time_series_eng.xls", hy_file="2.2 Swap_time_series_arm.xls",
        canonical="en", first=5,
        columns={"operation_date": 1, "counterparty_1": 2, "term_days": 3, "currency": 4, "amount": 5,
                 "amount_amd": 6, "deals": 7, "rate_weighted_average": 8},
        headers={
            "en": {(3, 1): "date", (3, 2): "counterparties", (3, 3): "maturity", (3, 4): "iso code of underlying",
                   (3, 5): "spot leg notional amount", (4, 5): "in underlying currency", (4, 6): "amd equivalent",
                   (3, 7): "number of transactions", (3, 8): "weighted average interest rate"},
            "hy": {(3, 1): "ամսաթիվ", (3, 2): "գործարքի կողմերը", (3, 3): "ժամկետ", (3, 4): "սվոփի հիմքում",
                   (4, 6): "դրամային համարժեք", (3, 7): "գործարքների քանակ", (3, 8): "միջին կշռված"},
        }),
)


def category(label: str | None) -> tuple[str | None, str | None]:
    if label is None:
        return None, None
    found = CATEGORIES.get(normalize(label))
    if found is None:
        raise ValueError(f"Unknown counterparty category {label!r}; declare it in markets.CATEGORIES")
    return found


def day(text: str | None, value: float | None) -> date | None:
    if value is not None:
        return excel_date(value)
    if text and (match := re.fullmatch(r"(\d{1,2})[/.](\d{1,2})[/.]((?:19|20)\d{2})", text)):
        return date(int(match.group(3)), int(match.group(2)), int(match.group(1)))
    return None


def check_headers(rows: dict, expected: dict, file_name: str) -> None:
    for (row, col), start in expected.items():
        found = normalize(rows.get(row, {}).get(col, (None, None))[0])
        if not found.startswith(start):
            raise ValueError(f"{file_name}: header {found!r} at row {row}, column {col} does not start with {start!r}")


def read_operations(rows: dict, market: Market) -> list[dict]:
    """Source rows with a date as field dictionaries; labels as published, rates as fractions."""
    records = []
    for row, cells in sorted(rows.items()):
        if row < market.first:
            continue
        values = {field: cells.get(col, (None, None)) for field, col in market.columns.items()}
        operation_date = day(*values["operation_date"])
        if operation_date is None:
            continue
        record = {"source_row": row, "operation_date": operation_date}
        for field in FIELDS[1:]:
            text, value = values.get(field, (None, None))
            if field in ("currency", "counterparty_1", "counterparty_2", "isin"):
                record[field] = clean_text(text)
            elif field == "maturity_date":
                record[field] = day(text, value)
            elif field in ("term_days", "deals"):
                record[field] = int(value) if value is not None else None
            else:
                record[field] = value
        records.append(record)
    return records


def match_key(record: dict) -> tuple:
    def amount(field):
        return round(record[field], 2) if record.get(field) is not None else None
    return (record["operation_date"], record["currency"], category(record.get("counterparty_1"))[0],
            category(record.get("counterparty_2"))[0], record.get("isin"), amount("nominal_value"), amount("amount"),
            amount("amount_amd"), record.get("deals"), record.get("term_days"))


def parse_market(connection, market: Market, files: dict) -> tuple[list[dict], dict]:
    sources = {lang: files.get((lang, name)) for lang, name in (("en", market.en_file), ("hy", market.hy_file))}
    status = {"market": market.name, "section_id": market.section, "source_lang": market.canonical,
              "en_file_id": sources["en"]["file_id"] if sources["en"] else None,
              "hy_file_id": sources["hy"]["file_id"] if sources["hy"] else None,
              "operations": 0, "matched": 0, "unmatched_other": 0, "daily_differences": 0, "status": "ok",
              "error": None}
    canonical = sources[market.canonical]
    if canonical is None:
        status.update(status="missing", error=f"Workbook {getattr(market, f'{market.canonical}_file')} was not collected")
        return [], status
    other_lang = "hy" if market.canonical == "en" else "en"
    operations = {}
    for lang, file in sources.items():
        if file is None:
            continue
        rows = load_rows(connection, file["file_id"])
        check_headers(rows, market.headers[lang], file["original_filename"])
        operations[lang] = read_operations(rows, market)
    partners = {}
    for record in operations.get(other_lang, []):
        partners.setdefault(match_key(record), []).append(record)
    records, occurrences, matched = [], {}, 0
    for source in operations[market.canonical]:
        candidates = partners.get(match_key(source))
        partner = candidates.pop(0) if candidates else None
        matched += partner is not None
        english = source if market.canonical == "en" else partner
        armenian = partner if market.canonical == "en" else source
        labels = {}
        for side in ("counterparty_1", "counterparty_2"):
            en_label, ru_label = category(source.get(side))
            labels[side] = en_label
            labels[f"{side}_ru"] = ru_label
            labels[f"{side}_hy"] = armenian.get(side) if armenian else None
        identity = (market.name, source["operation_date"], source["currency"], labels["counterparty_1"],
                    labels["counterparty_2"], source.get("isin"), source.get("term_days"))
        occurrences[identity] = occurrences.get(identity, 0) + 1
        record = {
            "operation_id": stable_id("market", *identity, occurrences[identity]), "market": market.name,
            "section_id": market.section, **{field: source.get(field) for field in FIELDS}, **labels,
            "source_lang": market.canonical,
            "en_file_id": sources["en"]["file_id"] if english else None,
            "en_source_row": english["source_row"] if english else None,
            "hy_file_id": sources["hy"]["file_id"] if armenian else None,
            "hy_source_row": armenian["source_row"] if armenian else None,
            "rate_difference": None,
        }
        for field in RATES:
            if record[field] is not None:
                record[field] *= 100
        if partner:
            differences = [abs(source[field] - partner[field]) * 100 for field in RATES
                           if source.get(field) is not None and partner.get(field) is not None]
            record["rate_difference"] = max(differences, default=0.0)
        records.append(record)
    status.update(operations=len(records), matched=matched,
                  unmatched_other=len(operations.get(other_lang, [])) - matched,
                  daily_differences=daily_differences(operations[market.canonical], operations.get(other_lang, [])))
    return records, status


def daily_differences(canonical: list[dict], other: list[dict]) -> int:
    """Day-currency groups whose amounts or deals differ between the languages, over the other's date range.

    Rows may be split or labelled differently in the two versions (the English bond workbook merges some rows
    and orders some counterparty pairs the other way round), but daily totals must agree.
    """
    if not other:
        return 0
    start, end = min(row["operation_date"] for row in other), max(row["operation_date"] for row in other)

    def totals(rows):
        result = {}
        for row in rows:
            if start <= row["operation_date"] <= end:
                total = result.setdefault((row["operation_date"], row["currency"]), [0.0, 0.0, 0.0, 0])
                for index, field in enumerate(("nominal_value", "amount", "amount_amd")):
                    total[index] += row.get(field) or 0.0
                total[3] += row.get("deals") or 0
        return result

    left, right = totals(canonical), totals(other)
    return sum(1 for key in left.keys() | right.keys()
               if key not in left or key not in right
               or any(abs(a - b) > 1e-6 * max(1.0, abs(a)) for a, b in zip(left[key], right[key], strict=True)))


def parse_markets(connection, files: list[dict]) -> tuple[list[dict], list[dict]]:
    """Return (market_operation records, meta_market_table records); a failing market is reported, not guessed."""
    by_name = {(row["lang"], row["original_filename"]): row for row in files
               if row["status"] == "ok" and row["file_kind"] == "linked_document"}
    records, statuses = [], []
    for market in MARKETS:
        try:
            market_records, status = parse_market(connection, market, by_name)
        except (ValueError, KeyError) as error:
            market_records = []
            status = {"market": market.name, "section_id": market.section, "source_lang": market.canonical,
                      "en_file_id": None, "hy_file_id": None, "operations": 0, "matched": 0, "unmatched_other": 0,
                      "daily_differences": 0, "status": "error", "error": str(error)}
        if status["status"] == "ok":
            log.info("Market %s: %d operations, %d matched to the other language, %d other-language rows unmatched, "
                     "%d differing daily totals", market.name, status["operations"], status["matched"],
                     status["unmatched_other"], status["daily_differences"])
        else:
            log.error("Market %s: %s", market.name, status["error"])
        records.extend(market_records)
        statuses.append(status)
    return records, statuses
