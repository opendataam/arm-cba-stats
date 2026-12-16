"""Workbook layouts added for loans by region, rates and volumes, and payment cards (sections 114-117, 235, 237)."""

from datetime import date

import duckdb
import pytest

from arm_cba_stats.workbook_series import (
    Component,
    Grid,
    Layout,
    PeriodParser,
    Series,
    Table,
    clean_label,
    grouped_table,
    match_armenian,
    row_labels,
    sheets_table,
    structural_rows,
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
                "layout": "columns", "frequency": "monthly", "measure": "value", "unit": "piece",
                "en": Layout(first=1), "hy": Layout(first=1)}
    return Table(**{**defaults, **kwargs})


def test_roman_quarters_are_quarterly_periods_only():
    assert PeriodParser("quarterly")("III - 2026", None) == date(2026, 9, 30)
    assert PeriodParser("quarterly")("I - 2020", None) == date(2020, 3, 31)
    assert PeriodParser("monthly")("III - 2026", None) is None


def test_label_columns_join_outer_and_inner_labels_and_fill_merged_cells():
    grid = grid_of([
        ["Yerevan", "Up to 5 years", 1],
        [None, "More than 5 years", 2],
        ["Lori", "Up to 5 years", 3],
    ])
    layout = Layout(first=1, label_cols=(1, 2), first_col=3)
    assert row_labels(grid, layout, table()) == {
        1: "Yerevan / Up to 5 years", 2: "Yerevan / More than 5 years", 3: "Lori / Up to 5 years"}


def test_group_rows_name_groups_by_code_order_not_by_position():
    # The English loans-by-region sheet writes one region name per row; codes and their order are reliable.
    grid = grid_of([
        ["01. Yerevan", "Up to 5 years", 1],
        [None, "More than 5 years", 2],
        ["02. Aragatsotn", "Up to 5 years", 3],
        ["03. Ararat", "More than 5 years", 4],
        ["02. Aragatsotn", "Up to 5 years", 5],
        ["03. Ararat", "More than 5 years", 6],
    ])
    layout = Layout(first=1, last=6, label_cols=(1, 2), first_col=3)
    labels = row_labels(grid, layout, table(group_rows=2))
    assert labels[3] == "Aragatsotn / Up to 5 years"
    assert labels[4] == "Aragatsotn / More than 5 years"
    assert labels[6] == "Ararat / More than 5 years"


def test_group_rows_fail_when_rows_do_not_form_whole_groups():
    grid = grid_of([["01. A", "x", 1], ["02. B", "y", 2], [None, "z", 3]])
    with pytest.raises(ValueError, match="do not form"):
        row_labels(grid, Layout(first=1, label_cols=(1, 2), first_col=3), table(group_rows=2))


def test_last_row_stops_a_stacked_table():
    grid = grid_of([["a", 1], ["b", 2], ["Region", 43830], ["c", 3]])
    rows = structural_rows(grid, Layout(first=1, last=2, label_col=1, first_col=2), table())
    assert [label for _, label, _ in rows] == ["a", "b"]


def test_code_parents_prefix_labels_and_keep_the_first_of_a_repeated_code():
    grid = grid_of([
        ["1", "ARCA", 10],
        ["1.1", "of which ARCA-MIR", 1],
        ["1.1", "Magnetic stripe cards", 9],
        ["2", "VISA", 20],
        ["2.1", "Magnetic stripe cards", 20],
    ])
    labels = row_labels(grid, Layout(first=1, label_col=2, code_col=1, first_col=3), table(code_parents=True))
    assert labels == {1: "ARCA", 2: "ARCA / of which ARCA-MIR", 3: "ARCA / Magnetic stripe cards", 4: "VISA",
                      5: "VISA / Magnetic stripe cards"}


def test_strip_footnotes_also_removes_trailing_asterisks():
    assert clean_label("Volume*", table(strip_footnotes=True)) == "Volume"
    assert clean_label("Volume*", table()) == "Volume*"


def rate_volume_grid(header: str = "AMD thousand") -> Grid:
    return grid_of([
        [None, None, 44592, None, 44620, None],
        [None, None, "%", header, "%", header],
        ["Short-term", "Legal entities", 0.0955, 61196.6, 0.0955, 60746.5],
    ])


COMPONENTS = (Component(r"^%$", "Interest rate", "Տոկոսադրույք", "value", "percent", 100.0),
              Component(r"^amd thousand$", "Volume", "Ծավալ", "value", "thousand_amd"))
RATE_LAYOUT = Layout(first=3, period_row=1, header_rows=(2,), label_cols=(1, 2), first_col=3)


def test_declared_components_set_label_unit_and_scale():
    series = grouped_table(rate_volume_grid(), RATE_LAYOUT, table(layout="grouped", components=COMPONENTS), True)
    rate, volume = series
    assert rate.label == "Short-term / Legal entities / Interest rate"
    assert (rate.unit, rate.scale) == ("percent", 100.0)
    assert (volume.unit, volume.scale) == ("thousand_amd", 1.0)
    assert sorted(rate.values) == [date(2022, 1, 31), date(2022, 2, 28)]


def test_declared_components_are_guarded_by_the_english_headers():
    with pytest.raises(ValueError, match="does not match component"):
        grouped_table(rate_volume_grid("AMD million"), RATE_LAYOUT, table(layout="grouped", components=COMPONENTS),
                      True)


def series_of(values: dict) -> Series:
    return Series(position=1, path=["x"], values={key: (value, "", "") for key, value in values.items()})


def test_a_long_series_at_the_same_position_matches_despite_a_few_revisions():
    periods = [date(2020 + index // 12, index % 12 + 1, 1) for index in range(20)]
    english = series_of({period: float(index) for index, period in enumerate(periods)})
    revised = series_of({period: float(index) + (0.5 if index < 2 else 0) for index, period in enumerate(periods)})
    assert match_armenian([english], [revised]) == {0: revised}
    # Elsewhere than at the same position 90% equal values are not enough.
    other = series_of({period: -1.0 for period in periods})
    assert match_armenian([english], [other, revised]) == {}


def test_sheets_layout_reads_one_period_per_sheet_and_keys_series_by_labels():
    connection = duckdb.connect()
    connection.execute("CREATE TABLE meta_sheet (file_id VARCHAR, sheet_index INTEGER, sheet_name VARCHAR)")
    connection.execute("CREATE TABLE raw_xlsx_cell (file_id VARCHAR, sheet_index INTEGER, row_num INTEGER, "
                       "col_num INTEGER, cell_type VARCHAR, value_text VARCHAR, value_number DOUBLE)")
    sheets = {1: ("II - 2026", [[None, None, "Cash Out", None], [None, None, "ATM", "POS"],
                                ["1", "Volume*", 10, 1], ["1.1", "VISA", 6, 1], ["2", "Number", 100, 7]]),
              2: ("I - 2026", [[None, None, "Cash Out", None], [None, None, "ATM", "POS"],
                               ["1", "Volume*", 8, 2], ["1.1", "VISA", 5, None], ["2", "Number", 90, 9]])}
    for index, (name, rows) in sheets.items():
        connection.execute("INSERT INTO meta_sheet VALUES ('f', ?, ?)", [index, name])
        for row, col, kind, text, value in cells_of(rows):
            connection.execute("INSERT INTO raw_xlsx_cell VALUES ('f', ?, ?, ?, ?, ?, ?)",
                               [index, row, col, kind, text, value])
    file = {"file_id": "f", "lang": "en", "original_filename": "cards.xls"}
    layout = Layout(first=3, last=5, header_rows=(1, 2), label_col=2, code_col=1, first_col=3)
    card_table = table(layout="sheets", frequency="quarterly", unit=None, strip_footnotes=True, code_parents=True,
                       label_units=((r"^volume$", "million_amd"), (r"^number$", "piece")))
    series = {item.label: item for item in sheets_table(connection, file, card_table, layout)}
    visa = series["Volume / VISA / Cash Out / ATM"]
    assert visa.unit == "million_amd"
    assert {period: value for period, (value, _, _) in visa.values.items()} == {
        date(2026, 6, 30): 6.0, date(2026, 3, 31): 5.0}
    assert visa.values[date(2026, 6, 30)][2] == "II - 2026!C4"
    assert series["Number / Cash Out / POS"].unit == "piece"
    assert list(series["Volume / VISA / Cash Out / POS"].values) == [date(2026, 6, 30)]
