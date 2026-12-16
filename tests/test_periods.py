"""Period and number parsing of workbooks and exports."""

from datetime import date

import pytest

from arm_cba_stats.parser import number, period
from arm_cba_stats.workbook_series import (
    Layout,
    PeriodParser,
    Series,
    Table,
    column_periods,
    match_armenian,
    month_number,
)


def test_english_and_armenian_month_names():
    assert month_number("january") == 1
    assert month_number("sep") == 9
    assert month_number("հոկտեմբեր") == 10
    assert month_number("օգոոստոս") == 8  # a typo in an Armenian workbook
    assert month_number("total") is None


def test_monthly_names_carry_the_year_and_roll_over():
    parse = PeriodParser("monthly")
    assert parse("November 2024", None) == date(2024, 11, 30)
    assert parse("December", None) == date(2024, 12, 31)
    assert parse("January", None) == date(2025, 1, 31)
    assert parse("Փետրվար", None) == date(2025, 2, 28)


def test_month_without_any_year_is_not_a_period():
    assert PeriodParser("monthly")("March", None) is None


def test_explicit_year_argument_is_used_for_month_names():
    parse = PeriodParser("monthly")
    assert parse("Հունվար", None, year=2026) == date(2026, 1, 31)


def test_repeated_month_name_is_read_as_the_next_year():
    """Known limitation: a month name repeated by mistake moves every later month one year on.

    Workbook tables are cross-checked against the Armenian version and the QC checks; this test documents the
    behaviour so that a change to it is deliberate.
    """
    parse = PeriodParser("monthly")
    assert parse("January 2025", None) == date(2025, 1, 31)
    assert parse("February", None) == date(2025, 2, 28)
    assert parse("February", None) == date(2026, 2, 28)


@pytest.mark.parametrize("text,value,expected", [
    ("2011.1", None, date(2011, 3, 31)),
    (None, 2026.3, date(2026, 9, 30)),
    ("2015 Q2", None, date(2015, 6, 30)),
    ("2015-Q4", None, date(2015, 12, 31)),
])
def test_quarters(text, value, expected):
    assert PeriodParser("quarterly")(text, value) == expected


def test_numeric_quarter_with_invalid_quarter_is_rejected():
    assert PeriodParser("quarterly")(None, 2026.7) is None


def test_years_dates_and_excel_serials():
    parse = PeriodParser("monthly")
    assert parse(None, 2024.0) == date(2024, 12, 31)
    assert parse("31.03.2025", None) == date(2025, 3, 31)
    assert parse(None, 45000.0) == date(2023, 3, 31)  # Excel serial of 2023-03-15


def test_column_periods_take_years_from_the_year_row(grid):
    sheet = grid([
        ["Indicator", 2025, None, 2026],
        [None, "November", "December", "January"],
        ["Loans", 1, 2, 3],
    ])
    table = Table(key="t", section=1, en_file="e", hy_file="h", sheet=1, layout="columns", frequency="monthly",
                  measure="value", unit="million_amd", en=Layout(first=3, period_row=2, year_row=1),
                  hy=Layout(first=3, period_row=2, year_row=1))
    periods = column_periods(sheet, table.en, table)
    assert [value[0] for value in periods.values()] == [date(2025, 11, 30), date(2025, 12, 31), date(2026, 1, 31)]


def test_armenian_series_are_paired_by_equal_values():
    january, february = date(2025, 1, 31), date(2025, 2, 28)
    english = [Series(1, ["Loans"], values={january: (10.0, "", "B2"), february: (11.0, "", "C2")}),
               Series(2, ["Deposits"], values={january: (20.0, "", "B3"), february: (21.0, "", "C3")})]
    armenian = [Series(1, ["Ավանդներ"], values={january: (20.0, "", "B2"), february: (21.0, "", "C2")}),
                Series(2, ["Վարկեր"], values={january: (10.0, "", "B3"), february: (11.0, "", "C3")})]
    pairs = match_armenian(english, armenian)
    assert pairs[0].label == "Վարկեր"
    assert pairs[1].label == "Ավանդներ"


@pytest.mark.parametrize("raw,expected", [
    ("1,5", 1.5), ("1 234.5", 1234.5), ("(12)", -12.0), ("-", None), (" X ", None), (True, None), (7, 7.0),
])
def test_number(raw, expected):
    assert number(raw) == expected


def test_period_drops_calendar_parts_finer_than_the_frequency():
    quarter = period("2025-03-31", "quarterly")
    assert quarter["period_date"] == date(2025, 3, 31)
    assert quarter["period_month"] is None and quarter["period_quarter"] == 1
    annual = period("2025-12-31", "annual")
    assert annual["period_quarter"] is None and annual["period_year"] == 2025
