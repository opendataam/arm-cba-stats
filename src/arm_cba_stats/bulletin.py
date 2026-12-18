"""Armenian-only tables of the monthly Statistical overview (section 261).

The Statistical overview is the statistics part of the monthly CBA bulletin and is published only in Armenian. Every
edition repeats the same tables with a short window: December of the previous year and the months of the current
year. Tables that repeat another section (balance of payments, investment position, external debt, monetary
aggregates, analytical accounts, loans and deposits by sector) are not normalized again; the tables declared here
have no other machine-readable source. Editions are merged: a period takes the value of the latest edition that
contains it (at the highest precision any edition gives that value), and every edition is kept in observation_source
with its difference from that value (a revision).
"""

from __future__ import annotations

import calendar
import json
import logging
import math
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from itertools import pairwise
from typing import NamedTuple

from . import series_meta
from .parser import period
from .utils import clean_text, stable_id
from .workbook_series import HY_MONTHS, Grid, cell_ref, load_grid, month_number

log = logging.getLogger(__name__)

MONTH_NAMES = list(HY_MONTHS)  # Armenian month names, January first

SECTION = 261
CONTENTS_SHEET = "Բովանդակություն"
# Initial letter of every Armenian month name; the source heads monthly columns with these letters only.
INITIALS = {1: "Հ", 2: "Փ", 3: "Մ", 4: "Ա", 5: "Մ", 6: "Հ", 7: "Հ", 8: "Օ", 9: "Ս", 10: "Հ", 11: "Ն", 12: "Դ"}
LETTER = re.compile(r"^([ԴՀՓՄԱՕOՍՆ])\s*(\d{1,2})?$")
DATE = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.((?:19|20)\d{2})\b")
FOOTNOTE = re.compile(r"(?<=[Ա-և\s.)`՝])\s*\d(?:\s*,\s*\d)*$")
SKIP = re.compile(r"^(այդ թվում[՝`':]*|որից[՝`':]*)$")
TOTAL = re.compile(r"^ընդամենը\b")
# Heading rows that never carry values; values in them mean that the edition's values are shifted against the labels.
HEADING = re.compile(r"^(այդ թվում[՝`':]*|որից[՝`':]*|այլ ցուցանիշներ)$")
CURRENCIES = {
    "ամն դոլար": "usd", "եվրո": "eur", "ռդ ռուբլի": "rub", "ռուսական ռուբլի": "rub",
    "անգլիական ֆունտ ստեռլինգ": "gbp", "շվեյցարական ֆրանկ": "chf", "վրացական լարի": "gel",
    "չինական յուան": "cny", "արաբական դիրհամ": "aed",
}


@dataclass(frozen=True)
class BulletinTable:
    key: str
    sheet: str                       # sheet name, identical in every edition
    layout: str                      # columns: indicators down, months across; rows: months down, indicators across;
                                     # daily: days down, months across; cross_section: indicators down, column
                                     # headers across and the edition month as the only period
    unit: str | None
    frequency: str = "monthly"
    measure: str = "value"
    unit_text: str | None = None     # regex that a title or unit row must contain, guarding the declared unit
    units: tuple = ()                # (regex on the normalized label path, unit, measure); {cur} = currency code
    levels: tuple = ()               # columns: regexes of group levels for rows that carry values themselves
    leaf_pattern: str | None = None  # columns: rows that are children of the current group
    skip_rows: str | None = None     # label rows that are neither groups nor series
    label: str | None = None         # daily: the single series label
    scale_rules: tuple = ()          # (label regex, first edition "YYYY-MM", factor): rows published at another scale
                                     # than the unit row states; value * factor is expressed in the series unit


def bulletin_unit(scale: str, currency: str) -> str:
    """Unit '<scale> <currency>' for foreign-currency amounts, registered on first use."""
    code = f"{scale}_{currency}"
    if code not in series_meta.UNITS:
        factor = {"thousand": 1e3, "million": 1e6}[scale]
        hy = {"thousand": "հազար", "million": "մլն"}[scale]
        ru = {"thousand": "тыс.", "million": "млн"}[scale]
        series_meta.UNITS[code] = (currency.upper(), factor, "monetary_amount", f"{hy} {currency.upper()}",
                                   f"{scale.title()} {currency.upper()}", f"{ru} {currency.upper()}")
    return code


def clean(text: str | None) -> str | None:
    text = clean_text(text)
    if not text:
        return None
    text = FOOTNOTE.sub("", text).strip(" ,:")
    return text or None


def norm(text: str) -> str:
    return series_meta.normalize(text).replace("՝", "").replace("`", "").strip()


@dataclass
class Item:
    path: tuple
    values: dict = field(default_factory=dict)  # period -> (value, raw period, cell reference)


# ------------------------------------------------------------------------------------------------- periods


def letter_columns(grid: Grid, row: int) -> dict[int, tuple[str, int | None]]:
    found = {}
    for col in range(2, grid.max_col + 1):
        text = clean_text(grid.text(row, col))
        if text and (match := LETTER.match(text.replace(" ", " "))):
            digits = match.group(2)
            year = 2000 + int(digits) if digits and len(digits) == 2 else None
            found[col] = (match.group(1).replace("O", "Օ"), year)
    return found


def date_columns(grid: Grid, row: int) -> dict[int, date]:
    found = {}
    for col in range(2, grid.max_col + 1):
        text = clean_text(grid.text(row, col))
        matches = DATE.findall(text or "")
        if len(matches) == 1:  # a column of changes between two dates names both
            month, year = int(matches[0][1]), int(matches[0][2])
            if 1 <= month <= 12:
                found[col] = date(year, month, calendar.monthrange(year, month)[1])
    return found


def year_at(grid: Grid, row: int, col: int) -> int | None:
    value = grid.number(row, col) if row else None
    return int(value) if value is not None and 1990 < value < 2100 and float(value).is_integer() else None


def month_periods(grid: Grid) -> tuple[int, dict[int, tuple[date, str]]]:
    """Locate the row of month letters or dates and return its columns with period end dates.

    A letter alone is ambiguous (Հ is January, June, July or October), so months are counted on from the first
    column, which must be unambiguous, and every letter is checked against the counted month. Years come from the
    row above or from a two-digit suffix ("Դ 25"); a one-digit suffix is a footnote mark.
    """
    for row in range(1, min(grid.max_row, 15) + 1):
        letters = letter_columns(grid, row)
        if len(letters) >= 2 or (len(letters) == 1 and year_at(grid, row - 1, min(letters))):
            periods, month, year = {}, None, None
            for col in sorted(letters):
                letter, explicit = letters[col]
                explicit = explicit or year_at(grid, row - 1, col)
                if month is None:
                    candidates = [number for number, initial in INITIALS.items() if initial == letter]
                    if len(candidates) != 1 or explicit is None:
                        raise ValueError(f"First month column {cell_ref(row, col)} is ambiguous")
                    month, year = candidates[0], explicit
                else:
                    month, year = (1, year + 1) if month == 12 else (month + 1, year)
                    if INITIALS[month] != letter or (explicit is not None and explicit != year):
                        raise ValueError(f"Month column {cell_ref(row, col)} ({letter} {explicit}) breaks the sequence")
                periods[col] = (date(year, month, calendar.monthrange(year, month)[1]),
                                f"{year}-{month:02d} ({clean_text(grid.text(row, col))})")
            return row, periods
        dates = date_columns(grid, row)
        if len(dates) >= 2:
            ordered = [dates[col] for col in sorted(dates)]
            if any(right <= left for left, right in pairwise(ordered)):
                # The March 2026 edition of 8.3 heads its March column "31.01.2026": a misdated heading cannot be
                # told from a misplaced column, so the edition of the table is not read.
                raise ValueError(f"Date columns of row {row} are not in date order: a heading is misdated")
            return row, {col: (value, clean_text(grid.text(row, col))) for col, value in dates.items()}
    raise ValueError("No row of month letters or dates")


def month_of(text: str | None) -> int | None:
    text = norm(text or "")
    return month_number(text) if text and " " not in text else None


MONTH_WORDS = re.compile(r"((?:[Ա-Ֆ]+\s+)*?)([Ա-Ֆ]+)(\s+ԱՄՍՎԱ\b)")


def title_month(title: str | None) -> tuple[int, str] | None:
    """Month that a title names before "ԱՄՍՎԱ" ("of the month"), and the words naming it.

    Words left of the month that begin a month name are leftovers of an earlier edition's month and belong to it:
    the November 2025 edition of 5.7 reads "ՀՈԿՏԵՄԲԵ ՆՈՅԵՄԲԵՐ ԱՄՍՎԱ".
    """
    for match in MONTH_WORDS.finditer(clean_text(title) or ""):
        month = month_of(match.group(2))
        if month:
            words, named = match.group(1).split(), [match.group(2)]
            while words and len(words[-1]) >= 3 and any(name.upper().startswith(words[-1]) for name in MONTH_NAMES):
                named.insert(0, words.pop())
            return month, " ".join(named)
    return None


def retitled(title: str, month: int) -> str:
    """The title naming another month, as it reads in that month's edition."""
    named = title_month(title)
    if named is None:
        raise ValueError(f"No month in the title {title!r}")
    return clean_text(title).replace(f"{named[1]} ԱՄՍՎԱ", f"{MONTH_NAMES[month - 1].upper()} ԱՄՍՎԱ", 1)


# ------------------------------------------------------------------------------------------------- layouts


def has_numbers(grid: Grid, row: int) -> bool:
    return any(grid.number(row, col) is not None for col in range(2, grid.max_col + 1))


def column_paths(grid: Grid, headers: list[int]) -> dict[int, list[str]]:
    """Labels of the value columns from consecutive header rows, top to bottom.

    A merged header cell holds its text in its first column only, so an empty header cell takes the text on its left,
    unless a header row above starts a new group in this column.
    """
    paths: dict[int, list[str]] = {}
    previous: dict[int, str | None] = {}
    for col in range(2, grid.max_col + 1):
        path = []
        for level, header in enumerate(headers):
            label = clean(grid.text(header, col))
            parent_starts = any(clean(grid.text(upper, col)) for upper in headers[:level])
            if label is None and not parent_starts and col > 2:
                label = previous.get(header)
            previous[header] = label
            if label and (not path or path[-1] != label):
                path.append(label)
        paths[col] = path
    return paths


def columns_items(grid: Grid, table: BulletinTable) -> list[Item]:
    period_row, periods = month_periods(grid)
    rows = []
    for row in range(period_row + 1, grid.max_row + 1):
        raw = clean_text(grid.text(row, 1))
        if raw and re.match(r"^\d+\s", raw) and not has_numbers(grid, row):
            break  # footnotes below the table
        label = clean(raw)
        values = has_numbers(grid, row)
        if label and values and HEADING.match(norm(label)):
            raise ValueError(f"Heading row {row} ({label!r}) holds values: the values are shifted against the labels")
        if not label or (not values and SKIP.match(norm(label))) or (
                table.skip_rows and re.search(table.skip_rows, norm(label))):
            continue
        rows.append((row, label, values))
    while rows and not rows[-1][2]:
        rows.pop()
    items, stack = [], []
    for row, label, values in rows:
        text = norm(label)
        level = next((index for index, pattern in enumerate(table.levels) if re.search(pattern, text)), None)
        if level is not None:
            stack = stack[:level] + [label]
            path = list(stack)
        elif not values:
            # A heading row without values groups the rows below it; in a table with declared levels an empty row
            # (an instrument without any deal in the window) leaves the group structure unchanged.
            if not table.levels:
                stack = [label]
            continue
        elif table.leaf_pattern is None or re.search(table.leaf_pattern, text):
            path = stack + [label]
        else:
            stack, path = [], [label]
        if not values:
            continue
        item = Item(tuple(path))
        for col, (period_date, raw_period) in periods.items():
            value = grid.number(row, col)
            if value is not None:
                item.values[period_date] = (value, raw_period, cell_ref(row, col))
        items.append(item)
    return items


def rows_items(grid: Grid, table: BulletinTable) -> list[Item]:
    """Months down column A under year rows; column labels from the header rows of every table part.

    A row with text in the value columns and no numbers is a header row; consecutive header rows form the column
    labels of the part below them (5.16 has a purchase part and a sale part). A row with only a text in column A
    names a group, such as a currency; "Ընդամենը" rows are annual totals, not months.
    """
    items: dict[tuple, Item] = {}
    headers: list[int] = []
    parts: list[set] = []
    in_header = False
    year, group = None, None
    for row in range(1, grid.max_row + 1):
        first = clean_text(grid.text(row, 1))
        numbers = has_numbers(grid, row)
        found_year = year_at(grid, row, 1) or (int(first) if first and re.fullmatch(r"(19|20)\d{2}", first) else None)
        month = month_of(first) if found_year is None else None
        texts = any(clean_text(grid.text(row, col)) and grid.number(row, col) is None
                    for col in range(2, grid.max_col + 1))
        if texts and not numbers and found_year is None and month is None:
            if not in_header:
                parts.append(set())
            headers = headers + [row] if in_header else [row]
            in_header = True
            group = None
            continue
        in_header = False
        if not headers:
            continue
        if found_year is not None:
            year = found_year
            continue
        if month is None:
            if first and not numbers and not SKIP.match(norm(first)):
                group = clean(first)
            elif first and numbers and not TOTAL.match(norm(first)):
                raise ValueError(f"Row {row} ({first!r}) has values but no month")
            continue
        if year is None:
            raise ValueError(f"Month row {row} without a year")
        period_date = date(year, month, calendar.monthrange(year, month)[1])
        parts[-1].add(period_date)
        for col, path in column_paths(grid, headers).items():
            value = grid.number(row, col)
            if value is None or not path:
                continue
            key = (group, *path) if group else tuple(path)
            item = items.setdefault(key, Item(key))
            item.values[period_date] = (value, f"{year} {first}", cell_ref(row, col))
    if len({frozenset(part) for part in parts if part}) > 1:
        # One edition heads the sale part of 5.16 with the previous year: its months cannot be trusted.
        raise ValueError("The parts of the table cover different periods")
    return list(items.values())


def daily_items(grid: Grid, table: BulletinTable) -> list[Item]:
    period_row, periods = month_periods(grid)
    item = Item((table.label,))
    for row in range(period_row + 1, grid.max_row + 1):
        day = grid.number(row, 1)
        if day is None or not float(day).is_integer() or not 1 <= day <= 31:
            continue
        for col, (month_end, raw_period) in periods.items():
            value = grid.number(row, col)
            if value is None:
                continue
            if day > month_end.day:
                raise ValueError(f"Day {int(day)} of {month_end:%Y-%m} has a value in {cell_ref(row, col)}")
            item.values[month_end.replace(day=int(day))] = (value, f"{raw_period} {int(day)}", cell_ref(row, col))
    return [item]


def is_text(grid: Grid, row: int, col: int) -> bool:
    text = clean_text(grid.text(row, col))
    return bool(text) and grid.number(row, col) is None and not re.fullmatch(r"[-–—]", text)


def cross_section_items(grid: Grid, table: BulletinTable, edition: date | None = None) -> list[Item]:
    """Labels down and column headers across, one value per cell for the month of the edition (5.7: interest rates
    by marz, currency, lender and maturity).

    Every part of the table starts with header rows (text in the value columns, no numbers) that label the columns of
    the rows below them; 5.7 has an AMD part and a foreign-currency part. A dash is a cell without loans. The month
    comes from the edition, not from the title: the June 2026 workbook still names May in its title (title_month).
    """
    if edition is None:
        raise ValueError("A cross-section takes its period from the edition")
    items: list[Item] = []
    headers: list[int] = []
    in_header = False
    for row in range(1, grid.max_row + 1):
        numbers = has_numbers(grid, row)
        if not numbers and any(is_text(grid, row, col) for col in range(2, grid.max_col + 1)):
            headers = headers + [row] if in_header else [row]
            in_header = True
            continue
        in_header = False
        if not numbers:
            continue  # title, empty rows, footnotes and rows of dashes only
        label = clean(grid.text(row, 1))
        if not headers or not label:
            raise ValueError(f"Row {row} has values {'without a label' if headers else 'above the column headers'}")
        for col, path in column_paths(grid, headers).items():
            value = grid.number(row, col)
            if value is not None:
                if not path:
                    raise ValueError(f"Value in {cell_ref(row, col)} under no column header")
                items.append(Item((label, *path), {edition: (value, f"{edition:%Y-%m}", cell_ref(row, col))}))
    return items


LAYOUTS = {"columns": columns_items, "rows": rows_items, "daily": daily_items, "cross_section": cross_section_items}


def read_items(grid: Grid, table: BulletinTable, edition: date) -> list[Item]:
    if table.layout == "cross_section":
        return cross_section_items(grid, table, edition)
    return LAYOUTS[table.layout](grid, table)


# ---------------------------------------------------------------------------------------------- editions


def edition_date(connection, file_id: str) -> date | None:
    row = connection.execute("SELECT sheet_index FROM meta_sheet WHERE file_id = ? AND sheet_name = ?",
                             [file_id, CONTENTS_SHEET]).fetchone()
    if not row:
        return None
    grid = load_grid(connection, file_id, row[0])
    for r in range(1, 6):
        for c in range(1, 4):
            text = norm(grid.text(r, c) or "")
            if match := re.fullmatch(r"(\S+)\s+((?:19|20)\d{2})", text):
                month = month_of(match.group(1))
                if month:
                    year = int(match.group(2))
                    return date(year, month, calendar.monthrange(year, month)[1])
    return None


def editions(connection, files: list[dict]) -> list[tuple[date, dict]]:
    """Workbook editions, and the PDF editions of the months without a workbook (January-July 2025)."""
    from .bulletin_pdf import pdf_edition

    def overview(file, extension):
        return file["status"] == "ok" and file["format"] == extension and re.search(
            r"(?i)statistical.overview", file.get("original_filename") or "")

    found = []
    for file in files:
        if not overview(file, "xlsx"):
            continue
        edition = edition_date(connection, file["file_id"])
        if edition is None:
            log.warning("Statistical overview %s: no edition month on the contents sheet", file["original_filename"])
            continue
        found.append((edition, file))
    months = {edition for edition, _ in found}
    for file in sorted(files, key=lambda item: item.get("original_filename") or ""):
        if overview(file, "pdf") and (edition := pdf_edition(connection, file["file_id"])) and edition not in months:
            found.append((edition, file))  # PDFs without a text layer have no edition month and are skipped
            months.add(edition)
    return sorted(found, key=lambda pair: pair[0])


class Source(NamedTuple):
    edition: date
    value: float
    raw: str                         # the published period
    section: str                     # sheet and cell of a workbook, or table and page of a PDF edition
    file: dict
    factor: float                    # scale rule: value * factor is expressed in the series unit
    rounding: float = 0.0            # half a unit of the last digit the value carries (see stored_rounding)
    text: str | None = None          # the printed value of a PDF edition

    @property
    def scaled(self) -> float:
        return self.value * self.factor


def stored_rounding(value: float) -> float:
    """Half a unit of the last decimal a workbook value carries.

    Editions store values at different precision: most hold tables 8.2, 8.4 and 8.6 in whole units, while the May and
    July 2026 editions hold decimals (11306.147 for May 2026, which the June edition holds as 11306), and some ratios
    come with one decimal in one edition and two in the next. A zero carries no rounding.
    """
    if value == 0:
        return 0.0
    for decimals in range(7):
        if abs(value - round(value, decimals)) <= 2 * math.ulp(value):  # 5672.238085000001 has six decimals
            return 0.5 * 10.0 ** -decimals
    return 0.0


def same_value(left: Source, right: Source) -> bool:
    """Equal within the rounding of the less precise of the two values."""
    tolerance = max(1e-6 * max(1.0, abs(left.scaled)), left.rounding * abs(left.factor),
                    right.rounding * abs(right.factor))
    return abs(left.scaled - right.scaled) <= tolerance + 1e-12


def resolve(candidates: dict[date, list[Source]]) -> dict[date, Source]:
    """Choose one value per period among the editions that publish it.

    The latest edition holds the value: a later edition revises the earlier ones, even when several earlier editions
    agree. An earlier value that equals it within the rounding of the less precise one is the same value at a higher
    precision and is kept instead (PDF editions print rounded values; workbook editions store values in whole units or
    with decimals). An undeclared change of scale is not guessed here: the bulletin_scale_conflicts check reports a
    thousandfold difference between editions in either direction, and a scale rule of the table resolves it.
    """
    chosen = {}
    for period_date, sources in candidates.items():
        newest = max(sources, key=lambda source: (source.edition, -source.rounding))
        same = [source for source in sources if same_value(newest, source)]
        chosen[period_date] = min(same, key=lambda source: (source.rounding, -source.edition.toordinal()))
    return chosen


def month_before(period_date: date) -> date:
    return date(period_date.year, period_date.month, 1) - timedelta(days=1)


def repeats_previous(current: dict[tuple, Source], previous: dict[tuple, Source], cross_section: bool = False) -> bool:
    """A table edition that repeats the previous edition with every month heading moved one month on.

    Both dictionaries map (series key, period) to the edition's value. In such an edition every value equals the
    previous edition's value one month earlier, while most months that both editions publish differ: the June and
    August 2025 editions of 8.3 repeat the May and July editions under new headings. A table of constant values
    is not taken for a repetition, because its common months agree as well. A cross-section has no common months:
    there every value equal to the previous month's is a repetition.
    """
    shifted = common = agreeing = 0
    for (key, period_date), source in current.items():
        earlier = previous.get((key, month_before(period_date)))
        if earlier is not None:
            if not same_value(source, earlier):
                return False
            shifted += 1
        overlap = previous.get((key, period_date))
        if overlap is not None:
            common += 1
            agreeing += same_value(source, overlap)
    if cross_section:
        return shifted >= 4
    return shifted >= 4 and common >= 2 and 2 * agreeing < common


def unit_of(table: BulletinTable, path: tuple) -> tuple[str | None, str]:
    text = " / ".join(norm(part) for part in path)
    currency = next((code for name, code in CURRENCIES.items() if any(norm(part) == name for part in path)), None)
    for pattern, unit, measure in table.units:
        if re.search(pattern, text):
            if "{cur}" in unit:
                if currency is None:
                    raise ValueError(f"No currency in {' / '.join(path)!r} for unit {unit}")
                unit = (series_meta.exchange_unit(currency.upper()) if unit == "amd_per_{cur}"
                        else bulletin_unit(unit.split("_")[0], currency))
            return unit, measure or table.measure
    return table.unit, table.measure


def parse_bulletin_table(connection, table: BulletinTable, found: list[tuple[date, dict]], parser) -> dict:
    from .bulletin_pdf import page_of, printed, rounding, table_grid

    merged: dict[tuple, dict] = {}  # identity -> {"path", "values": period -> [Source]}
    errors, latest, previous = [], None, None
    title_hy = None
    templates = [(edition, file) for edition, file in found if file["format"] == "xlsx"]
    for edition, file in found:
        if file["format"] == "pdf":
            try:
                grid, pages = table_grid(connection, table, file, edition, templates)
                items = read_items(grid, table, edition)
            except ValueError as error:
                errors.append(f"{edition:%Y-%m} (PDF): {error}")
                continue

            def locate(ref, grid=grid, pages=pages):
                return f"{table.sheet}, page {page_of(ref, pages)}", rounding(grid, ref), printed(grid, ref)
        else:
            row = connection.execute("SELECT sheet_index FROM meta_sheet WHERE file_id = ? AND sheet_name = ?",
                                     [file["file_id"], table.sheet]).fetchone()
            if not row:
                errors.append(f"{edition:%Y-%m}: sheet {table.sheet} missing")
                continue
            grid = load_grid(connection, file["file_id"], row[0])
            heading = " ".join(text for r in range(1, 8) if (text := clean_text(grid.text(r, 1))))
            if table.unit_text and not re.search(table.unit_text, norm(heading)):
                errors.append(f"{edition:%Y-%m}: unit text {table.unit_text!r} not found")
                continue
            if table.layout == "cross_section":
                named = title_month(grid.text(3, 1))
                if named is None:
                    errors.append(f"{edition:%Y-%m}: no month in the title")
                    continue
                if named[0] != edition.month:
                    errors.append(f"{edition:%Y-%m}: the title names {named[1]}, read as the edition month")
            try:
                items = read_items(grid, table, edition)
            except ValueError as error:
                errors.append(f"{edition:%Y-%m}: {error}")
                continue

            def locate(ref):
                return f"{table.sheet}!{ref}", None, None
        occurrences: dict[tuple, int] = defaultdict(int)
        reading, values = [], {}  # reading: (key, path, period -> Source); values: (key, period) -> Source
        for item in items:
            identity = tuple(norm(part) for part in item.path)
            occurrences[identity] += 1
            key = (*identity, occurrences[identity])
            factor = next((rule_factor for pattern, first_edition, rule_factor in table.scale_rules
                           if f"{edition:%Y-%m}" >= first_edition and re.search(pattern, " / ".join(identity))), 1.0)
            sources = {}
            for period_date, (value, raw, ref) in item.values.items():
                section, rounded, text = locate(ref)
                rounded = stored_rounding(value) if rounded is None else rounded
                sources[period_date] = values[(key, period_date)] = Source(edition, value, raw, section, file, factor,
                                                                           rounded, text)
            reading.append((key, item.path, sources))
        cross_section = table.layout == "cross_section"
        stale = previous is not None and table.frequency == "monthly" and repeats_previous(values, previous[1],
                                                                                           cross_section)
        if stale:
            errors.append(f"{edition:%Y-%m}{' (PDF)' if file['format'] == 'pdf' else ''}: the values repeat the "
                          f"{previous[0]:%Y-%m} edition" + ("" if cross_section else
                                                            " under month headings moved one month on"))
        previous = (edition, values)
        if stale:
            continue
        for key, path, sources in reading:
            entry = merged.setdefault(key, {"path": path, "values": defaultdict(list), "first": len(merged)})
            entry["path"] = path  # the latest edition names the series
            for period_date, source in sources.items():
                entry["values"][period_date].append(source)
        if file["format"] != "pdf":
            latest = (file, row[0])
            title_hy = clean(grid.text(3, 1)) or title_hy
            if table.layout == "cross_section" and (named := title_month(title_hy)):
                # The series span many editions: the table is named for "the month", not the latest edition's month.
                title_hy = title_hy.replace(f"{named[1]} ԱՄՍՎԱ", "ԱՄՍՎԱ", 1)
    record = {"table_key": table.key, "section_id": SECTION, "sheet_index": latest[1] if latest else 0,
              "en_file_id": None, "hy_file_id": latest[0]["file_id"] if latest else None,
              "series": 0, "observations": 0, "hy_matched": 0, "status": "ok",
              "error": "; ".join(errors) or None}
    if not merged:
        record.update(status="error", error=record["error"] or "No series with values")
        return record
    duplicates = [key for key in merged if key[-1] > 1]
    if duplicates:
        record.update(status="error", error=f"Repeated labels need declared levels: {sorted({k[:-1] for k in duplicates})[:3]}")
        return record
    dataset_id = f"cba_{SECTION}"
    title_text_id = parser.register_text("table_title", f"bulletin/{table.key}", title_hy, None)
    del title_text_id
    measures = {}
    for position, (key, entry) in enumerate(sorted(merged.items(), key=lambda pair: pair[1]["first"]), 1):
        label_hy = " / ".join(entry["path"])
        unit, measure = unit_of(table, entry["path"])
        measures[measure] = measures.get(measure, 0) + 1
        series_id = series_meta.series_id(SECTION, table.frequency, measure, table.key, " / ".join(key[:-1]), key[-1])
        text_id = parser.register_text("series_label", f"bulletin/{table.key}/{position}", label_hy, None)
        last_file = max((source for sources in entry["values"].values() for source in sources),
                        key=lambda source: source.edition).file
        parser.series.append({
            "series_id": series_id, "dataset_id": dataset_id, "source_kind": "bulletin", "table_key": table.key,
            "table_label_ru": parser.translated(title_hy, "ru"),
            "source_file_id": last_file["file_id"], "frequency": table.frequency, "measure_code": measure,
            "unit_code": unit, "unit_basis": "label",
            "unit_note": f"Stated in the Statistical overview, sheet '{table.sheet}'",
            "table_index": latest[1], "row_index": position,
            "label_hy": label_hy, "label_en": parser.translated(label_hy, "en") or label_hy,
            "label_ru": parser.translated(label_hy, "ru"),
            "label_text_id": text_id, "table_label_hy": title_hy, "table_label_en": parser.translated(title_hy, "en"),
            "source_metadata": json.dumps({"table": table.key, "sheet": table.sheet,
                                           "editions": sorted({s.edition.isoformat()[:7] for v in entry["values"].values()
                                                               for s in v})},
                                          ensure_ascii=False),
        })
        records = []
        resolved = resolve(entry["values"])
        for period_date in sorted(entry["values"]):
            sources = sorted(entry["values"][period_date], key=lambda source: source.edition)
            chosen = resolved[period_date]
            canonical = chosen.scaled
            period_label = period_date.isoformat()
            observation_id = stable_id("observation", series_id, period_label)
            records.append({"observation_id": observation_id, "series_id": series_id,
                            **period(period_label, table.frequency), "value": chosen.value,
                            "scale_factor": chosen.factor})
            for source in sources:
                parser.sources.append({
                    "observation_id": observation_id, "file_id": source.file["file_id"], "lang": "hy",
                    "format": source.file["format"], "source_section": source.section, "source_label": label_hy,
                    "source_period": f"{source.raw} [edition {source.edition:%Y-%m}]", "source_value": source.value,
                    "source_value_text": source.text or f"{source.value!r}",
                    "value_difference": source.scaled - canonical,
                })
        statuses = series_meta.edge_zero_status([item["value"] for item in records])
        for item, status in zip(records, statuses, strict=True):
            item["value_status"] = status
        parser.observations.extend(records)
        record["series"] += 1
        record["observations"] += len(records)
    record["hy_matched"] = record["series"]
    return record


def _t(sheet, layout, unit, **kwargs):
    return BulletinTable(f"statistical_overview/{sheet}", sheet, layout, unit, **kwargs)


AMOUNT_COUNT = ((r"քանակ", "piece", None), (r"մլն հհ դրամ", "million_amd", None))
TABLES = [
    _t("3.1", "rows", "million_amd", unit_text=r"մլն հհ դրամ"),
    _t("4.2", "rows", "million_amd", unit_text=r"մլն հհ դրամ"),
    _t("4.5", "columns", "million_amd", unit_text=r"մլն հհ դրամ",
       levels=((r"^(ձեռնարկություններ|տնային տնտեսություններ|շահույթ չհետապնդող կազմակերպություններ|այլ ֆինանսական "
               r"կազմակերպություններ|հհ դրամով փոխառություններ|արտարժույթով փոխառություններ)$"),),
       leaf_pattern=r"^(հհ դրամով|արտարժույթով|ցպահանջ փոխառություններ|ժամկետային փոխառություններ)$"),
    _t("4.7", "columns", "million_amd", unit_text=r"մլն հհ դրամ", levels=(r"զուտ արտաքին ակտիվներ$",),
       leaf_pattern=r"^համախառն արտաքին"),
    _t("5.4", "rows", "million_amd", unit_text=r"մլն հհ դրամ"),
    # Weighted average interest rates of the loans that banks and credit organizations provided in the edition month,
    # by marz, currency and maturity (credit registry data); a dash is a cell without loans.
    _t("5.7", "cross_section", "percent", unit_text=r"տոկոսադրույք"),
    _t("5.15", "rows", None, units=((r"քանակ", "piece", None), (r"փոխարժեք", "amd_per_{cur}", None),
                                    (r"ծավալ", "thousand_{cur}", None))),
    _t("5.16", "rows", None, units=((r"ծավալ", "million_{cur}", None), (r"փոխարժեք", "amd_per_{cur}", None))),
    _t("5.17", "daily", "amd_per_usd", frequency="daily", label="ՀՀ դրամ / ԱՄՆ դոլար միջին փոխարժեք"),
    _t("5.18", "daily", "amd_per_eur", frequency="daily", label="ՀՀ դրամ / եվրո միջին փոխարժեք"),
    _t("5.19", "daily", "amd_per_rub", frequency="daily", label="ՀՀ դրամ / ՌԴ ռուբլի միջին փոխարժեք"),
    _t("6.2", "columns", "million_amd", units=((r"կշիռ", "percent", "share_of_total"),)),
    # Shares of non-performing assets by sector, in percent: the workbook title names the share, the PDF table
    # starts with "%". The September 2026 edition omits July and heads September "31.09.2026": a date heading gives
    # only its month, and July comes from the August edition. The PDF editions print no dates above the values.
    _t("6.5", "columns", "percent", measure="share_of_total", unit_text=r"տեսակարար կշիռ|^%"),
    _t("6.6", "rows", "million_amd", unit_text=r"մլն հհ դրամ"),
    _t("6.7", "columns", "million_amd", unit_text=r"մլն հհ դրամ",
       levels=((r"^(ռեզիդենտներին|ձեռնարկություններին|տնային տնտեսություններին|շահույթ չհետապնդող|այլ ֆինանսական|"
               r"ոչ ռեզիդենտներին)"), r"^(դրամով|արտարժույթով)$"), leaf_pattern=r"^(մասնավոր|պետական)$"),
    _t("6.8", "columns", "million_amd", units=((r"կշիռ", "percent", "share_of_total"),)),
    _t("8.1", "columns", "piece", units=((r"տոկոս", "percent", None),),
       levels=((r"^(բանկերի քանակը|վարկային կազմակերպությունների քանակը|ապահովագրական ընկերությունների քանակը|"
               r"ապահովագրական բրոքերներ|արժեթղթերի շուկայում|հաշվետու թողարկող|գրավատների քանակը|"
               r"փոխանակման կետերի քանակը|արժութային դիլերների|վճարահաշվարկային|ակտիվների կառավարիչներ|ֆոնդեր)"),),
       leaf_pattern=r"."),
    _t("8.2", "columns", "million_amd", unit_text=r"մլն հհ դրամ"),
    _t("8.3", "columns", "percent", unit_text=r"%"),
    # From January 2026 the income and expense rows are filled in thousand AMD although the unit row still reads
    # million AMD: interest income of 62.7 trillion AMD for nine months is impossible for credit organizations.
    _t("8.4", "columns", "million_amd", unit_text=r"մլն հհ դրամ",
       scale_rules=((r"^(տոկոսային|ոչ տոկոսային) (եկամուտներ|ծախսեր)$|^զուտ մասհանումներ$|^այլ ծախսեր$", "2026-01", 1e-3),)),
    _t("8.5", "columns", "percent"),
    _t("8.6", "columns", "million_amd", unit_text=r"մլն հհ դրամ",
       levels=(r"^ընդամենը (ակտիվներ|պարտավորություններ|սեփական կապիտալ)$",), leaf_pattern=r"^(դրամ|արտարժույթ)$"),
    _t("8.8", "columns", "million_amd", unit_text=r"մլն հհ դրամ"),
    _t("8.9", "columns", "million_amd", unit_text=r"մլն հհ դրամ",
       levels=(r"կողմից կնքված գործարքներ$", r"^(բաժնետոմսեր|կորպորատիվ պարտատոմսեր|պետական պարտատոմսեր|պկպ|պմպ|պեպ|ռեպո)"),
       leaf_pattern=r"^այդ թվում բորսայական$"),
    _t("8.10", "columns", "million_amd", unit_text=r"մլն հհ դրամ"),
    _t("8.11", "columns", None, units=((r"մլն հհ դրամ", "million_amd", None), (r"մլն հատ", "million_piece", None))),
    _t("8.12", "columns", "thousand_amd", unit_text=r"հազար հհ դրամ"),
    _t("8.13", "rows", "million_amd", unit_text=r"մլն հհ դրամ"),
    _t("8.14", "columns", None, units=((r"ծավալ", "thousand_{cur}", None), (r"փոխարժեք", "amd_per_{cur}", None))),
    _t("9.1", "columns", None, units=AMOUNT_COUNT),
    _t("9.2", "columns", None, units=AMOUNT_COUNT),
    _t("9.3", "columns", "piece"),
    _t("9.4", "columns", None, units=AMOUNT_COUNT),
    _t("9.5", "columns", None, units=AMOUNT_COUNT),
]


def parse_bulletins(connection, files: list[dict], parser) -> list[dict]:
    found = editions(connection, files)
    results = []
    for table in TABLES:
        record = parse_bulletin_table(connection, table, found, parser)
        if record["status"] != "ok":
            log.error("Bulletin table %s: %s", table.key, record["error"])
        else:
            log.info("Bulletin table %s: %d series, %d observations from %d editions%s", table.key, record["series"],
                     record["observations"], len(found), f" ({record['error']})" if record["error"] else "")
        results.append(record)
    return results
