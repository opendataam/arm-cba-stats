"""Armenian-only Statistical overview: month letters, layouts, edition merging and units."""

from datetime import date

import pytest

from arm_cba_stats import bulletin, series_meta
from arm_cba_stats.bulletin import (
    BulletinTable,
    Source,
    clean,
    columns_items,
    daily_items,
    month_periods,
    resolve,
    rows_items,
    same_value,
)


def table(layout="columns", unit="million_amd", **kwargs):
    return BulletinTable("statistical_overview/test", "9.9", layout, unit, **kwargs)


# ---------------------------------------------------------------------------------------------- months


def test_month_letters_are_counted_on_from_an_unambiguous_first_column(grid):
    sheet = grid([
        ["Ցուցանիշներ", 2025, 2026],
        [None, "Դ", "Հ", "Փ", "Մ", "Ա", "Մ", "Հ", "Հ", "Օ", "Ս"],
    ])
    row, periods = month_periods(sheet)
    assert row == 2
    assert [value[0] for value in periods.values()] == [
        date(2025, 12, 31), date(2026, 1, 31), date(2026, 2, 28), date(2026, 3, 31), date(2026, 4, 30),
        date(2026, 5, 31), date(2026, 6, 30), date(2026, 7, 31), date(2026, 8, 31), date(2026, 9, 30)]


def test_two_digit_suffix_is_a_year_and_latin_o_is_august(grid):
    with pytest.raises(ValueError, match="ambiguous"):
        month_periods(grid([[None, "Հ 26", "Փ 26"]]))  # January cannot be told from June, July or October
    _, periods = month_periods(grid([[None, "Ս 25", "Հ 25", "Ն 25", "Դ 25", "Հ 26"]]))
    assert [value[0] for value in periods.values()] == [
        date(2025, 9, 30), date(2025, 10, 31), date(2025, 11, 30), date(2025, 12, 31), date(2026, 1, 31)]
    _, periods = month_periods(grid([[None, "O 26", "Ս 26"]]))
    assert [value[0] for value in periods.values()] == [date(2026, 8, 31), date(2026, 9, 30)]


def test_one_digit_suffix_is_a_footnote(grid):
    sheet = grid([["", 2025, 2026], [None, "Դ 2", "Հ", "Փ 3"]])
    _, periods = month_periods(sheet)
    assert [value[0] for value in periods.values()] == [date(2025, 12, 31), date(2026, 1, 31), date(2026, 2, 28)]


def test_a_letter_that_breaks_the_sequence_is_an_error(grid):
    sheet = grid([["", 2025, 2026], [None, "Դ", "Փ"]])
    with pytest.raises(ValueError, match="breaks the sequence"):
        month_periods(sheet)


def test_date_headers_ignore_the_column_of_changes(grid):
    sheet = grid([[None, "31.08.2026", "Փաստացի 30.09.2026", "30.09.2026-\n31.08.2026"]])
    _, periods = month_periods(sheet)
    assert {col: value[0] for col, value in periods.items()} == {2: date(2026, 8, 31), 3: date(2026, 9, 30)}


def test_no_period_row_is_an_error(grid):
    with pytest.raises(ValueError, match="No row"):
        month_periods(grid([["Title"], ["Label", 1, 2]]))


# ---------------------------------------------------------------------------------------------- labels


@pytest.mark.parametrize("raw,expected", [
    ("Շահույթ / վնաս2", "Շահույթ / վնաս"),
    ("Զուտ ակտիվների արժեք (NAV)1", "Զուտ ակտիվների արժեք (NAV)"),
    ("Միջբանկ. 1,2", "Միջբանկ."),
    ("M2", "M2"),
    ("Ն11", "Ն11"),
    ("  ", None),
])
def test_footnote_marks_are_removed_from_labels(raw, expected):
    assert clean(raw) == expected


# --------------------------------------------------------------------------------------------- layouts


def test_columns_layout_groups_rows_under_headings_without_values(grid):
    sheet = grid([
        ["TITLE"],
        ["Ցուցանիշներ", "Դ 25", "Հ 26"],
        ["Ծավալ (մլն ՀՀ դրամ)"],
        ["ԱՄՆ դոլար", 10, 11],
        ["Եվրո", 5, None],
        ["Քանակ"],
        ["ԱՄՆ դոլար", 100, 101],
        ["1 Ծանոթագրություն"],
    ])
    items = columns_items(sheet, table())
    assert [item.path for item in items] == [("Ծավալ (մլն ՀՀ դրամ)", "ԱՄՆ դոլար"), ("Ծավալ (մլն ՀՀ դրամ)", "Եվրո"),
                                             ("Քանակ", "ԱՄՆ դոլար")]
    assert items[0].values[date(2026, 1, 31)][0] == 11
    assert date(2026, 1, 31) not in items[1].values


def test_declared_levels_build_paths_for_repeated_labels(grid):
    sheet = grid([
        ["", 2025, 2026],
        ["Վարկեր", "Դ", "Հ"],
        ["Ձեռնարկություններին", 10, 12],
        ["Դրամով", 6, 7],
        ["Մասնավոր", 5, 6],
        ["Պետական", 1, 1],
        ["Արտարժույթով", 4, 5],
        ["Մասնավոր", 4, 5],
        ["Պետական", None, None],
    ])
    spec = table(levels=(r"^ձեռնարկություններին$", r"^(դրամով|արտարժույթով)$"), leaf_pattern=r"^(մասնավոր|պետական)$")
    paths = [item.path for item in columns_items(sheet, spec)]
    assert paths == [
        ("Ձեռնարկություններին",), ("Ձեռնարկություններին", "Դրամով"), ("Ձեռնարկություններին", "Դրամով", "Մասնավոր"),
        ("Ձեռնարկություններին", "Դրամով", "Պետական"), ("Ձեռնարկություններին", "Արտարժույթով"),
        ("Ձեռնարկություններին", "Արտարժույթով", "Մասնավոր")]


def test_values_in_a_heading_row_reject_the_edition(grid):
    sheet = grid([
        ["Ցուցանիշներ", "31.08.2026", "30.09.2026"],
        ["Ընդհանուր պարտավորություններ", 100, 110],
        ["այդ թվում՝", 7, 8],
        ["Բանկերի թղթակցային հաշիվներ", 50, 52],
    ])
    with pytest.raises(ValueError, match="shifted"):
        columns_items(sheet, table())


def test_rows_layout_reads_years_months_groups_and_skips_totals(grid):
    sheet = grid([
        ["TITLE"],
        ["մլն միավոր"],
        [" Արժույթը", "Արտարժույթի առք", None],
        [None, "Ծավալ", "Փոխարժեք"],
        [2026],
        ["ԱՄՆ դոլար"],
        ["Հունվար", 42, 380.0],
        ["Փետրվար", 25, 377.9],
        ["Ընդամենը", 67, 379.0],
        ["Եվրո"],
        ["Հունվար", 2, 440.0],
    ])
    items = {item.path: item for item in rows_items(sheet, table("rows", None))}
    assert set(items) == {("ԱՄՆ դոլար", "Արտարժույթի առք", "Ծավալ"), ("ԱՄՆ դոլար", "Արտարժույթի առք", "Փոխարժեք"),
                          ("Եվրո", "Արտարժույթի առք", "Ծավալ"), ("Եվրո", "Արտարժույթի առք", "Փոխարժեք")}
    usd = items[("ԱՄՆ դոլար", "Արտարժույթի առք", "Ծավալ")]
    assert {period: value[0] for period, value in usd.values.items()} == {date(2026, 1, 31): 42, date(2026, 2, 28): 25}


def test_table_parts_headed_with_different_years_reject_the_edition(grid):
    sheet = grid([[None, "Առք"], [2026], ["ԱՄՆ դոլար"], ["Հունվար", 1],
                  [None, "Վաճառք"], [2025], ["ԱՄՆ դոլար"], ["Հունվար", 1]])
    with pytest.raises(ValueError, match="different periods"):
        rows_items(sheet, table("rows", None))


def test_daily_layout_dates_every_trading_day(grid):
    sheet = grid([["Ամսաթիվ", 2026], [None, "Փ", "Մ"], [1, 380.1, 381.0], [2, "-", 382.0], [3, 379.9, None]])
    item, = daily_items(sheet, table("daily", "amd_per_usd", label="rate"))
    assert item.values[date(2026, 2, 1)][0] == 380.1
    assert date(2026, 2, 2) not in item.values
    assert item.values[date(2026, 3, 2)][0] == 382.0


def test_daily_value_on_a_day_the_month_does_not_have_is_an_error(grid):
    sheet = grid([["Ամսաթիվ", 2026], [None, "Փ", "Մ"], [30, 380.0, 381.0]])
    with pytest.raises(ValueError, match="Day 30"):
        daily_items(sheet, table("daily", "amd_per_usd", label="rate"))


# ----------------------------------------------------------------------------------------- merging


def source(edition, value, factor=1.0, rounding=0.0):
    return Source(date(*edition), value, "raw", "9.9!B2", {"file_id": "f", "format": "xlsx"}, factor, rounding)


def test_equal_values_keep_the_latest_edition():
    january = date(2026, 1, 31)
    chosen = resolve({january: [source((2026, 1, 31), 5.0), source((2026, 2, 28), 5.0)]})
    assert chosen[january][0] == date(2026, 2, 28)


def test_a_confirmed_revision_wins_over_older_confirmed_values():
    march = date(2026, 3, 31)
    sources = [source((2026, 3, 31), 2865), source((2026, 4, 30), 2865), source((2026, 7, 31), 2065),
               source((2026, 8, 31), 2065)]
    assert resolve({march: sources})[march][1] == 2065


def test_a_single_deviating_edition_does_not_override_a_confirmed_value():
    january = date(2025, 1, 31)
    sources = [source((2025, 8, 31), 81), source((2025, 9, 30), 81), source((2026, 1, 31), 42)]
    assert resolve({january: sources})[january][1] == 81


def test_unconfirmed_values_are_chosen_by_closeness_to_neighbouring_months():
    months = [date(2025, 10, 31), date(2025, 11, 30), date(2025, 12, 31), date(2026, 1, 31)]
    candidates = {
        months[0]: [source((2025, 10, 31), 64260), source((2025, 11, 30), 64260)],
        months[1]: [source((2025, 11, 30), 71069), source((2025, 12, 31), 71069)],
        months[2]: [source((2025, 12, 31), 77819), source((2026, 1, 31), 77819206)],  # one edition in thousands
        months[3]: [source((2026, 1, 31), 84000), source((2026, 2, 28), 84000)],
    }
    assert resolve(candidates)[months[2]][1] == 77819


def test_scale_factors_make_editions_comparable():
    december = date(2025, 12, 31)
    sources = [source((2025, 12, 31), 77819.0), source((2026, 1, 31), 77819000.0, 1e-3)]
    chosen = resolve({december: sources})[december]
    assert chosen.scaled == pytest.approx(77819.0)


def test_a_rounded_pdf_value_confirms_the_workbook_value_within_its_rounding():
    # The PDF editions print 2755119 where the workbook holds 2755119.337: one value, confirmed by two editions.
    january = date(2026, 1, 31)
    sources = [source((2025, 6, 30), 2755119.0, rounding=0.5), source((2026, 2, 28), 2755119.337),
               source((2026, 3, 31), 2755000.0)]
    assert resolve({january: sources})[january].value == 2755119.337
    # A ratio printed as 131.2 is the workbook's 131.24, not its 130.6 (a real difference between the two versions).
    assert same_value(source((2026, 6, 30), 131.2, rounding=0.05), source((2026, 6, 30), 131.24))
    assert not same_value(source((2026, 6, 30), 131.2, rounding=0.05), source((2026, 6, 30), 130.6))


# ------------------------------------------------------------------------------------------- units


def test_currency_units_come_from_the_label_path():
    spec = table(unit=None, units=((r"ծավալ", "million_{cur}", None), (r"փոխարժեք", "amd_per_{cur}", None)))
    assert bulletin.unit_of(spec, ("ԱՄՆ դոլար", "Արտարժույթի առք", "Փոխարժեք")) == ("amd_per_usd", "value")
    unit, _ = bulletin.unit_of(spec, ("Ռուսական ռուբլի", "Ծավալ (մլն միավոր)"))
    assert unit == "million_rub" and series_meta.UNITS[unit][1] == 1e6
    with pytest.raises(ValueError, match="No currency"):
        bulletin.unit_of(spec, ("Ընդամենը", "Փոխարժեք"))


def test_share_rows_get_their_own_measure():
    spec = table(units=((r"կշիռ", "percent", "share_of_total"),))
    assert bulletin.unit_of(spec, ("կշիռն ընդհանուր վարկային ներդրումներում (%)", "երկարաժամկետ")) == \
        ("percent", "share_of_total")
    assert bulletin.unit_of(spec, ("մնացորդը (մլն ՀՀ դրամ)", "երկարաժամկետ")) == ("million_amd", "value")


def test_declared_tables_have_unique_keys_and_known_layouts():
    keys = [spec.key for spec in bulletin.TABLES]
    assert len(keys) == len(set(keys))
    assert {spec.layout for spec in bulletin.TABLES} <= set(bulletin.LAYOUTS)
    assert all(spec.unit or spec.units for spec in bulletin.TABLES)


def test_overview_flows_summed_since_january_give_monthly_values(db):
    flows = dict(db.execute(
        "SELECT table_key, count(*) FROM dim_series WHERE dataset_id = 'cba_261' AND accumulation = 'year_to_date' "
        "GROUP BY 1").fetchall())
    assert flows == {"statistical_overview/8.2": 7, "statistical_overview/8.4": 7, "statistical_overview/8.6": 5,
                     "statistical_overview/8.8": 3, "statistical_overview/8.12": 5}
    # Premiums of February 2025 alone: the change that the February 2025 edition prints (13747 - 7160).
    february = db.execute(
        "SELECT p.period_value FROM v_year_to_date_period p JOIN dim_series s USING (series_id) "
        "WHERE s.table_key = 'statistical_overview/8.6' AND s.label_hy = 'Ապահովագրավճարների համախառն մեծությունը' "
        "AND p.period_date = DATE '2025-02-28'").fetchone()[0]
    assert february == 6587
    stocks = db.execute(
        "SELECT count(*) FROM dim_series WHERE dataset_id = 'cba_261' AND accumulation IS NOT NULL "
        "AND label_en ILIKE '%previous period%'").fetchone()[0]
    assert stocks == 0  # retained profit of previous periods is a stock
