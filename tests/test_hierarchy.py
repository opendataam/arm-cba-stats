"""Additive hierarchy inferred from the values of a table."""

import random
from datetime import date

from arm_cba_stats.hierarchy import infer_hierarchy, is_memo

UNITS = {"million_usd": {"value_kind": "monetary_amount"}, "percent": {"value_kind": "percentage"}}
PERIODS = [date(2020 + index // 4, index % 4 * 3 + 3, 28) for index in range(12)]


def build(rows, dataset_id="cba_1", unit="million_usd", periods=PERIODS):
    """rows: (key, label, values or callable(previous values) -> values). Returns series and observations."""
    series, observations = [], []
    for index, (key, label, values) in enumerate(rows, 1):
        series.append({"series_id": key, "dataset_id": dataset_id, "table_key": "export/value_quarter",
                       "frequency": "quarterly", "unit_code": unit, "measure_code": "value", "table_index": 1,
                       "row_index": index, "label_en": label, "source_kind": "json_export"})
        for period_date, value in zip(periods, values, strict=True):
            observations.append({"series_id": key, "period_date": period_date, "period_label": period_date.isoformat(),
                                 "value": value, "value_status": "reported", "scale_factor": 1.0})
    return series, observations


def random_values(seed):
    generator = random.Random(seed)
    return [round(generator.uniform(10, 500), 3) for _ in PERIODS]


def add(*columns):
    return [round(sum(values), 3) for values in zip(*columns, strict=True)]


def parents(series, observations):
    result, breakdowns = infer_hierarchy(series, observations, UNITS)
    return {key: (fields["parent_series_id"], fields["hierarchy_breakdown"], fields["hierarchy_sign"])
            for key, fields in result.items()}, result, breakdowns


def test_aggregate_before_its_components_nested():
    a1, a2, b = random_values(1), random_values(2), random_values(3)
    a = add(a1, a2)
    total = add(a, b)
    links, result, breakdowns = parents(*build([("t", "Total, USD", total), ("a", "A, USD", a), ("a1", "A1, USD", a1),
                                                ("a2", "A2, USD", a2), ("b", "B, USD", b)]))
    assert links["a1"][0] == "a" and links["a2"][0] == "a"
    assert links["a"][0] == "t" and links["b"][0] == "t"
    assert links["t"][0] is None
    assert result["a1"]["hierarchy_level"] == 2 and result["t"]["is_aggregate"]
    assert {(record["parent_series_id"], record["periods_matched"], record["periods_checked"])
            for record in breakdowns} == {("a", 12, 12), ("t", 12, 12)}


def test_aggregate_after_its_components():
    x, y = random_values(4), random_values(5)
    links, _, _ = parents(*build([("x", "Yerevan, sector 1", x), ("y", "Yerevan, sector 2", y),
                                  ("t", "Total, Yerevan", add(x, y))]))
    assert links["x"][0] == "t" and links["y"][0] == "t"


def test_net_row_equal_to_a_difference_takes_a_subtracted_component():
    exports, imports = random_values(6), random_values(7)
    net = [round(e - i, 3) for e, i in zip(exports, imports, strict=True)]
    links, _, _ = parents(*build([("n", "Net exports", net), ("e", "Exports", exports), ("i", "Imports", imports)]))
    assert links["e"] == ("n", 1, 1)
    assert links["i"] == ("n", 1, -1)


def test_a_mostly_zero_component_is_subtracted_when_its_periods_show_it():
    # Securities issued by the CBA (-) are published as positive amounts and subtracted from net domestic assets;
    # they are zero in most periods, where the sum holds with either sign.
    periods = [date(2000 + index // 12, index % 12 + 1, 28) for index in range(25)]
    generator = random.Random(30)
    claims, banks, other = ([round(generator.uniform(10, 500), 3) for _ in periods] for _ in range(3))
    securities = [round(generator.uniform(50, 90), 3) if index in (5, 6, 7, 8) else 0.0 for index in range(25)]
    total = [round(c + b - s + o, 3) for c, b, s, o in zip(claims, banks, securities, other, strict=True)]
    links, _, breakdowns = parents(*build([("t", "Net domestic assets", total), ("c", "Claims on government", claims),
                                           ("b", "Claims on banks", banks), ("s", "Securities issued (-)", securities),
                                           ("o", "Other items", other)], periods=periods))
    assert links["s"] == ("t", 1, -1) and links["c"] == ("t", 1, 1)
    record, = breakdowns
    assert (record["periods_checked"], record["periods_matched"]) == (25, 25)


def test_a_sign_is_not_changed_for_a_few_periods():
    # a component that is not zero in only two periods does not show its sign reliably
    periods = [date(2000 + index // 12, index % 12 + 1, 28) for index in range(25)]
    generator = random.Random(31)
    a, b = ([round(generator.uniform(10, 500), 3) for _ in periods] for _ in range(2))
    c = [round(generator.uniform(50, 90), 3) if index in (5, 6) else 0.0 for index in range(25)]
    total = [round(x + y - z, 3) for x, y, z in zip(a, b, c, strict=True)]
    links, _, breakdowns = parents(*build([("t", "Total", total), ("a", "A", a), ("c", "C", c), ("b", "B", b)],
                                          periods=periods))
    assert links["c"] == ("t", 1, 1)
    record, = breakdowns
    assert (record["periods_checked"], record["periods_matched"]) == (25, 23)


def test_alternative_breakdown_of_the_same_total():
    passenger, freight = random_values(8), random_values(9)
    total = add(passenger, freight)
    sea = [round(value * 0.25, 3) for value in total]
    air = [round(t - s, 3) for t, s in zip(total, sea, strict=True)]
    links, _, breakdowns = parents(*build([("t", "Transport", total), ("p", "Passenger", passenger),
                                           ("f", "Freight", freight), ("s", "Sea", sea), ("a", "Air", air)]))
    assert links["p"][:2] == ("t", 1) and links["f"][:2] == ("t", 1)
    assert links["s"][:2] == ("t", 2) and links["a"][:2] == ("t", 2)
    assert len([record for record in breakdowns if record["parent_series_id"] == "t"]) == 2


def test_memorandum_rows_are_not_components():
    a, b = random_values(10), random_values(11)
    links, _, _ = parents(*build([("t", "Investment income", add(a, b)), ("a", "Direct investment", a),
                                  ("m", "Memorandum: Interest before FISIM", random_values(12)),
                                  ("b", "Portfolio investment", b)]))
    assert links["a"][0] == "t" and links["b"][0] == "t"
    assert links["m"][0] is None
    assert is_memo("Australia / of which non-commercial / Inflow")


def test_memorandum_rows_are_not_aggregates_even_when_they_add_up():
    current, capital = random_values(13), random_values(14)
    links, result, _ = parents(*build([("c", "Current account", current), ("k", "Capital account", capital),
                                       ("n", "Net lending (+) / net borrowing (-)", add(current, capital))]))
    assert links["c"][0] is None and links["k"][0] is None
    assert not result["n"]["is_aggregate"]


def test_rows_of_an_incomplete_breakdown_between_components_are_skipped():
    a, b, c = random_values(50), random_values(51), random_values(52)
    part_of_b = [round(value * 0.4, 3) for value in b]  # one of several sub-items of B, which do not add up
    links, _, _ = parents(*build([("s", "Services", add(a, b, c)), ("a", "Transport", a), ("b", "Insurance", b),
                                  ("b1", "Direct insurance", part_of_b), ("c", "Travel", c)]))
    assert {links[key][0] for key in ("a", "b", "c")} == {"s"}
    assert links["b1"][0] is None


def test_all_zero_rows_follow_their_labels():
    a, b = random_values(16), random_values(17)
    zero = [0.0] * len(PERIODS)
    links, _, _ = parents(*build([("t", "Loans, Central bank, USD", add(a, b)),
                                  ("z", "Loans, Central bank, Credit and loans with the IMF, USD", zero),
                                  ("a", "Loans, Central bank, Short-term, USD", a),
                                  ("b", "Loans, Central bank, Long-term, USD", b)]))
    assert links["z"][0] == "t" and links["a"][0] == "t" and links["b"][0] == "t"


def test_sums_that_hold_in_too_few_periods_are_rejected():
    a, b = random_values(18), random_values(19)
    total = add(a, b)
    broken = [value + (50 if index % 3 == 0 else 0) for index, value in enumerate(total)]  # 4 of 12 periods off
    links, _, _ = parents(*build([("t", "Total", broken), ("a", "A", a), ("b", "B", b)]))
    assert links["a"][0] is None and links["b"][0] is None


def test_source_inconsistencies_below_the_threshold_are_kept_as_evidence():
    a, b = random_values(20), random_values(21)
    total = add(a, b)
    total[5] += 3.0  # one of twelve periods does not add up
    _, _, breakdowns = parents(*build([("t", "Total", total), ("a", "A", a), ("b", "B", b)]))
    record, = breakdowns
    assert (record["periods_checked"], record["periods_matched"]) == (12, 11)
    assert record["max_abs_difference"] == 3.0


def test_rounded_components_are_accepted_within_their_rounding():
    a, b, c = random_values(22), random_values(23), random_values(24)
    exact = add(a, b, c)
    rounded = [[round(value, 1) for value in column] for column in (exact, a, b, c)]
    links, _, _ = parents(*build([("t", "Total", rounded[0]), ("a", "A", rounded[1]), ("b", "B", rounded[2]),
                                  ("c", "C", rounded[3])]))
    assert {links[key][0] for key in "abc"} == {"t"}


def test_months_stored_in_whole_units_get_the_tolerance_of_units():
    # Statistical overview editions store the same table in whole units or with decimals: a series that usually has
    # decimals has whole months, whose rounding the sum must allow.
    a, b, c = random_values(25), random_values(26), random_values(27)
    whole_months = (0, 3, 6, 9)
    for month in whole_months:  # three components of x.4 each: rounded, they sum to one less than the rounded total
        for column in (a, b, c):
            column[month] = round(column[month]) + 0.4
    columns = [add(a, b, c), a, b, c]
    for month in whole_months:
        for column in columns:
            column[month] = float(round(column[month]))
    assert all(columns[0][month] - columns[1][month] - columns[2][month] - columns[3][month] == 1
               for month in whole_months)
    links, _, breakdowns = parents(*build([("t", "Total", columns[0]), ("a", "A", columns[1]),
                                           ("b", "B", columns[2]), ("c", "C", columns[3])]))
    assert {links[key][0] for key in "abc"} == {"t"}
    record, = breakdowns
    assert (record["periods_checked"], record["periods_matched"]) == (12, 12)


def test_non_additive_units_have_no_hierarchy():
    a, b = random_values(25), random_values(26)
    links, _, breakdowns = parents(*build([("t", "Rate", add(a, b)), ("a", "A", a), ("b", "B", b)], unit="percent"))
    assert breakdowns == [] and all(link[0] is None for link in links.values())


def test_balance_of_payments_entries_form_separate_trees():
    goods = {entry: random_values(30 + index) for index, entry in enumerate(("Credit", "Debit"))}
    services = {entry: random_values(40 + index) for index, entry in enumerate(("Credit", "Debit"))}
    rows = []
    for name, values in (("Goods and sevices", {entry: add(goods[entry], services[entry]) for entry in goods}),
                         ("Goods", goods), ("Services", services)):
        net = [round(c - d, 3) for c, d in zip(values["Credit"], values["Debit"], strict=True)]
        rows += [(f"{name}-net", f"{name}, Net, USD", net), (f"{name}-credit", f"{name}, Credit, USD", values["Credit"]),
                 (f"{name}-debit", f"{name}, Debit, USD", values["Debit"])]
    links, _, _ = parents(*build(rows, dataset_id="cba_273"))
    for entry in ("net", "credit", "debit"):
        assert links[f"Goods-{entry}"][0] == f"Goods and sevices-{entry}"
        assert links[f"Services-{entry}"][0] == f"Goods and sevices-{entry}"
