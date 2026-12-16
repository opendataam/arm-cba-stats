"""Workbook rules added for the financial system survey, bank ratios, payment infrastructure and insurance claims."""

from datetime import date

from arm_cba_stats.workbook_series import (
    Component,
    Grid,
    Layout,
    PeriodParser,
    Series,
    Table,
    grouped_table,
    long_pairs,
    long_table,
    position_labels,
    rows_table,
)


def grid_of(rows: list[list]) -> Grid:
    cells = []
    for row_number, row in enumerate(rows, 1):
        for col_number, value in enumerate(row, 1):
            if isinstance(value, str):
                cells.append((row_number, col_number, "s", value, None))
            elif value is not None:
                cells.append((row_number, col_number, "n", None, float(value)))
    return Grid(cells)


def table(**kwargs) -> Table:
    defaults = {"key": "test", "section": 1, "en_file": "en.xlsx", "hy_file": "hy.xlsx", "sheet": 1,
                "layout": "rows", "frequency": "monthly", "measure": "value", "unit": "piece",
                "en": Layout(first=1), "hy": Layout(first=1)}
    return Table(**{**defaults, **kwargs})


STATISTICS = (Component(r"^mean", "Mean", "Միջին", "mean", None),
              Component(r"^standard deviation", "Standard deviation", "Ստանդարտ շեղում", "standard_deviation", None))
SURVEY = table(layout="long", frequency="quarterly", unit=None, components=STATISTICS,
               label_units=((r"exchange rate|փոխարժեք", "amd_per_usd"), (r"%", "percent")))
LONG = Layout(first=2, header_rows=(1,), period_col=1, label_col=2, horizon_col=3, first_col=4)


def test_armenian_quarter_notation_is_a_quarter():
    assert PeriodParser("quarterly")("2017Եռ3", None) == date(2017, 9, 30)


def test_long_rows_become_item_horizon_statistic_series_dated_by_the_survey():
    grid = grid_of([
        ["Date of survey", "Indicator", "Forecast horizon", "Mean", "Standard deviation"],
        ["2025Q1", "Inflation, %", "2025Q1", 3.0, 1.0],
        ["2025Q1", "Inflation, %", "2025Q2", 3.5, 1.2],
        ["2025Q2", "Inflation, %", "2025Q2", 2.8, 0.9],
        ["2025Q2", "Exchange rate (AMD/USD)", "2025Q3", 390.0, 5.0],
    ])
    series = {item.label: item for item in long_table(grid, LONG, SURVEY, True)}
    now = series["Inflation, % / Survey quarter / Mean"]
    assert {period: value for period, (value, _, _) in now.values.items()} == {date(2025, 3, 31): 3.0,
                                                                                date(2025, 6, 30): 2.8}
    assert (now.unit, now.measure) == ("percent", "mean")
    assert series["Inflation, % / Survey quarter / Standard deviation"].unit == "percentage_point"
    ahead = series["Inflation, % / 1 quarter ahead / Mean"]
    assert list(ahead.values) == [date(2025, 3, 31)]
    assert series["Exchange rate (AMD/USD) / Survey quarter / Mean"].unit == "amd_per_usd"


def test_horizons_count_from_the_first_row_of_a_survey_and_item():
    # The English sheet 1d repeats the 2025 horizons for the 2026 survey.
    grid = grid_of([
        ["Date of survey", "Indicator", "Forecast horizon", "Mean", "Standard deviation"],
        ["2026Q1", "Agriculture, %", "2025Q1", 2.3, 1.5],
        ["2026Q1", "Agriculture, %", "2025Q2", 2.6, 1.4],
    ])
    labels = [item.label for item in long_table(grid, LONG, SURVEY, True)]
    assert "Agriculture, % / Survey quarter / Mean" in labels and "Agriculture, % / 1 quarter ahead / Mean" in labels


def test_long_series_pair_by_item_then_by_horizon_and_statistic():
    def survey(item, code, value):
        return Series(position=0, path=[item, "h", "s"], code=code, values={date(2025, 3, 31): (value, "", "")})
    english = [survey("Inflation, %", "0/0", 2.0), survey("Inflation, %", "1/0", 2.0),
               survey("Growth, %", "0/0", 5.0), survey("Growth, %", "1/0", 5.0)]
    armenian = [survey("Աճ, %", "1/0", 5.0), survey("Աճ, %", "0/0", 5.0),
                survey("Գնաճ, %", "0/0", 2.0), survey("Գնաճ, %", "1/0", 2.0)]
    pairs = long_pairs(english, armenian)
    assert pairs[0].path[0] == "Գնաճ, %" and pairs[0].code == "0/0"
    assert pairs[3].path[0] == "Աճ, %" and pairs[3].code == "1/0"  # equal values do not decide the horizon


def test_column_codes_take_their_legend_names_and_declared_headers_and_period_fixes():
    grid = grid_of([
        ["Capital adequacy and liquidity ratios"],
        [None, "N1", "N2(1)", None],
        ["31/01/20010", 0.2, 0.3, None],
        [44957, 0.21, 0.31, 2.1],
        [None],
        ["N1", "Regulatory capital to risk-weighted assets"],
        ["N2(1)", "Liquid assets to total assets"],
    ])
    ratios = table(unit=None, label_units=((r".", "percent", 100.0),), code_legend=(6, 7, 1, 2),
                   period_fixes=(("31/01/20010", "31/01/2010"),))
    layout = Layout(first=3, last=4, header_rows=(2,), header_cells=((2, 4, "Liquidity coverage ratio"),))
    series, unparsed = rows_table(grid, layout, ratios, True)
    assert unparsed == 0
    labels = {item.label: item for item in series}
    n1 = labels["N1 / Regulatory capital to risk-weighted assets"]
    assert sorted(n1.values) == [date(2010, 1, 31), date(2023, 1, 31)] and (n1.unit, n1.scale) == ("percent", 100.0)
    assert "Liquidity coverage ratio" in labels


def test_merged_cells_are_skipped_and_declared_row_labels_fill_empty_ones():
    grid = grid_of([
        [None, None, "I - 2020", None, None, "II - 2020", None, None],
        [None, None, "ATM", None, "POS", "ATM", None, "POS"],
        [None, None, "Yerevan", "Regions", None, "Yerevan", "Regions", None],
        [None, None, 918, 626, None, 919, 625, None],
        ["1", "Infrastructure", 1544, None, 11613, 1544, None, 12362],
    ])
    layout = Layout(first=4, last=5, period_row=1, header_rows=(2, 3), label_col=2, first_col=3,
                    row_label_cells=((4, 2, "Infrastructure"),))
    devices = table(layout="grouped", frequency="quarterly", group_width=3, merged_cells=((5, 0),))
    series = {item.label: item for item in grouped_table(grid, layout, devices, True)}
    assert set(series) == {"Infrastructure / ATM / Yerevan", "Infrastructure / ATM / Regions", "Infrastructure / POS"}
    assert series["Infrastructure / ATM / Yerevan"].values[date(2020, 3, 31)][0] == 918


def test_rows_without_armenian_values_take_the_label_of_their_source_row():
    english = [Series(position=6, path=["Non-life"], values={date(2026, 6, 30): (1, "", "")}),
               Series(position=10, path=["Railway"], values={date(2026, 6, 30): (0, "", "")})]
    armenian = [Series(position=6, path=["Ոչ կյանքի"], values={date(2026, 6, 30): (1, "", "")})]
    pairs = position_labels(english, armenian, {0: armenian[0]}, {6: "Ոչ կյանքի", 10: "Երկաթուղային"})
    assert pairs[1].label == "Երկաթուղային" and not pairs[1].values
    # Pairs from other rows mean the layouts differ: no label is borrowed.
    shifted = [Series(position=7, path=["Ոչ կյանքի"], values={date(2026, 6, 30): (1, "", "")})]
    assert 1 not in position_labels(english, shifted, {0: shifted[0]}, {10: "Երկաթուղային"})
