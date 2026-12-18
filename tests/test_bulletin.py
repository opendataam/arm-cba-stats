"""Armenian-only Statistical overview: month letters, layouts, edition merging and units."""

from datetime import date

import pytest

from arm_cba_stats import bulletin, series_meta
from arm_cba_stats.bulletin import (
    BulletinTable,
    Source,
    clean,
    columns_items,
    cross_section_items,
    daily_items,
    month_periods,
    repeats_previous,
    resolve,
    retitled,
    rows_items,
    same_value,
    stored_rounding,
    title_month,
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


def test_date_headings_give_their_month_even_when_a_month_is_skipped_or_the_day_is_impossible(grid):
    # The September 2026 edition of 6.5 omits July and heads September "31.09.2026".
    _, periods = month_periods(grid([[None, "30.06.2026", "31.08.2026", "31.09.2026"]]))
    assert [value[0] for value in periods.values()] == [date(2026, 6, 30), date(2026, 8, 31), date(2026, 9, 30)]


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


# Table 5.7: interest rates by marz in two parts (AMD and foreign currency), lenders over maturities.
CROSS_SECTION = [
    [None], [None],
    [("ԲԱՆԿԵՐԻ ԵՎ ՎԱՐԿԱՅԻՆ ԿԱԶՄԱԿԵՐՊՈՒԹՅՈՒՆՆԵՐԻ ԿՈՂՄԻՑ ԱՊՐԻԼ ԱՄՍՎԱ ԸՆԹԱՑՔՈՒՄ ՏՐԱՄԱԴՐՎԱԾ ՎԱՐԿԵՐԻ "
      "ՏՈԿՈՍԱԴՐՈՒՅՔՆԵՐՆ ԸՍՏ ՄԱՐԶԵՐԻ 1")],
    [None],
    ["Մարզ", "ՀՀ դրամ"],
    [None, "ընդամենը", None, "որից՝ բանկեր", None],
    [None, "մինչև 1 տարի", "1−5 տարի", "մինչև 1 տարի", "1−5 տարի"],
    ["Երևան", 14.4, 16.2, 14.3, 16.5],
    ["Շիրակ", 16.0, "-", 16.0, 17.3],
    [None],
    ["Մարզ", "Արտարժույթ"],
    [None, "ընդամենը", None, "որից՝ բանկեր", None],
    [None, "մինչև 1 տարի", "1−5 տարի", "մինչև 1 տարի", "1−5 տարի"],
    ["Երևան", 6.0, 8.3, 6.0, 8.1],
    ["Շիրակ", "-", "-", "-", "-"],
    ["1 Ներկայացված են վարկերի միջին կշռված տոկոսադրույքներն ըստ վարկային ռեգիստրի տվյալների:"],
]


def test_a_cross_section_labels_columns_by_part_and_merged_headers_and_dates_values_by_the_edition(grid):
    items = cross_section_items(grid(CROSS_SECTION), table("cross_section", "percent"), date(2026, 4, 30))
    found = {item.path: item.values for item in items}
    assert found[("Երևան", "ՀՀ դրամ", "ընդամենը", "1−5 տարի")] == {date(2026, 4, 30): (16.2, "2026-04", "C8")}
    assert found[("Շիրակ", "ՀՀ դրամ", "որից՝ բանկեր", "մինչև 1 տարի")][date(2026, 4, 30)][0] == 16.0
    assert found[("Երևան", "Արտարժույթ", "որից՝ բանկեր", "1−5 տարի")][date(2026, 4, 30)][0] == 8.1
    # A dash is a cell without loans, and a row of dashes gives no series.
    assert ("Շիրակ", "ՀՀ դրամ", "ընդամենը", "1−5 տարի") not in found
    assert len(items) == 4 + 3 + 4


def test_a_cross_section_needs_the_edition_and_column_headers_above_its_values(grid):
    with pytest.raises(ValueError, match="from the edition"):
        cross_section_items(grid(CROSS_SECTION), table("cross_section", "percent"))
    with pytest.raises(ValueError, match="above the column headers"):
        cross_section_items(grid([["Title"], ["Երևան", 14.4, 16.2]]), table("cross_section", "percent"),
                            date(2026, 4, 30))


def test_the_title_names_the_month_and_may_keep_a_leftover_of_the_earlier_month():
    november = "ԲԱՆԿԵՐԻ ԵՎ ՎԱՐԿԱՅԻՆ ԿԱԶՄԱԿԵՐՊՈՒԹՅՈՒՆՆԵՐԻ ԿՈՂՄԻՑ ՀՈԿՏԵՄԲԵ ՆՈՅԵՄԲԵՐ ԱՄՍՎԱ ԸՆԹԱՑՔՈՒՄ ՏՐԱՄԱԴՐՎԱԾ"
    assert title_month(november) == (11, "ՀՈԿՏԵՄԲԵ ՆՈՅԵՄԲԵՐ")
    assert title_month(CROSS_SECTION[2][0]) == (4, "ԱՊՐԻԼ")
    assert retitled(november, 5) == "ԲԱՆԿԵՐԻ ԵՎ ՎԱՐԿԱՅԻՆ ԿԱԶՄԱԿԵՐՊՈՒԹՅՈՒՆՆԵՐԻ ԿՈՂՄԻՑ ՄԱՅԻՍ ԱՄՍՎԱ ԸՆԹԱՑՔՈՒՄ ՏՐԱՄԱԴՐՎԱԾ"
    assert title_month("ՏՈԿՈՍԱԴՐՈՒՅՔՆԵՐՆ ԸՍՏ ՄԱՐԶԵՐԻ") is None
    with pytest.raises(ValueError, match="No month"):
        retitled("ՏՈԿՈՍԱԴՐՈՒՅՔՆԵՐՆ ԸՍՏ ՄԱՐԶԵՐԻ", 5)


# ----------------------------------------------------------------------------------------- merging


def source(edition, value, factor=1.0, rounding=0.0):
    return Source(date(*edition), value, "raw", "9.9!B2", {"file_id": "f", "format": "xlsx"}, factor, rounding)


def test_equal_values_keep_the_latest_edition():
    january = date(2026, 1, 31)
    chosen = resolve({january: [source((2026, 1, 31), 5.0), source((2026, 2, 28), 5.0)]})
    assert chosen[january][0] == date(2026, 2, 28)


def test_the_latest_edition_revises_values_that_earlier_editions_agree_on():
    # The January 2026 edition revises the 2024 monetary base that twelve editions of 2025 published alike.
    june = date(2024, 6, 30)
    sources = [source((2025, month, 28), 1789901.0) for month in range(1, 13)] + [source((2026, 1, 31), 1761980.91)]
    assert resolve({june: sources})[june].value == 1761980.91
    # A single later edition revises a single earlier one, whatever the neighbouring months hold.
    january = date(2026, 1, 31)
    assert resolve({january: [source((2026, 1, 31), 25129.0), source((2026, 2, 28), 5672.24)]})[january].value == 5672.24


def test_a_thousandfold_value_of_any_edition_is_left_to_the_scale_check():
    # The merge does not guess which edition has the wrong scale: an earlier edition in thousands does not displace
    # the latest value, and a latest edition in thousands is kept for bulletin_scale_conflicts to report.
    december = date(2025, 12, 31)
    sources = [source((2025, 12, 31), 77819206.0), source((2026, 1, 31), 77819.0), source((2026, 2, 28), 77819.0)]
    assert resolve({december: sources})[december].value == 77819.0
    sources = [source((2025, 12, 31), 77819.0), source((2026, 1, 31), 77819206.0)]
    assert resolve({december: sources})[december].value == 77819206.0


def test_a_rounded_latest_value_keeps_the_precise_earlier_value():
    # The June 2026 edition stores 11306 (whole units, like most editions) for May, which the May edition gave as
    # 11306.147.
    may = date(2026, 5, 31)
    sources = [source((2026, 5, 31), 11306.147, rounding=stored_rounding(11306.147)),
               source((2026, 6, 30), 11306.0, rounding=stored_rounding(11306.0))]
    assert resolve({may: sources})[may].value == 11306.147
    # Beyond the rounding of the less precise value a difference is a revision: 20.33 is not 20.5 rounded.
    sources = [source((2026, 1, 31), 20.33, rounding=0.005), source((2026, 3, 31), 20.5, rounding=0.05)]
    assert resolve({may: sources})[may].value == 20.5


@pytest.mark.parametrize("value,expected", [
    (11306.0, 0.5), (201.9, 0.05), (201.88, 0.005), (5672.238085000001, 5e-7), (0.0, 0.0), (-42.0, 0.5)])
def test_stored_rounding_is_half_a_unit_of_the_last_decimal(value, expected):
    assert stored_rounding(value) == pytest.approx(expected)


def test_an_edition_repeating_the_previous_one_under_moved_headings_is_detected():
    may, june, july = date(2025, 5, 31), date(2025, 6, 30), date(2025, 7, 31)

    def edition(month, values):
        return {(key, period): source((2025, month, 28), value)
                for key, periods in values.items() for period, value in periods.items()}

    previous = edition(6, {"n11": {may: 19.77, june: 19.88}, "n21": {may: 29.04, june: 28.89},
                           "n22": {may: 90.66, june: 90.3}})
    repeated = edition(7, {"n11": {june: 19.77, july: 19.88}, "n21": {june: 29.04, july: 28.89},
                           "n22": {june: 90.66, july: 90.3}})
    sound = edition(7, {"n11": {june: 20.11, july: 20.17}, "n21": {june: 28.63, july: 28.36},
                        "n22": {june: 89.59, july: 88.44}})
    assert repeats_previous(repeated, previous)
    assert not repeats_previous(sound, previous)
    # Constant values (the number of banks) agree in the common months too: no repetition.
    constant = {"banks": {may: 18, june: 18}, "branches": {may: 600, june: 600}, "offices": {may: 7, june: 7}}
    later = {key: {june: values[june], july: values[june]} for key, values in constant.items()}
    assert not repeats_previous(edition(7, later), edition(6, constant))


def test_a_cross_section_repeating_the_previous_month_is_detected():
    may, june = date(2026, 5, 31), date(2026, 6, 30)

    def edition(month, period, values):
        return {(key, period): source((2026, month, 28), value) for key, value in values.items()}

    rates = {"yerevan": 15.14, "shirak": 15.73, "lori": 15.6, "tavush": 16.5}
    previous = edition(5, may, rates)
    assert repeats_previous(edition(6, june, rates), previous, cross_section=True)
    assert not repeats_previous(edition(6, june, rates | {"shirak": 15.0}), previous, cross_section=True)
    # The same values without the cross-section rule share no month with the previous edition: no repetition.
    assert not repeats_previous(edition(6, june, rates), previous)


def test_date_headings_out_of_order_reject_the_edition(grid):
    # The March 2026 edition of 8.3 heads its March column with January.
    with pytest.raises(ValueError, match="not in date order"):
        month_periods(grid([[None, "Փաստացի ցուցանիշներ 28.02.2026", "Փաստացի ցուցանիշներ 31.01.2026"]]))


def test_scale_factors_make_editions_comparable():
    december = date(2025, 12, 31)
    sources = [source((2025, 12, 31), 77819.0), source((2026, 1, 31), 77819000.0, 1e-3)]
    chosen = resolve({december: sources})[december]
    assert chosen.scaled == pytest.approx(77819.0)


def test_a_rounded_pdf_value_equals_the_workbook_value_within_its_rounding():
    # The PDF editions print 2755119 where the workbook holds 2755119.337: one value, kept at full precision.
    january = date(2026, 1, 31)
    sources = [source((2025, 6, 30), 2755119.0, rounding=0.5), source((2026, 2, 28), 2755119.337)]
    assert resolve({january: sources})[january].value == 2755119.337
    # The latest edition prints the rounded value: still the same value, kept at the workbook's precision.
    sources = [source((2026, 2, 28), 2755119.337), source((2026, 3, 31), 2755119.0, rounding=0.5)]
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


def test_the_latest_edition_holds_the_overview_values(db):
    def value(table_key, label_en, period):
        rows = db.execute(
            "SELECT o.value * o.scale_factor FROM observation o JOIN dim_series s USING (series_id) "
            "WHERE s.table_key = ? AND s.label_en = ? AND o.period_date = ?",
            [f"statistical_overview/{table_key}", label_en, date(*period)]).fetchall()
        assert len(rows) <= 1
        return rows[0][0] if rows else None

    # The January 2026 edition revised 2024, which twelve editions of 2025 had published alike.
    assert value("4.2", "Monetary base", (2024, 6, 30)) == pytest.approx(1761980.91, abs=0.01)
    # A single later edition revises a single earlier one.
    assert value("8.2", "Other expenses", (2026, 1, 31)) == pytest.approx(5672.24, abs=0.01)
    # The August 2026 edition stores the July value rounded to 42: the July edition's 42.43 is the same value.
    assert value("8.6", "Cash", (2026, 7, 31)) == pytest.approx(42.43, abs=0.01)
    # The June and August 2025 editions of 8.3 repeat the previous edition under moved headings and are not read.
    n21 = "N21 (ratio of highly liquid assets to total assets)"
    assert [value("8.3", n21, (2025, month, day)) for month, day in ((5, 31), (6, 30), (7, 31), (8, 31))] == [
        28.89, 28.63, 28.36, 27.86]
    # The March 2026 edition heads its March column with January and is not read: January stays 29.89.
    assert value("8.3", n21, (2026, 1, 31)) == 29.89
    error = db.execute("SELECT error FROM meta_workbook_table "
                       "WHERE table_key = 'statistical_overview/8.3'").fetchone()[0]
    assert "2025-06 (PDF): the values repeat the 2025-05 edition" in error
    assert "2025-08: the values repeat the 2025-07 edition" in error
    assert "2026-03: Date columns" in error


def test_non_performing_assets_by_sector_come_from_the_workbooks(db):
    rows = db.execute(
        "SELECT count(DISTINCT s.series_id), count(*), min(o.period_date), max(o.period_date) "
        "FROM observation o JOIN dim_series s USING (series_id) WHERE s.table_key = 'statistical_overview/6.5'").fetchone()
    assert rows == (14, 308, date(2024, 12, 31), date(2026, 9, 30))
    total = dict(db.execute(
        "SELECT o.period_date, o.value FROM observation o JOIN dim_series s USING (series_id) "
        "WHERE s.table_key = 'statistical_overview/6.5' AND s.label_en = 'Non-performing assets' "
        "AND s.unit_code = 'percent' AND s.measure_code = 'share_of_total'").fetchall())
    # July 2026 comes from the August edition, which the September edition skips; September is headed 31.09.2026.
    assert (total[date(2026, 7, 31)], total[date(2026, 8, 31)], total[date(2026, 9, 30)]) == (1.24, 1.35, 1.3)
    error = db.execute("SELECT error FROM meta_workbook_table "
                       "WHERE table_key = 'statistical_overview/6.5'").fetchone()[0]
    assert error.count("(PDF): no header of months or dates") == 7  # the PDF editions print no dates


def test_interest_rates_by_marz_take_the_month_of_every_edition(db):
    rows = db.execute(
        "SELECT count(DISTINCT s.series_id), count(*), min(o.period_date), max(o.period_date), "
        "count(DISTINCT o.period_date), min(s.unit_code), max(s.unit_code) "
        "FROM observation o JOIN dim_series s USING (series_id) WHERE s.table_key = 'statistical_overview/5.7'").fetchone()
    assert rows == (197, 3553, date(2025, 1, 31), date(2026, 9, 30), 20, "percent", "percent")
    yerevan = dict(db.execute(
        "SELECT o.period_date, o.value FROM observation o JOIN dim_series s USING (series_id) "
        "WHERE s.table_key = 'statistical_overview/5.7' "
        "AND s.label_hy = 'Երևան / ՀՀ դրամ / ընդամենը / մինչև 1 տարի'").fetchall())
    # January 2025 comes from the PDF edition; the June 2026 workbook names May in its title but holds June.
    assert (yerevan[date(2025, 1, 31)], yerevan[date(2026, 5, 31)], yerevan[date(2026, 6, 30)]) == (14.0, 15.14, 14.2)
    assert date(2025, 5, 31) not in yerevan
    error = db.execute("SELECT error FROM meta_workbook_table "
                       "WHERE table_key = 'statistical_overview/5.7'").fetchone()[0]
    assert "2025-05 (PDF): page 52" in error  # a line of the May 2025 PDF prints 8 values for 9 columns
    assert "2026-06: the title names ՄԱՅԻՍ, read as the edition month" in error
