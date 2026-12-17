"""Units, identifiers, edge zeros and scale breaks of generic series."""

from datetime import date

import pytest

from arm_cba_stats import series_meta
from arm_cba_stats.series_meta import (
    apply_scale_breaks,
    apply_series_rules,
    edge_zero_status,
    exchange_unit,
    fix_typos,
    flag_implausible,
    implausible_status,
    load_series_rules,
    normalize,
    parse_unit,
    repair_english,
    repair_latin,
    resolve_unit,
    series_id,
    table_semantics,
    tenfold_jump_status,
)


def test_series_id_depends_on_content_not_position():
    first = series_id(50, "monthly", "value", "value, month", "M2 mln, AMD", 1)
    assert first == series_id(50, "monthly", "value", "Value,  month", " m2 MLN, amd", 1)
    assert first.startswith("cba_50_m_val_")
    assert first != series_id(50, "monthly", "value", "value, month", "M2 mln, AMD", 2)
    assert first != series_id(50, "monthly", "value", "value, month", "M2X mln, AMD", 1)


def test_normalize_repairs_armenian_letters_inside_latin_words():
    assert normalize("Total Assets thօսsand") == "total assets thousand"
    assert normalize("Ակտիվներ  հազար") == "ակտիվներ հազար"


def test_display_labels_keep_case_and_armenian_words():
    assert repair_latin("օ/w: accrսed interest mlո, AMD") == "o/w: accrued interest mln, AMD"
    assert repair_latin("Total Assets thօսsand, ՀՀ դրամ") == "Total Assets thousand, ՀՀ դրամ"
    assert repair_latin(None) is None


def test_english_labels_replace_cyrillic_lookalikes_but_keep_russian_words():
    # Russian abbreviations typed in English labels are transliterated, look-alikes in Latin words replaced.
    assert repair_english("РА Payment card infrastructure / АТМ / Yerevan") == "RA Payment card infrastructure / ATM / Yerevan"
    assert repair_english("Тransportations and warehouse economy") == "Transportations and warehouse economy"
    assert repair_english("Тousand drams, thօսsand") == "Tousand drams, thousand"
    # Russian words, a Russian text and Armenian words stay as they are.
    assert repair_english("Total, Ереван") == "Total, Ереван"
    assert repair_english("Всего активов") == "Всего активов"
    assert repair_english("ՀՀ դրամ АТМ") == "ՀՀ դրամ АТМ"
    assert repair_english(None) is None
    # Series identifiers keep the published text.
    assert normalize("АТМ") == "атм"


@pytest.mark.parametrize("label,measure,expected", [
    ("value, quarter", None, ("value", "quarterly")),
    ("base index, month", None, ("base_index", "monthly")),
    ("no frequency", None, (None, None)),
])
def test_table_semantics(label, measure, expected):
    assert table_semantics(label) == expected


@pytest.mark.parametrize("label_en,label_hy,measure,expected", [
    ("Total assets mln, USD", None, "value", "million_usd"),
    ("Loans thousand units, AMD", None, "value", "thousand_amd"),
    ("REER (index, 2010=100) (%)", None, "base_index", "index_2010_100"),
    ("Export (Total) (%)", None, "same_period_previous_year_cumulative", "percent_change"),
    ("Guarantees %", None, "value", "percent"),
    ("Money multiplier", None, "value", "ratio"),
    ("Accident insurance, piece", None, "value", "piece"),
    ("Total Assets", "Ակտիվներ հազար, ՀՀ դրամ", "value", "thousand_amd"),
    ("Other items", None, "value", None),
])
def test_units_from_labels(label_en, label_hy, measure, expected):
    assert parse_unit(label_en, label_hy, measure) == expected


def test_exchange_units_are_registered_once():
    assert exchange_unit("RUR") == "amd_per_rub"
    assert exchange_unit("irr", 100) == "amd_per_100_irr"
    assert series_meta.UNITS["amd_per_100_irr"][0] == "AMD/IRR"
    assert exchange_unit("not a code") is None


def test_edge_zeros_are_flagged():
    assert edge_zero_status([0, 0, 1.5, 0, 2, 0]) == [
        "leading_zero", "leading_zero", "reported", "reported", "reported", "trailing_zero"]
    assert edge_zero_status([0, 0]) == ["all_zero_series", "all_zero_series"]
    assert edge_zero_status([]) == []


def test_scale_breaks_apply_before_the_documented_date_and_keep_parser_factors():
    series = [{"series_id": "s", "dataset_id": "cba_55", "measure_code": "value", "label_en": "Factoring thousand"},
              {"series_id": "b", "dataset_id": "cba_261", "measure_code": "value", "label_en": "Interest income"}]
    observations = [{"series_id": "s", "period_date": date(2016, 12, 31), "value": 2.0},
                    {"series_id": "s", "period_date": date(2017, 1, 31), "value": 2000.0},
                    {"series_id": "b", "period_date": date(2026, 1, 31), "value": 6980980.0, "scale_factor": 1e-3}]
    rules = [{"dataset_id": "cba_55", "measure_code": "value", "label_regex": "thousand", "before": date(2017, 1, 1),
              "scale_factor": 1000.0}]
    assert apply_scale_breaks(series, observations, rules) == 1
    assert [observation["scale_factor"] for observation in observations] == [1000.0, 1.0, 1e-3]


def test_documented_scale_breaks_and_unit_rules_load():
    breaks = series_meta.load_scale_breaks()
    assert breaks and all(rule["scale_factor"] > 0 and rule["evidence"] for rule in breaks)
    rules = series_meta.load_unit_rules()
    assert rules and all(rule["unit_code"] in series_meta.UNITS for rule in rules)


DEPOSIT_RATES = [8.38, 8.38, 8.59, 8.43, 8.25, 7.95, 92.89, 8.25, 8.31, 8.20, 8.11, 8.05]


def test_an_isolated_rate_far_from_its_neighbours_is_a_spike():
    status = implausible_status(DEPOSIT_RATES, nonzero=False)
    assert status == [None] * 6 + ["implausible_spike"] + [None] * 5


@pytest.mark.parametrize("values", [
    [8.4, 8.5, 8.3, 8.4, 12.9, 12.8, 13.0, 12.9, 13.1, 12.8],    # a level shift
    [2.9, 1.75, 2.9, 1.6, 2.9, 1.5, 2.9, 1.7, 2.9, 1.6],       # an alternation of two quotes
    [100.0, 100.0, 100.00000001, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0],  # a constant total with noise
    [5.0, 5.0, 5.0, 5.0, 5.4, 5.0, 5.0, 5.0, 5.0, 5.0],           # a small deviation of a flat series
    [1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 64.0, 128.0, 256.0],       # exponential growth
])
def test_shifts_alternations_noise_and_trends_are_not_spikes(values):
    assert implausible_status(values, nonzero=False) == [None] * len(values)


def test_one_unit_of_the_last_published_digit_is_rounding_not_a_spike():
    # Table 6.5 prints the share of non-performing assets in information and communication as 0.01 and once 0.00.
    shares = [0.01] * 5 + [0.0] + [0.01] * 4
    assert implausible_status(shares, nonzero=False) == [None] * len(shares)
    shares = [0.01] * 5 + [0.5] + [0.01] * 4
    assert implausible_status(shares, nonzero=False) == [None] * 5 + ["implausible_spike"] + [None] * 4


def test_zero_exchange_rates_are_flagged_and_do_not_hide_spikes():
    rates = [567.6, 0.0, 579.0, 0.0, 579.5, 562.4, 0.0, 560.0, 5640.0, 558.0, 555.0, 0.0, 552.0]
    status = implausible_status(rates, nonzero=True)
    assert [index for index, flag in enumerate(status) if flag == "implausible_zero"] == [1, 3, 6, 11]
    assert [index for index, flag in enumerate(status) if flag == "implausible_spike"] == [8]
    assert implausible_status([0.0, 0.5, 0.0], nonzero=False) == [None, None, None]  # a rate may be zero


def test_flags_apply_to_rates_and_exchange_rates_but_not_to_amounts_or_deal_extremes():
    units = {"percent": {"value_kind": "percentage"}, "amd_per_usd": {"value_kind": "exchange_rate"},
             "million_amd": {"value_kind": "monetary_amount"}}
    series = [{"series_id": "rate", "unit_code": "percent", "measure_code": "weighted_average"},
              {"series_id": "max", "unit_code": "percent", "measure_code": "maximum"},
              {"series_id": "amount", "unit_code": "million_amd", "measure_code": "value"},
              {"series_id": "usd", "unit_code": "amd_per_usd", "measure_code": "value"}]
    observations = []
    for key in ("rate", "max", "amount"):
        for month, value in enumerate(DEPOSIT_RATES, 1):
            observations.append({"series_id": key, "period_date": date(2023, month, 28), "value": value / 100,
                                 "scale_factor": 100.0, "value_status": "reported"})
    observations.append({"series_id": "usd", "period_date": date(2023, 1, 31), "value": 0.0,
                         "value_status": "leading_zero"})
    observations.append({"series_id": "usd", "period_date": date(2023, 2, 28), "value": 0.0, "value_status": "reported"})
    assert flag_implausible(series, observations, units) == {"implausible_spike": 1, "implausible_zero": 1}
    flagged = {(o["series_id"], o["period_date"].month) for o in observations if o["value_status"].startswith("implausible")}
    assert flagged == {("rate", 7), ("usd", 2)}


def test_known_misspellings_of_official_labels_are_corrected_in_case():
    assert fix_typos("Exteranl debt, total") == "External debt, total"
    assert fix_typos("Goods and sevices, Credit, USD") == "Goods and services, Credit, USD"
    assert fix_typos("Mondatory motor vehicle liability insurance") == "Mandatory motor vehicle liability insurance"
    assert fix_typos("PAYMENT SYSYTEM") == "PAYMENT SYSTEM"
    assert fix_typos("Securitesation") == "Securitesation"  # whole words only
    assert repair_english("Exteranl debt thօսsand") == "External debt thousand"
    assert normalize("Exteranl debt") == "exteranl debt"  # identifiers keep the published spelling


def test_series_rules_mark_year_to_date_series_and_correct_labels():
    series = [{"series_id": "a", "dataset_id": "cba_65", "label_en": "Insurance Claims, thousand AMD"},
              {"series_id": "b", "dataset_id": "cba_65", "label_en": "Insurance amounts under active contracts, thousand AMD"},
              {"series_id": "c", "dataset_id": "cba_70", "label_en": "Total non-life insurance claims, thousand AMD",
               "label_hy": "published", "label_ru": "published"}]
    accumulation = [{"dataset_id": "cba_65", "label_regex": r"^insurance claims\b", "accumulation": "year_to_date",
                     "flow_sign": "non_negative", "evidence": "e"}]
    corrections = [{"dataset_id": "cba_70", "label_en": "Total non-life insurance claims, thousand AMD",
                    "label_en_corrected": "Total non-life insurance amounts, thousand AMD", "label_hy_corrected": "hy",
                    "label_ru_corrected": "ru", "evidence": "why"}]
    assert apply_series_rules(series, accumulation, corrections) == {"year_to_date": 1, "label_corrections": 1}
    assert (series[0]["accumulation"], series[0]["flow_sign"]) == ("year_to_date", "non_negative")
    assert "accumulation" not in series[1] and "flow_sign" not in series[1]
    assert (series[2]["label_en"], series[2]["label_hy"], series[2]["label_ru"], series[2]["label_note"]) == \
        ("Total non-life insurance amounts, thousand AMD", "hy", "ru", "why")
    with pytest.raises(ValueError, match="match no series"):
        apply_series_rules(series[1:2], accumulation, [])


def test_a_series_matched_by_two_accumulation_rules_fails():
    series = [{"series_id": "a", "dataset_id": "cba_261", "label_en": "Net provisions"}]
    rules = [{"dataset_id": "cba_261", "label_regex": regex, "accumulation": "year_to_date", "flow_sign": sign,
              "evidence": "e"} for regex, sign in (("^net provisions$", "signed"), ("provisions", "non_negative"))]
    with pytest.raises(ValueError, match="all match series a"):
        apply_series_rules(series, rules, [])


def test_documented_series_rules_load_with_evidence():
    accumulation, corrections = load_series_rules()
    assert accumulation and corrections
    assert all(rule["evidence"] for rule in accumulation + corrections)
    assert {rule["flow_sign"] for rule in accumulation} == {"non_negative", "signed"}


def test_accumulation_rules_need_a_flow_sign(tmp_path, monkeypatch):
    path = tmp_path / "accumulation.csv"
    path.write_text("dataset_id,label_regex,accumulation,flow_sign,evidence\n"
                    "cba_65,^insurance claims,year_to_date,positive,e\n", encoding="utf-8")
    monkeypatch.setattr(series_meta, "ACCUMULATION_PATH", path)
    with pytest.raises(ValueError, match="flow_sign"):
        load_series_rules()


def test_correction_rules_replace_a_wrong_label_unit_and_other_rules_only_fill_gaps():
    rules = [{"dataset_id": "cba_65", "label_regex": "^number of active insurance contracts", "unit_code": "piece",
              "unit_basis": "correction", "evidence": "values are items"},
             {"dataset_id": "cba_65", "label_regex": "", "unit_code": "million_usd", "unit_basis": "cross_check",
              "evidence": "e"}]
    label = "Number of Active Insurance contracts (item), thousand"
    assert resolve_unit("cba_65", label, None, "value", rules) == ("piece", "correction", "values are items")
    assert resolve_unit("cba_65", "Premiums thousand, AMD", None, "value", rules)[:2] == ("thousand_amd", "label")
    assert resolve_unit("cba_65", "Other items", None, "value", rules)[:2] == ("million_usd", "cross_check")


def test_amounts_flag_only_a_shifted_decimal_point():
    assert tenfold_jump_status([76738.0, 804966.0, 83803.0]) == [None, "implausible_spike", None]
    assert tenfold_jump_status([11924.0, 1240.0, 13015.0]) == [None, "implausible_spike", None]
    assert tenfold_jump_status([28939.0, 798.0, 6068.0]) == [None, None, None]      # neighbours disagree: a volatile flow
    assert tenfold_jump_status([50.0, 500.0, 52.0]) == [None, None, None]           # too small to tell
    assert tenfold_jump_status([1000.0, 4000.0, 1050.0]) == [None, None, None]      # a large but not tenfold swing


def test_a_tenfold_drop_in_the_same_month_every_year_is_seasonal():
    periods, values = [], []
    for year in range(2019, 2024):
        for month in (9, 10, 11, 12):
            periods.append(date(year, month, 28)); values.append(7000.0 if month == 12 else 65000.0)
    periods.append(date(2024, 1, 31)); values.append(66000.0)
    assert tenfold_jump_status(values, periods) == [None] * len(values)
    assert tenfold_jump_status(values)[3] == "implausible_spike"   # without dates the pattern cannot be told
