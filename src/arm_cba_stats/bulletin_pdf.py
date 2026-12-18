"""Statistical overview editions published only as PDF (section 261).

CBA published the January-July 2025 editions of the Statistical overview only as PDF; every later edition also has a
workbook. A PDF table is a print of the same sheet, so it is read against the sheet of the nearest workbook edition
(the template): the template supplies the row labels, header rows and value columns, the PDF supplies the periods and
the values. Every value row of the template must match the next PDF line with values, whose label text must be part
of the template label and which must hold one number or dash per value column; otherwise the table of that edition is
not used. The rebuilt grid is read by the layout functions of bulletin.py like a workbook sheet.
"""

from __future__ import annotations

import calendar
import logging
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import date

from pypdf import PdfReader

from . import config
from .bulletin import DATE, has_numbers, month_of, month_periods, norm, retitled
from .workbook_series import Grid, load_grid, month_number

log = logging.getLogger(__name__)

VALUE = re.compile(r"^-?\d+(?:\.\d+)?$")
DASH = re.compile(r"^[-–—]$")
# An empty cell: a dash, or X where a value does not apply (the change of a flow summed since January).
EMPTY = re.compile(r"^(?:[-–—]|[XxХх])$")
MONTH_LETTER = re.compile(r"^([ԴՀՓՄԱՕOՍՆ])(\d{1,2})?$")
YEAR = re.compile(r"^(?:19|20)\d{2}$")
# Page numbers and running heads ("ՀՈՒԼԻՍ 2025 17") between the tables.
FOOTER = re.compile(r"^(?:\d{1,3}|[Ա-Ֆ]{3,} (?:19|20)\d{2}(?: \d{1,3})?|\d{1,3} [Ա-Ֆ]{3,} (?:19|20)\d{2})$")
FOOTNOTE_LINE = re.compile(r"^\d{1,2}\s+\D")
LOWERCASE = re.compile(r"[ա-ֆ]")
EXTRA_PAGES = 2  # a table may continue on the following pages
TEMPLATES = 6  # workbook editions tried as templates, nearest first


def nfkc(text: str | None) -> str:
    # NFKC also opens the Armenian ligatures of the PDF fonts ("ﬕավոր" -> "միավոր").
    return unicodedata.normalize("NFKC", text or "")


def key(text: str | None) -> str:
    """Letters only, lower case: labels are compared without spaces, punctuation and footnote marks."""
    return re.sub(r"[\W\d_]+", "", nfkc(text).casefold())


def compact(text: str | None) -> str:
    return re.sub(r"[–—−]", "-", re.sub(r"\s+", "", nfkc(text)))


def is_value(token: str) -> bool:
    return bool(VALUE.match(token) or EMPTY.match(token))


def trailing_values(tokens: list[str]) -> int:
    count = 0
    for token in reversed(tokens):
        if not is_value(token):
            break
        count += 1
    return count


def number_cell(row: int, col: int, token: str) -> tuple:
    # The printed text stays with the number: it tells how far the PDF rounds the value (see rounding).
    return (row, col, "n", token, float(token))


def printed(grid: Grid, ref: str) -> str | None:
    """The printed text of the value in a cell ("B7") of a rebuilt grid."""
    match = re.fullmatch(r"([A-Z]+)(\d+)", ref)
    if not match:
        return None
    col = sum((ord(char) - 64) * 26 ** power for power, char in enumerate(reversed(match.group(1))))
    return grid.raw(int(match.group(2)), col)[0]


def rounding(grid: Grid, ref: str) -> float:
    """Half a unit of the last printed digit of a PDF value: the PDF prints values rounded to the displayed decimals,
    so a workbook value within this distance is the same value."""
    text = printed(grid, ref)
    if text is None:
        return 0.0
    decimals = len(text.split(".")[1]) if "." in text else 0
    return 0.5 * 10 ** -decimals


@dataclass
class Line:
    page: int
    text: str

    @property
    def tokens(self) -> list[str]:
        return self.text.split()


def detached_signs(line: Line) -> bool:
    """Lone dashes after the label of a line that holds no numbers: minus signs printed a little above or below their
    numbers, which layout mode moves to the neighbouring line (the numbers then read as positive)."""
    tokens = line.tokens
    count = trailing_values(tokens)
    return count > 0 and all(DASH.match(token) for token in tokens[len(tokens) - count:])


# ------------------------------------------------------------------------------------------------ reading


_READERS: dict = {}
_LINES: dict = {}


def page_lines(path, page_number: int) -> list[Line]:
    """Text lines of a page in pypdf layout mode, which keeps every line of the printed table on one line."""
    cached = _LINES.get((str(path), page_number))
    if cached is None:
        cached = _LINES[(str(path), page_number)] = _page_lines(path, page_number)
    return cached


def _page_lines(path, page_number: int) -> list[Line]:
    reader = _READERS.get(str(path))
    if reader is None:
        reader = _READERS[str(path)] = PdfReader(str(path))
    if not 1 <= page_number <= len(reader.pages):
        return []
    pypdf_log = logging.getLogger("pypdf")
    level = pypdf_log.level
    pypdf_log.setLevel(logging.ERROR)  # rotated column headers are reported as a warning on many pages
    try:
        text = reader.pages[page_number - 1].extract_text(extraction_mode="layout",
                                                          layout_mode_space_vertically=False)
    finally:
        pypdf_log.setLevel(level)
    return [line for raw in text.splitlines() if (line := layout_line(page_number, raw))]


def layout_line(page_number: int, raw: str) -> Line | None:
    """One line of layout text. Columns are separated by several spaces; a minus sign printed one space before its
    number ("- 14982") belongs to the number, while a dash alone in its column marks an empty cell."""
    value = re.sub(r"(?<!\S)[-–] (?=\d)", "-", nfkc(raw))
    value = re.sub(r"\s+", " ", value).strip()
    value = " ".join(overprinted(token) for token in value.split(" "))
    return Line(page_number, value) if value and not FOOTER.match(value) else None


def overprinted(token: str) -> str:
    """A number printed several times over itself reads as its signs, then its digits repeated ("----1355713557" for
    -13557, the first value of table 4.5 in 2025); no number has two leading minus signs."""
    match = re.fullmatch(r"(-{2,})(\d+)", token)
    if match:
        digits = match.group(2)
        for size in range(1, len(digits) // 2 + 1):
            if len(digits) % size == 0 and digits[:size] * (len(digits) // size) == digits:
                return "-" + digits[:size]
    return token


def pdf_edition(connection, file_id: str) -> date | None:
    """Edition month from the running heads of the pages ("ՀՈՒԼԻՍ 2025")."""
    counts: Counter = Counter()
    for (text,) in connection.execute("SELECT raw_text FROM raw_pdf_page WHERE file_id = ?", [file_id]).fetchall():
        for word, year in re.findall(r"(?m)^\s*([Ա-Ֆ]{4,})\s+((?:19|20)\d{2})\b", text or ""):
            if month := month_number(word.casefold()):
                counts[(int(year), month)] += 1
    if not counts:
        return None
    (year, month), _ = counts.most_common(1)[0]
    return date(year, month, calendar.monthrange(year, month)[1])


def sheet_titles(connection, file_id: str) -> dict[str, str]:
    """Title (cell A3) of every sheet of a workbook edition: where the tables of the PDF begin."""
    rows = connection.execute(
        "SELECT s.sheet_name, c.value_text FROM meta_sheet s JOIN raw_xlsx_cell c "
        "ON c.file_id = s.file_id AND c.sheet_index = s.sheet_index AND c.row_num = 3 AND c.col_num = 1 "
        "WHERE s.file_id = ?", [file_id]).fetchall()
    return {name: text for name, text in rows if key(text)}


def title_start(line: Line, following: Line | None, title_key: str) -> bool:
    line_key = key(line.text)
    if len(line_key) < 10 or not title_key.startswith(line_key) or LOWERCASE.search(line.text):
        return False
    joined = line_key + (key(following.text) if following else "")
    return joined.startswith(title_key) or title_key.startswith(joined) or line_key == title_key


def regions(connection, file: dict, title: str, other_titles: list[str]) -> list[list[Line]]:
    """Candidate line ranges of a table: from its title to the title of another table (contents pages included)."""
    title_key = key(title)
    others = [key(text) for text in other_titles if key(text) and key(text) != title_key]
    path = config.ROOT / file["local_path"]
    pages = connection.execute("SELECT page_number, raw_text FROM raw_pdf_page WHERE file_id = ? ORDER BY 1",
                               [file["file_id"]]).fetchall()
    found = []
    for page_number, text in pages:
        if title_key[:40] not in key(text):
            continue
        lines = page_lines(path, page_number)
        for index, line in enumerate(lines):
            following = lines[index + 1] if index + 1 < len(lines) else None
            if not title_start(line, following, title_key):
                continue
            region, position, page, current = [], index + 1, page_number, lines
            while position < len(current) and key(current[position].text) and \
                    key(current[position].text) in title_key and not LOWERCASE.search(current[position].text):
                position += 1  # the rest of a title printed on two lines
            while True:
                if position >= len(current):
                    if page >= page_number + EXTRA_PAGES:
                        break
                    page += 1
                    current, position = page_lines(path, page), 0
                    if not current:
                        break
                    continue
                line = current[position]
                line_key = key(line.text)
                if len(line_key) >= 10 and not LOWERCASE.search(line.text) and any(
                        other.startswith(line_key) for other in others):
                    break
                region.append(line)
                position += 1
            found.append(region)
    return found


# ------------------------------------------------------------------------------------------------ values


def take_values(tokens: list[str], kinds: list) -> tuple[list[str], list] | None:
    """Match the last tokens of a line to the expected cells, last column first.

    A kind is "value" (a number, a dash or X), "empty" (no token) or ("text", text) for a fixed text such as the limit
    "2 – 10" of a ratio. Returns the remaining label tokens and the printed numbers (None for an empty cell), or None.
    """
    tokens = list(tokens)
    values: list = [None] * len(kinds)
    for index in range(len(kinds) - 1, -1, -1):
        kind = kinds[index]
        if kind == "empty":
            continue
        if kind == "value":
            if not tokens or not is_value(tokens[-1]):
                return None
            token = tokens.pop()
            values[index] = None if EMPTY.match(token) else token
            continue
        expected, consumed = compact(kind[1]), ""
        while tokens and len(consumed) < len(expected):
            consumed = compact(tokens.pop()) + consumed
        if consumed != expected:
            return None
    return tokens, values


def footnote_marks(text: str | None) -> str:
    """Footnote marks at the end of a label ("Այլ ծախսեր 3", "Շահույթ / վնաս2", "Միջբանկ. 1,2")."""
    match = re.search(r"(\d(?:\s*,\s*\d)*)\s*$", nfkc(text))
    return re.sub(r"\D", "", match.group(1)) if match else ""


def label_matches(template_label: str | None, fragment: str, previous: str | None) -> bool:
    """The label text of a PDF line is the template label or a part of it (a label printed on two lines).

    Numbers left between the label and the values may only be the footnote marks of the template label: anything
    else is a value that did not fit the columns (a minus sign printed apart from its number shifts the values).
    """
    target = key(template_label)
    if not target:
        return False
    tokens = fragment.split()
    marks = []
    while tokens and is_value(tokens[-1]):
        marks.insert(0, tokens.pop())
    if marks and "".join(marks) != footnote_marks(template_label):
        return False
    # The label of the line, alone or after the line before it (a label printed on two lines), must be the whole
    # template label or its beginning or end; a label merely contained in a longer text belongs to another row. An
    # edition may add a case ending of up to three letters ("ԿԲ-ի" for "ԿԲ").
    candidates = [key(fragment)]
    if previous:
        candidates.append(key(previous) + key(fragment))
    return any(candidate and (candidate == target or (len(candidate) >= 3 and (
        target.startswith(candidate) or target.endswith(candidate))) or (
        len(target) >= 10 and candidate.startswith(target) and len(candidate) - len(target) <= 3))
        for candidate in candidates)


def cell_kind(grid: Grid, row: int, col: int):
    text = grid.raw(row, col)[0]
    if grid.number(row, col) is not None or (text is not None and EMPTY.match(text.strip())):
        return "value"
    if text is not None and text.strip():
        return ("text", text)
    return "empty"


# ------------------------------------------------------------------------------------------------ columns


def letter_header(region: list[Line]) -> tuple[int, list[tuple[str, int | None]], int | None] | None:
    """Line index, month letters with their explicit years, and the first year of a header of month letters.

    A letter may carry a two-digit year, apart or attached ("Դ 24", "Դ24"); one digit is a footnote mark.
    """
    for index, line in enumerate(region):
        tokens = line.tokens
        position = next((i for i, token in enumerate(tokens) if MONTH_LETTER.match(token)), None)
        if position is None:
            continue
        letters = []
        while position < len(tokens) and (match := MONTH_LETTER.match(tokens[position])):
            letter, digits = match.group(1).replace("O", "Օ"), match.group(2)
            position += 1
            if digits is None and position < len(tokens) and re.fullmatch(r"\d{1,2}", tokens[position]):
                digits = tokens[position]
                position += 1
            letters.append((letter, 2000 + int(digits) if digits and len(digits) == 2 else None))
        if len(letters) < 2 or position != len(tokens):
            continue
        first_year = letters[0][1]
        if first_year is None:
            for above in reversed(region[:index]):
                years = [int(token) for token in above.tokens if YEAR.match(token)]
                if years:
                    first_year = years[0]
                    break
        return index, letters, first_year
    return None


def date_header(region: list[Line]) -> tuple[int, list[str]] | None:
    """Index of the last header line and the single dates of the header ("30.06.2025"), left to right.

    The column of changes names two dates, in parentheses or after a date with a dash ("30.09.2025-" over
    "31.08.2025", once with a wrong year); those are not period columns.
    """
    dates, last, changes = [], None, False
    for index, line in enumerate(region):
        if any(is_value(token) for token in line.tokens[-1:]) and not DATE.search(line.text):
            break
        for token in line.tokens:
            if re.fullmatch(r"\d{1,2}\.\d{1,2}\.\d{4}[-–]", token):
                changes = True
            elif DATE.fullmatch(token) and not changes:
                dates.append(token)
                last = index
            elif DATE.fullmatch(token):
                last = index
    return (last, dates) if last is not None and len(dates) >= 2 else None


def columns_grid(template: Grid, region: list[Line]) -> tuple[Grid, dict[int, int]]:
    """Rebuild a sheet with months or dates across from the template sheet and the PDF lines."""
    period_row, periods = month_periods(template)
    # Rows with numbers or dashes: a row of dashes only (no deals in the template edition) is printed in the PDF too.
    value_rows = [row for row in range(period_row + 1, template.max_row + 1) if template.text(row, 1) and any(
        cell_kind(template, row, col) == "value" for col in range(2, template.max_col + 1))]
    value_cols = sorted({col for row in value_rows for col in range(2, template.max_col + 1)
                         if cell_kind(template, row, col) != "empty"})
    period_cols = sorted(periods)
    header_cells = {}
    letters = letter_header(region)
    if letters is not None:
        header_index, found, first_year = letters
        if first_year is None:
            raise ValueError("no year for the first month column")
        if len(found) > len(period_cols) or set(value_cols) - set(period_cols):
            raise ValueError(f"{len(found)} month columns do not fit the template")
        slots = period_cols[:len(found)]
        for number, (col, (letter, year)) in enumerate(zip(slots, found, strict=True)):
            year = first_year if number == 0 else year
            header_cells[(period_row, col)] = f"{letter} {year % 100:02d}" if year else letter
        cleared = {(period_row, col) for col in period_cols} | {(period_row - 1, col) for col in value_cols}
    else:
        dated = date_header(region)
        if dated is None:
            raise ValueError("no header of months or dates")
        header_index, dates = dated
        singles = [col for col in range(2, template.max_col + 1)
                   if len(DATE.findall(template.text(period_row, col) or "")) == 1]
        pairs = [col for col in range(2, template.max_col + 1)
                 if len(DATE.findall(template.text(period_row, col) or "")) == 2]
        # Any further single date must repeat one of the period columns.
        if len(dates) < len(singles) or not set(dates[len(singles):]) <= set(dates[:len(singles)]):
            raise ValueError(f"{len(dates)} dates in the PDF header, {len(singles)} in the template")
        dates = dates[:len(singles)]
        for col, text in zip(singles, dates, strict=True):
            header_cells[(period_row, col)] = text
        for col in pairs:
            header_cells[(period_row, col)] = f"({dates[0]})-({dates[-1]})"
        slots = value_cols
        cleared = {(period_row, col) for col in singles + pairs}
    cells = [(row, col, kind, text, value) for (row, col), (text, value, kind) in template.cells.items()
             if (row, col) not in cleared and not (row in value_rows and col >= 2)]
    cells += [(row, col, "s", text, None) for (row, col), text in header_cells.items()]
    pages = fill_rows(template, region[header_index + 1:], value_rows, slots, cells)
    return Grid(cells), pages


def fill_rows(template: Grid, region: list[Line], value_rows: list[int], slots: list[int], cells: list) -> dict[int, int]:
    """Match the template rows with values to the next PDF lines with values, adding their numbers to the cells.

    Returns the PDF page of each matched row; a line that does not fit or a template row not found raises ValueError.
    """
    pages: dict[int, int] = {}
    previous = None
    # A template row without values in the columns of this edition (a later month only) is a label row here.
    pending = [row for row in value_rows if any(cell_kind(template, row, col) == "value" for col in slots)]
    for line in region:
        if not pending:
            break
        row = pending[0]
        # An empty template cell may hold a value in this edition: every value column needs a number or a dash.
        kinds = ["value" if kind == "empty" else kind for kind in (cell_kind(template, row, col) for col in slots)]
        taken = take_values(line.tokens, kinds)
        if taken is None:
            if trailing_values(line.tokens) >= sum(kind == "value" for kind in kinds):
                raise ValueError(f"page {line.page}: {line.text!r} does not fit row {row} ({template.text(row, 1)!r})")
            if detached_signs(line):
                raise ValueError(f"page {line.page}: minus signs printed apart from their numbers ({line.text!r})")
            previous = line.text  # a heading, the first part of a label or a label with a footnote mark
            continue
        label, values = taken
        if not label_matches(template.text(row, 1), " ".join(label), previous):
            raise ValueError(f"page {line.page}: {line.text!r} does not match row {row} ({template.text(row, 1)!r})")
        for col, kind, value in zip(slots, kinds, values, strict=True):
            if kind == "value" and value is not None:
                cells.append(number_cell(row, col, value))
            elif kind not in ("value", "empty"):
                cells.append((row, col, "s", kind[1], None))
        pages[row] = line.page
        pending.pop(0)
        previous = None
    if pending:
        raise ValueError(f"{len(pending)} template rows not found, first {template.text(pending[0], 1)!r}")
    return pages


def cross_section_grid(template: Grid, region: list[Line]) -> tuple[Grid, dict[int, int]]:
    """Rebuild a cross-section (5.7) from the template sheet and the PDF lines: the template supplies the header rows
    and the row labels, the PDF one value or dash per value column; the edition gives the period."""
    value_rows = [row for row in range(1, template.max_row + 1) if template.text(row, 1) and any(
        cell_kind(template, row, col) == "value" for col in range(2, template.max_col + 1))]
    value_cols = sorted({col for row in value_rows for col in range(2, template.max_col + 1)
                         if cell_kind(template, row, col) != "empty"})
    cells = [(row, col, kind, text, value) for (row, col), (text, value, kind) in template.cells.items()
             if not (row in value_rows and col >= 2)]
    pages = fill_rows(template, region, value_rows, value_cols, cells)
    return Grid(cells), pages


# --------------------------------------------------------------------------------------------------- rows


def template_parts(template: Grid) -> tuple[int, list[dict], dict[str, str]]:
    """First header row, the parts (header rows and value columns) and the group names of a sheet with months down."""
    parts, groups, first_header = [], {}, None
    in_header = False
    for row in range(1, template.max_row + 1):
        first = template.text(row, 1)
        numbers = has_numbers(template, row)
        year = bool(first and YEAR.match(first))
        month = month_of(first) if not year else None
        texts = any(template.text(row, col) and template.number(row, col) is None
                    and not EMPTY.match(template.text(row, col)) for col in range(2, template.max_col + 1))
        total = bool(first and key(first).startswith("ընդամենը"))
        if texts and not numbers and not year and month is None and not total:
            if not in_header:
                parts.append({"headers": [], "cols": set()})
                first_header = first_header or row
            parts[-1]["headers"].append(row)
            in_header = True
            continue
        in_header = False
        if not parts:
            continue
        if month is not None:
            parts[-1]["cols"] |= {col for col in range(2, template.max_col + 1)
                                  if cell_kind(template, row, col) == "value"}
        elif first and not numbers and not year and not total:
            groups[key(first)] = first
    if not parts or first_header is None:
        raise ValueError("no header rows in the template")
    for part in parts:
        part["cols"] = sorted(part["cols"])
    return first_header, parts, groups


def rows_grid(template: Grid, region: list[Line]) -> tuple[Grid, dict[int, int]]:
    """Rebuild a sheet with months down: template header rows, PDF year, group and month lines."""
    first_header, parts, groups = template_parts(template)
    blocks: list[list[tuple]] = [[]]
    started = False
    for line in region:
        tokens = line.tokens
        if len(tokens) == 1 and YEAR.match(tokens[0]):
            blocks[-1].append(("year", int(tokens[0]), line))
            started = True
            continue
        if tokens and month_of(tokens[0]) and len(tokens) > 1:
            blocks[-1].append(("month", tokens[0], line))  # its values are checked when the grid is built
            started = True
            continue
        if tokens and key(tokens[0]).startswith("ընդամենը") and all(is_value(token) for token in tokens[1:]):
            continue  # annual totals are not stored
        if key(line.text) in groups and not any(is_value(token) for token in tokens):
            blocks[-1].append(("group", groups[key(line.text)], line))
            continue
        if started and FOOTNOTE_LINE.match(line.text):
            break
        if detached_signs(line):
            raise ValueError(f"page {line.page}: minus signs printed apart from their numbers ({line.text!r})")
        if started:
            if len(blocks) == len(parts):
                break
            blocks.append([])
            started = False
    blocks = [block for block in blocks if any(kind == "month" for kind, _, _ in block)]
    if len(blocks) != len(parts):
        raise ValueError(f"{len(blocks)} parts with months in the PDF, {len(parts)} in the template")
    cells = [(row, col, kind, text, value) for (row, col), (text, value, kind) in template.cells.items()
             if row < first_header]
    pages: dict[int, int] = {}
    row = first_header
    for part, block in zip(parts, blocks, strict=True):
        for header in part["headers"]:
            cells += [(row, col, kind, text, value) for (r, col), (text, value, kind) in template.cells.items()
                      if r == header]
            row += 1
        for kind, content, line in block:
            if kind == "year":
                cells.append((row, 1, "n", None, float(content)))
            elif kind == "group":
                cells.append((row, 1, "s", content, None))
            else:
                values = line.tokens[1:]
                if len(values) != len(part["cols"]) or not all(is_value(token) for token in values):
                    raise ValueError(f"page {line.page}: {line.text!r} has {len(values)} values, "
                                     f"the template {len(part['cols'])}")
                cells.append((row, 1, "s", content, None))
                cells += [number_cell(row, col, token) for col, token in zip(part["cols"], values, strict=True)
                          if not EMPTY.match(token)]
            pages[row] = line.page
            row += 1
    return Grid(cells), pages


DAY = re.compile(r"^(?:[1-9]|[12]\d|3[01])$")


def daily_grid(template: Grid, region: list[Line]) -> tuple[Grid, dict[int, int]]:
    """Rebuild a sheet of daily values from the PDF: year line, month letters and one line per day.

    The PDF prints the table whole, so the template is not needed: every day line holds one rate or dash per month
    column, and the period end and average lines below the days are not stored. The years of the line above the
    letters must be the years that the counted months span.
    """
    del template
    years: list[int] | None = None
    letters: list[str] | None = None
    days: list[tuple[str, list[str], Line]] = []
    def after_label(tokens: list[str], pattern: re.Pattern) -> list[str]:
        """The tokens matching the pattern at the end of a line, after an optional label ("Ամսաթիվ 2024 2025")."""
        count = 0
        while count < len(tokens) and pattern.match(tokens[len(tokens) - 1 - count]):
            count += 1
        label = tokens[:len(tokens) - count]
        return tokens[len(tokens) - count:] if count and not any(char.isdigit() for token in label for char in token) \
            else []

    for line in region:
        tokens = line.tokens
        if letters is None and (stated := after_label(tokens, YEAR)):
            years = [int(token) for token in stated]
        elif years and letters is None and (stated := after_label(tokens, MONTH_LETTER)):
            letters = stated
        elif letters and tokens and DAY.match(tokens[0]):
            values = tokens[1:]
            if len(values) != len(letters) or not all(is_value(token) for token in values):
                raise ValueError(f"page {line.page}: {line.text!r} has {len(values)} values for {len(letters)} months")
            days.append((tokens[0], values, line))
        elif days:
            break
    if not years or not letters or not days:
        raise ValueError("no line of years, month letters or days")
    cells = [(1, 1, "s", "Ամսաթիվ", None), (1, 2, "n", None, float(years[0]))]
    cells += [(2, col, "s", letter, None) for col, letter in enumerate(letters, 2)]
    pages: dict[int, int] = {1: days[0][2].page, 2: days[0][2].page}
    for row, (day, values, line) in enumerate(days, 3):
        cells.append((row, 1, "n", None, float(day)))
        cells += [number_cell(row, col, token) for col, token in enumerate(values, 2) if not EMPTY.match(token)]
        pages[row] = line.page
    grid = Grid(cells)
    spanned = sorted({period.year for period, _ in month_periods(grid)[1].values()})
    if spanned != years:
        raise ValueError(f"the months span {spanned}, the year line reads {years}")
    return grid, pages


BUILDERS = {"columns": columns_grid, "rows": rows_grid, "daily": daily_grid, "cross_section": cross_section_grid}


def table_grid(connection, table, file: dict, edition: date, templates: list[tuple[date, dict]]):
    """Grid of a table in a PDF edition and the PDF page of each grid row, read against the nearest template.

    Raises ValueError, with the error of the nearest template, when no template fits.
    """
    if table.layout not in BUILDERS:
        raise ValueError(f"the {table.layout} layout is not read from PDF editions")
    errors = []
    for _, template_file in sorted(templates, key=lambda pair: abs((pair[0] - edition).days))[:TEMPLATES]:
        row = connection.execute("SELECT sheet_index FROM meta_sheet WHERE file_id = ? AND sheet_name = ?",
                                 [template_file["file_id"], table.sheet]).fetchone()
        if not row:
            continue
        template = load_grid(connection, template_file["file_id"], row[0])
        titles = sheet_titles(connection, template_file["file_id"])
        title = titles.get(table.sheet)
        if not title:
            continue
        if table.layout == "cross_section":
            try:
                title = retitled(title, edition.month)  # the title names the month: the PDF must name its own
            except ValueError as error:
                errors.append(str(error))
                continue
        candidates = regions(connection, file, title, [text for name, text in titles.items() if name != table.sheet])
        if not candidates:
            errors.append("title not found")
            continue
        for region in candidates:
            try:
                if table.unit_text:
                    # The title of a cross-section, found in the PDF, states its unit; the region starts below it.
                    heading = " ".join([title] * (table.layout == "cross_section") + [line.text for line in region[:8]])
                    if not re.search(table.unit_text, norm(heading)):
                        raise ValueError(f"unit text {table.unit_text!r} not found")
                return BUILDERS[table.layout](template, region)
            except ValueError as error:
                errors.append(str(error))
    raise ValueError(errors[0] if errors else "no workbook edition to read the PDF against")


def page_of(ref: str, pages: dict[int, int]) -> int | None:
    match = re.fullmatch(r"[A-Z]+(\d+)", ref)
    return pages.get(int(match.group(1))) if match else None
