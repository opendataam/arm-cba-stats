"""Workbook rules added for SME loans, borrowers, factoring, leasing and the bank lending survey (105-296)."""

from datetime import date

import duckdb

from arm_cba_stats.parser import SourceParser
from arm_cba_stats.workbook_series import (
    Grid,
    Layout,
    PeriodParser,
    Table,
    grouped_table,
    parse_table,
    row_labels,
    sheets_table,
)


def cells_of(rows: list[list]) -> list[tuple]:
    """(row, col, kind, text, number) of rows of cells (row 1 first): str is text, a number a number, None empty."""
    cells = []
    for row_number, row in enumerate(rows, 1):
        for col_number, value in enumerate(row, 1):
            if isinstance(value, str):
                cells.append((row_number, col_number, "s", value, None))
            elif value is not None:
                cells.append((row_number, col_number, "n", None, float(value)))
    return cells


def table(**kwargs) -> Table:
    defaults = {"key": "test", "section": 1, "en_file": "en.xlsx", "hy_file": "hy.xlsx", "sheet": 1,
                "layout": "columns", "frequency": "monthly", "measure": "value", "unit": "piece",
                "en": Layout(first=1), "hy": Layout(first=1)}
    return Table(**{**defaults, **kwargs})


def connection_with(file_id: str, sheets: list) -> duckdb.DuckDBPyConnection:
    connection = duckdb.connect()
    connection.execute("CREATE TABLE meta_sheet (file_id VARCHAR, sheet_index INTEGER, sheet_name VARCHAR)")
    connection.execute("CREATE TABLE raw_xlsx_cell (file_id VARCHAR, sheet_index INTEGER, row_num INTEGER, "
                       "col_num INTEGER, cell_type VARCHAR, value_text VARCHAR, value_number DOUBLE)")
    for index, (name, rows) in enumerate(sheets, 1):
        connection.execute("INSERT INTO meta_sheet VALUES (?, ?, ?)", [file_id, index, name])
        for row, col, kind, text, value in cells_of(rows):
            connection.execute("INSERT INTO raw_xlsx_cell VALUES (?, ?, ?, ?, ?, ?, ?)",
                               [file_id, index, row, col, kind, text, value])
    return connection


def test_armenian_year_marks_and_ordinal_quarters_are_periods():
    assert PeriodParser("quarterly")("31.03.2024թ․ ", None) == date(2024, 3, 31)
    assert PeriodParser("quarterly")("2025թ  առաջին եռամսյակ", None) == date(2025, 3, 31)
    assert PeriodParser("quarterly")("2025թ  երրորդ եռամսյակ", None) == date(2025, 9, 30)
    assert PeriodParser("monthly")("2025թ  երրորդ եռամսյակ", None) is None


def test_group_width_reads_the_period_of_the_first_column_only():
    # The factoring workbook writes a wrong date (45138) above the second column of later groups.
    grid = Grid(cells_of([
        [None, None, 44592, None, 44620, 45138],
        [None, None, "Corporations", "Households", "Corporations", "Households"],
        ["Short-term", "AMD", 1, 2, 3, 4],
    ]))
    layout = Layout(first=3, period_row=1, header_rows=(2,), label_cols=(1, 2), first_col=3)
    series = grouped_table(grid, layout, table(layout="grouped", group_width=2), True)
    assert {item.label: sorted(item.values) for item in series} == {
        "Short-term / AMD / Corporations": [date(2022, 1, 31), date(2022, 2, 28)],
        "Short-term / AMD / Households": [date(2022, 1, 31), date(2022, 2, 28)]}


def test_parent_rows_prefix_the_rows_below_them():
    grid = Grid(cells_of([["1. Change in credit standards", None], ["Total", 1], ["SMEs", 2],
                          ["2. Credit terms", None], ["Collateral", 3]]))
    labels = row_labels(grid, Layout(first=1, first_col=2), table(parent_rows=r"^\d+\.\s"))
    assert labels[2] == "1. Change in credit standards / Total"
    assert labels[5] == "2. Credit terms / Collateral"


def test_item_codes_with_armenian_dots_find_their_parents():
    grid = Grid(cells_of([["1․5", "Contracts by maturity", None], ["1.5.1", "up to 1 year", 4]]))
    labels = row_labels(grid, Layout(first=1, label_col=2, code_col=1, first_col=3), table(code_parents=True))
    assert labels[2] == "Contracts by maturity / up to 1 year"


SURVEY = [
    [None, "2025թ  առաջին եռամսյակ"],
    ["Բիզնես վարկավորում", "Խստացում", "Զուտ", "Զուտ փոփ․Ե/Ե"],
    ["1. Վարկավորման չափանիշների փոփոխություն", None, None, None],
    ["Ընդամենը", 0, 40, 8.75],
]


def test_survey_sheets_are_selected_by_name_dated_by_their_title_and_given_units_by_column():
    second = [row[:] for row in SURVEY]
    second[0][1] = "2025թ  երկրորդ եռամսյակ"
    connection = connection_with("f", [("Բիզնես_1", SURVEY), ("Հիպոտեկային_1", SURVEY), ("Բիզնես_2", second),
                                       ("Sheet1", [])])
    survey = table(layout="sheets", frequency="quarterly", unit=None, sheet_names=r"^Բիզնես",
                   parent_rows=r"^\d+\.\s", header_units=((r"զուտ փոփ", "percentage_point"), (r".", "percent")))
    layout = Layout(first=3, header_rows=(2,), label_col=1, first_col=2, period_cell=(1, 2))
    series = {item.label: item for item in sheets_table(connection, {"file_id": "f", "lang": "en",
                                                                      "original_filename": "bls.xlsx"},
                                                         survey, layout)}
    net = series["1. Վարկավորման չափանիշների փոփոխություն / Ընդամենը / Զուտ"]
    assert sorted(net.values) == [date(2025, 3, 31), date(2025, 6, 30)]
    assert net.unit == "percent"
    assert series["1. Վարկավորման չափանիշների փոփոխություն / Ընդամենը / Զուտ փոփ․Ե/Ե"].unit == "percentage_point"


def test_an_armenian_only_workbook_is_canonical_with_translated_labels():
    connection = connection_with("hy1", [("Ֆակտորինգ", [
        ["Ֆակտորինգ, ժամանակաշրջանի վերջ"],
        ["հազ․ ՀՀ դրամ"],
        [None, 44592, 44620],
        ["Ընդամենը", 10, 11],
    ])])
    file = {"file_id": "hy1", "lang": "hy", "format": "xlsx", "original_filename": "Factoring_arm.xlsx"}
    parser = SourceParser([], [], {"Ընդամենը": {"en": "Total", "ru": "Всего"}})
    factoring = table(key="factoring", en_file="Factoring_arm.xlsx", hy_file=None, source_lang="hy",
                      unit="thousand_amd", unit_cell=(2, 1), unit_text=r"^հազ[.․]? հհ դրամ$",
                      en=Layout(first=4, period_row=3, label_col=1, first_col=2))
    result = parse_table(connection, factoring, file, None, parser)
    assert result["series"] == 1 and result["hy_matched"] == 1
    record = parser.series[-1]
    assert (record["label_hy"], record["label_en"], record["label_ru"]) == ("Ընդամենը", "Total", "Всего")
    assert {source["lang"] for source in parser.sources} == {"hy"}
    assert len(parser.sources) == len(parser.observations) == 2  # one source per value, no Armenian copy
