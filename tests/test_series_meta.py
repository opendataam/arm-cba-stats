"""Units, identifiers, edge zeros and scale breaks of generic series."""

from datetime import date

import pytest

from arm_cba_stats import series_meta
from arm_cba_stats.series_meta import (
    apply_scale_breaks,
    edge_zero_status,
    exchange_unit,
    normalize,
    parse_unit,
    series_id,
    table_semantics,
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
