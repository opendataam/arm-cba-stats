"""Workbook rules added for investment companies, pension funds and money transfers (42, 72, 73, 75, 213, 253, 303)."""

from datetime import date

import duckdb
import pytest

from arm_cba_stats.workbook_series import (
    Grid,
    Layout,
    PeriodParser,
    Series,
    Table,
    armenian_history,
    cell_period,
    column_paths,
    row_labels,
    rows_sheets,
    rows_table,
    snapshot_table,
    title,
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


def grid_of(rows: list[list]) -> Grid:
    return Grid(cells_of(rows))


def table(**kwargs) -> Table:
    defaults = {"key": "test", "section": 1, "en_file": "en.xlsx", "hy_file": "hy.xlsx", "sheet": 1,
                "layout": "rows", "frequency": "monthly", "measure": "value", "unit": "piece",
                "en": Layout(first=1), "hy": Layout(first=1)}
    return Table(**{**defaults, **kwargs})


def values(item) -> dict:
    return {period: value for period, (value, _, _) in item.values.items()}


def test_year_slash_month_and_month_slash_year_are_monthly_periods():
    assert PeriodParser("monthly")("2009/1", None) == date(2009, 1, 31)
    assert PeriodParser("monthly")("2010/12", None) == date(2010, 12, 31)
    assert PeriodParser("monthly")("10/2026", None) == date(2026, 10, 31)
    assert PeriodParser("annual")("2009/1", None) is None


def test_a_text_date_with_an_impossible_month_is_read_month_first():
    # Excel leaves "6/31/2026" (31 June) as text among the month-end dates of the pension workbook.
    assert PeriodParser("monthly")("6/31/2026", None) == date(2026, 6, 30)
    assert PeriodParser("monthly")("11/31/2025", None) == date(2025, 11, 30)
    assert PeriodParser("monthly")("31.10.2026", None) == date(2026, 10, 31)
    assert PeriodParser("monthly")("31.13.2026", None) is None


STACKED = [
    ["Date", "Assets", "Repo 1"],
    [2007, 10, "X"],
    [2008, 11, "X"],
    ["2009/1", 12, 3],
    ["2009/2", 13, 4],
]


def test_an_annual_table_stacked_over_a_monthly_one_stops_at_its_last_row():
    annual, _ = rows_table(grid_of(STACKED), Layout(first=2, last=3, header_rows=(1,)),
                           table(frequency="annual", strip_footnotes=True), True)
    assert [item.label for item in annual] == ["Assets"]
    assert values(annual[0]) == {date(2007, 12, 31): 10, date(2008, 12, 31): 11}


def test_a_year_above_a_monthly_table_does_not_fail_the_first_row_check():
    monthly, unparsed = rows_table(grid_of(STACKED), Layout(first=4, header_rows=(1,)),
                                   table(strip_footnotes=True), True)
    assert unparsed == 0
    assert {item.label: values(item) for item in monthly} == {
        "Assets": {date(2009, 1, 31): 12, date(2009, 2, 28): 13},
        "Repo": {date(2009, 1, 31): 3, date(2009, 2, 28): 4}}
    # A month above a monthly table is still a shifted layout.
    with pytest.raises(ValueError, match="above the declared first data row"):
        rows_table(grid_of(STACKED), Layout(first=5, header_rows=(1,)), table(), True)


def test_two_rows_with_the_same_period_fail_the_table():
    grid = grid_of([["Date", "NAV"], ["2009/1", 1], ["2009/01", 2]])
    with pytest.raises(ValueError, match="same period"):
        rows_table(grid, Layout(first=2, header_rows=(1,)), table(), True)


ISSUANCE = [
    ["Table 4. Monthly change of the number of shares (10/2026)", None],
    [None, "Issued"],
    ["November", 1],
    ["December", 2],
    ["January 2026", 3],
    ["February", 4],
    ["March", 5],
    ["April", 6],
    ["May", 7],
    ["June", 8],
    ["July", 9],
    ["August", 10],
    ["September", 11],
    ["October", 12],
]


def test_months_without_years_are_counted_back_from_the_date_of_the_last_row():
    layout = Layout(first=3, header_rows=(2,), last_period_cell=(1, 1))
    series, unparsed = rows_table(grid_of(ISSUANCE), layout, table(), True)
    assert unparsed == 0
    dated = values(series[0])
    assert min(dated) == date(2025, 11, 30) and dated[date(2026, 1, 31)] == 3 and dated[date(2026, 10, 31)] == 12


def test_a_missing_month_or_a_wrong_written_year_fails_the_count():
    layout = Layout(first=3, header_rows=(2,), last_period_cell=(1, 1))
    missing = [row for row in ISSUANCE if row[0] != "June"]
    with pytest.raises(ValueError, match="counting back"):
        rows_table(grid_of(missing), layout, table(), True)
    wrong_year = [["January 2025", 3] if row[0] == "January 2026" else row for row in ISSUANCE]
    with pytest.raises(ValueError, match="counting back"):
        rows_table(grid_of(wrong_year), layout, table(), True)


def test_two_digit_years_next_to_a_month_are_checked_too():
    # The Armenian Table 5 writes "Դեկտեմբեր 18" and "Հունվար24 թ․" next to some months.
    layout = Layout(first=3, header_rows=(2,), last_period_cell=(1, 1))
    marked = [["December 25", 2] if row[0] == "December" else ["January26 thr.", 3] if row[0] == "January 2026"
              else row for row in ISSUANCE]
    series, _ = rows_table(grid_of(marked), layout, table(), True)
    assert values(series[0])[date(2025, 12, 31)] == 2 and values(series[0])[date(2026, 1, 31)] == 3
    wrong_year = [["December 24", 2] if row[0] == "December" else row for row in ISSUANCE]
    with pytest.raises(ValueError, match="counting back"):
        rows_table(grid_of(wrong_year), layout, table(), True)


def test_armenian_periods_before_the_english_table_move_into_the_english_series():
    hy_file = {"file_id": "hy", "lang": "hy"}

    def series(position, label, dated):
        item = Series(position=position, path=[label])
        item.values = {period: (value, period.strftime("%B"), f"B{row}") for row, (period, value) in enumerate(dated, 3)}
        return item

    early, late = date(2018, 12, 31), date(2019, 1, 31)
    english = [series(2, "Issued", [(late, 5.0)]), series(3, "Redeemed", [(late, 1.0)])]
    armenian = [series(2, "Թողարկված", [(early, 4.0), (late, 5.0)]), series(3, "Մարված", [(early, 0.0), (late, 1.0)])]
    with pytest.raises(ValueError, match="no Armenian pair"):
        armenian_history(english, {0: armenian[0]}, hy_file, "flow")
    assert early not in english[0].values  # nothing moves while a series is unpaired
    assert armenian_history(english, {0: armenian[0], 1: armenian[1]}, hy_file, "flow") == 2
    assert values(english[0]) == {early: 4.0, late: 5.0} and values(english[1]) == {early: 0.0, late: 1.0}
    assert english[0].values[early][2] == "flow!B3" and english[0].files == {early: hy_file}
    # The moved values are no longer Armenian copies of themselves; the common period still is.
    assert list(armenian[0].values) == [late]


def test_label_units_set_unit_and_scale_by_top_level_label_and_must_cover_english_labels():
    grid = grid_of([["Date", "Number of shares", None, "Number of members", "Yield %"],
                    [None, "Total", "men", "Total", None],
                    ["2015/6", 100, 50, 10, 0.08]])
    units = ((r"^number of shares$", "piece"), (r"^number of members$", "person"), (r"yield", "percent", 100.0))
    series, _ = rows_table(grid, Layout(first=3, header_rows=(1, 2)), table(unit=None, label_units=units), True)
    assert {item.label: (item.unit, item.scale) for item in series} == {
        "Number of shares / Total": ("piece", 1.0), "Number of shares / men": ("piece", 1.0),
        "Number of members / Total": ("person", 1.0), "Yield %": ("percent", 100.0)}
    with pytest.raises(ValueError, match="matches no declared unit"):
        rows_table(grid, Layout(first=3, header_rows=(1, 2)), table(unit=None, label_units=units[:2]), True)


def test_child_rows_take_the_label_of_the_nearest_other_row_above():
    grid = grid_of([["Born before 1951, of which", 3], ["male", 1], ["female", 2],
                    ["Total, of which", 9], ["male", 4], ["female", 5]])
    labels = row_labels(grid, Layout(first=1, first_col=2), table(child_rows=r"^(male|female)$"))
    assert labels[2] == "Born before 1951, of which / male"
    assert labels[6] == "Total, of which / female"


def test_cell_period_reads_a_date_in_a_title_or_a_cell():
    grid = grid_of([["Table 2. Number of shares by age and gender (10/2026)"], ["31.10.2026"], [46326]])
    assert cell_period(grid, (1, 1), "monthly") == (date(2026, 10, 31), "10/2026")
    assert cell_period(grid, (2, 1), "monthly")[0] == date(2026, 10, 31)
    assert cell_period(grid, (3, 1), "monthly")[0] == date(2026, 10, 31)


SNAPSHOT = [
    ["Main indicators of pension funds", None, None, None, None],
    [None, None, "31.10.2026", None, None],
    [None, "Balanced funds", None, "Total", None],
    [None, "Total", "of which currency", "Total", "of which currency"],
    ["Net asset value", 20, "X", 30, "X"],
    ["Cash and deposits", 5, 1, 9, 2],
]


def test_a_snapshot_table_dates_every_cell_by_its_period_cell():
    layout = Layout(first=5, header_rows=(3, 4), period_cell=(2, 3))
    series, period_date = snapshot_table(grid_of(SNAPSHOT), layout, table(layout="snapshot"), True)
    assert period_date == date(2026, 10, 31)
    assert {item.label: values(item)[period_date] for item in series} == {
        "Net asset value / Balanced funds / Total": 20, "Net asset value / Total": 30,
        "Cash and deposits / Balanced funds / Total": 5, "Cash and deposits / Balanced funds / of which currency": 1,
        "Cash and deposits / Total": 9, "Cash and deposits / Total / of which currency": 2}


def test_titles_of_dated_tables_drop_the_date_so_their_translation_lasts():
    grid = grid_of([["Table 2. Number of shares by age and gender (10/2026)"], ["Table 5. Issuance (2025/2026)"],
                    ["GDP (2008)"]])
    assert title(grid, Layout(first=3, period_cell=(1, 1), title_rows=(), title_cell=(1, 1))) == (
        "Table 2. Number of shares by age and gender")
    assert title(grid, Layout(first=3, last_period_cell=(1, 1), title_rows=(), title_cell=(2, 1))) == (
        "Table 5. Issuance")
    assert title(grid, Layout(first=4, title_rows=(3,))) == "GDP (2008)"


def test_declared_header_cells_fill_a_group_label_the_sheet_leaves_empty():
    armenian = [row[:] for row in SNAPSHOT]
    armenian[2][3] = None  # the Armenian sheet has no "Total" over the last two columns
    grid = grid_of(armenian)
    paths = column_paths(grid, Layout(first=5, header_rows=(3, 4)), table(), [2, 3, 4, 5])
    assert paths[4] == ["Balanced funds", "Total"]  # without the declaration it continues the group on its left
    layout = Layout(first=5, header_rows=(3, 4), header_cells=((3, 4, "Total"),))
    assert column_paths(grid, layout, table(), [2, 3, 4, 5])[5] == ["Total", "of which currency"]


def connection_with(sheets: dict) -> duckdb.DuckDBPyConnection:
    connection = duckdb.connect()
    connection.execute("CREATE TABLE meta_sheet (file_id VARCHAR, sheet_index INTEGER, sheet_name VARCHAR)")
    connection.execute("CREATE TABLE raw_xlsx_cell (file_id VARCHAR, sheet_index INTEGER, row_num INTEGER, "
                       "col_num INTEGER, cell_type VARCHAR, value_text VARCHAR, value_number DOUBLE)")
    for index, (name, rows) in sheets.items():
        connection.execute("INSERT INTO meta_sheet VALUES ('f', ?, ?)", [index, name])
        for row, col, kind, text, value in cells_of(rows):
            connection.execute("INSERT INTO raw_xlsx_cell VALUES ('f', ?, ?, ?, ?, ?, ?)",
                               [index, row, col, kind, text, value])
    return connection


def test_more_sheets_continue_the_series_of_the_first_sheet_by_label():
    connection = connection_with({
        1: ("from 31.07.24", [["Date", "NAV", "Shares"], ["2024/7", 10, 1], ["2024/8", 11, 2]]),
        2: ("30.06.15-30.06.24", [["Date", "NAV"], ["2024/6", 9], ["2024/7", 10]]),
    })
    file = {"file_id": "f", "lang": "en", "original_filename": "pf.xlsx"}
    pension = table(more_sheets=(2,))
    series, unparsed = rows_sheets(connection, file, pension, Layout(first=2, header_rows=(1,)), True)
    nav = next(item for item in series if item.label == "NAV")
    assert values(nav) == {date(2024, 6, 30): 9, date(2024, 7, 31): 10, date(2024, 8, 31): 11}
    assert nav.values[date(2024, 6, 30)][2] == "30.06.15-30.06.24!B2"
    assert unparsed == 0
    conflict = connection_with({
        1: ("new", [["Date", "NAV"], ["2024/7", 10]]),
        2: ("old", [["Date", "NAV"], ["2024/7", 12]]),
    })
    with pytest.raises(ValueError, match="differs"):
        rows_sheets(conflict, file, pension, Layout(first=2, header_rows=(1,)), True)
