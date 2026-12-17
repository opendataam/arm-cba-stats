"""Known source errors, columns repeating the previous period and series published by two sections."""

from datetime import date

import duckdb
import pytest

from arm_cba_stats import config, consistency
from arm_cba_stats.consistency import apply_source_errors, find_repeated_periods, load_source_errors, match_series

MONTHS = [date(2020 + (month - 1) // 12, (month - 1) % 12 + 1, 28) for month in range(1, 25)]


def rule(**fields) -> dict:
    base = {"dataset_id": "cba_1", "table_key": "", "label_regex": "", "period_from": MONTHS[5], "period_to": MONTHS[5],
            "error_kind": "repeats_previous_period", "evidence": "synthetic"}
    return base | fields


def series_with(values: list[float], series_id: str = "s", label: str = "Money", status: dict | None = None):
    series = [{"series_id": series_id, "dataset_id": "cba_1", "table_key": "t", "label_en": label}]
    observations = [{"observation_id": f"{series_id}_{index}", "series_id": series_id, "period_date": MONTHS[index],
                     "value": value, "value_status": (status or {}).get(index, "reported")}
                    for index, value in enumerate(values)]
    return series, observations


def test_a_repeated_period_is_flagged_only_while_it_equals_the_previous_period():
    series, observations = series_with([1.5, 2.5, 3.5, 4.5, 5.5, 5.5, 6.5, 6.5])
    records = apply_source_errors(series, observations, [rule(period_to=MONTHS[6])])
    # the copied June value is flagged; August repeats July as well but lies outside the documented period
    assert [record["observation_id"] for record in records] == ["s_5"]
    assert [observation["value_status"] for observation in observations] == ["reported"] * 5 + ["source_error"] + \
        ["reported"] * 2
    assert records[0]["error_kind"] == "repeats_previous_period" and records[0]["evidence"] == "synthetic"


def test_a_corrected_repeat_fails_the_build():
    # CBA has replaced the copied value: the rule no longer flags anything and must be removed
    series, observations = series_with([1.5, 2.5, 3.5, 4.5, 5.5, 5.75])
    with pytest.raises(ValueError, match="flags no value"):
        apply_source_errors(series, observations, [rule()])


def test_repeated_zeros_and_edge_zeros_are_not_source_errors():
    series, observations = series_with([1.5, 2.5, 3.5, 4.5, 0.0, 0.0, 0.0], status={4: "trailing_zero", 5: "trailing_zero",
                                                                                    6: "trailing_zero"})
    with pytest.raises(ValueError, match="flags no value"):
        apply_source_errors(series, observations, [rule(period_to=MONTHS[6])])


def test_a_wrong_value_is_flagged_in_every_matched_period():
    series, observations = series_with([1.5, 2.5, 30.5, 40.5, 5.5], label="Time deposits in drams mln, AMD")
    other, other_observations = series_with([1.5, 2.5, 3.5, 4.5, 5.5], series_id="o", label="Currency mln, AMD")
    records = apply_source_errors(series + other, observations + other_observations,
                                  [rule(label_regex="^time deposits", period_from=MONTHS[2], period_to=MONTHS[3],
                                        error_kind="wrong_value")])
    assert [record["observation_id"] for record in records] == ["s_2", "s_3"]
    assert all(observation["value_status"] == "reported" for observation in other_observations)


def language_sources(observations: list[dict], armenian: dict[int, float]) -> list[dict]:
    sources = []
    for index, observation in enumerate(observations):
        sources.append({"observation_id": observation["observation_id"], "lang": "en",
                        "source_value": observation["value"], "value_difference": 0.0})
        hy = armenian.get(index, observation["value"])
        sources.append({"observation_id": observation["observation_id"], "lang": "hy", "source_value": hy,
                        "value_difference": hy - observation["value"]})
    return sources


def test_the_armenian_value_is_taken_where_only_the_english_version_is_wrong():
    series, observations = series_with([1.5, 2.5, 3.5, 4.5, 5.5, 6.5])
    sources = language_sources(observations, {5: 9.25})
    records = apply_source_errors(series, observations, [rule(error_kind="wrong_in_english")], sources)
    assert [record["observation_id"] for record in records] == ["s_5"]
    assert observations[5]["value"] == 9.25 and observations[5]["value_status"] == "reported"
    english, armenian = [source for source in sources if source["observation_id"] == "s_5"]
    assert english["value_difference"] == 6.5 - 9.25 and armenian["value_difference"] == 0.0


def test_a_wrong_english_value_corrected_by_cba_fails_the_build():
    # both language versions agree again: the rule changes nothing and must be removed
    series, observations = series_with([1.5, 2.5, 3.5, 4.5, 5.5, 6.5])
    with pytest.raises(ValueError, match="flags no value"):
        apply_source_errors(series, observations, [rule(error_kind="wrong_in_english")],
                            language_sources(observations, {}))


def test_source_error_rules_need_a_kind_and_evidence(tmp_path):
    path = tmp_path / "source_errors.csv"
    path.write_text("dataset_id,table_key,label_regex,period_from,period_to,error_kind,evidence\n"
                    "cba_1,,,2020-06-28,,repeats_previous_period,copied column\n", encoding="utf-8")
    loaded, = load_source_errors(path)
    assert loaded["period_from"] == loaded["period_to"] == MONTHS[5]
    path.write_text("dataset_id,table_key,label_regex,period_from,period_to,error_kind,evidence\n"
                    "cba_1,,,2020-06-28,,copied,copied column\n", encoding="utf-8")
    with pytest.raises(ValueError, match="error_kind"):
        load_source_errors(path)


def test_documented_source_errors_load():
    rules = load_source_errors()
    assert rules and consistency.SOURCE_ERRORS_PATH.parent == config.DATA_DIR / "metadata"
    assert {loaded["error_kind"] for loaded in rules} == consistency.ERROR_KINDS


@pytest.fixture
def database():
    connection = duckdb.connect()
    connection.execute((config.SQL_DIR / "schema.sql").read_text(encoding="utf-8"))
    yield connection
    connection.close()


def add_series(connection, series_id: str, dataset_id: str, values: list[float], statuses: dict | None = None,
               table_key: str = "t", scale_factor: float = 1.0) -> None:
    connection.execute("""INSERT INTO dim_series (series_id, dataset_id, source_kind, source_file_id, table_key, table_index,
                                                  row_index, frequency, measure_code)
                          VALUES (?, ?, 'json', ?, ?, 0, 0, 'monthly', 'value')""", [series_id, dataset_id, series_id, table_key])
    for index, value in enumerate(values):
        connection.execute("INSERT INTO observation (observation_id, series_id, period_label, period_date, value, value_status, "
                           "scale_factor) VALUES (?, ?, ?, ?, ?, ?, ?)",
                           [f"{series_id}_{index}", series_id, MONTHS[index].isoformat(), MONTHS[index], value,
                            (statuses or {}).get(index, "reported"), scale_factor])


def changing(start: float, step: float = 1.37, count: int = 12) -> list[float]:
    return [round(start + step * index, 2) for index in range(count)]


def test_a_column_copied_from_the_previous_period_is_found(database):
    copied = [changing(100.11 * number) for number in range(1, 5)]
    for values in copied[:3]:  # three of four series repeat May in June
        values[5] = values[4]
    for number, values in enumerate(copied):
        add_series(database, f"s{number}", "cba_1", values, statuses={5: "source_error"} if number == 0 else None)
    add_series(database, "rate", "cba_1", [12.25] * 12)  # a policy rate that seldom changes is not compared
    assert find_repeated_periods(database) == 1
    row = database.execute("SELECT period_date, series_compared, series_repeated, series_documented FROM repeated_period").fetchone()
    assert row == (MONTHS[5], 4, 3, 1)


def test_round_values_and_isolated_repeats_are_not_a_copied_column(database):
    rounded = [[1000.0 * (number + index) for index in range(12)] for number in range(1, 5)]
    for values in rounded:
        values[5] = values[4]  # round thousands repeat by chance
    single = [changing(100.11 * number) for number in range(1, 5)]
    single[0][5] = single[0][4]  # one series of four repeats: too few
    for number, values in enumerate(rounded + single):
        add_series(database, f"s{number}", "cba_1", values)
    assert find_repeated_periods(database) == 0


def test_series_of_two_sections_are_paired_and_their_differences_kept(database):
    values = changing(1234.5678, step=17.31, count=14)
    rounded = [round(value, 2) for value in values]
    rounded[7] += 2.5  # a revision published in one section only
    add_series(database, "a", "cba_1", values)
    add_series(database, "b", "cba_2", rounded)
    add_series(database, "c", "cba_3", [value / 1000 for value in rounded], scale_factor=1000.0)  # another scale
    add_series(database, "same_section", "cba_1", values, table_key="other")  # not compared within a section
    assert match_series(database) == 5
    pairs = database.execute("SELECT series_id, other_series_id, periods_compared, periods_equal FROM series_match "
                             "WHERE 'same_section' NOT IN (series_id, other_series_id) ORDER BY ALL").fetchall()
    assert pairs == [("a", "b", 14, 13), ("a", "c", 14, 13), ("b", "c", 14, 14)]
    assert database.execute("SELECT count(*) FROM series_match WHERE 'a' IN (series_id, other_series_id) "
                            "AND 'same_section' IN (series_id, other_series_id)").fetchone() == (0,)


def test_series_that_agree_in_too_few_periods_are_not_paired(database):
    values = changing(1234.5678, step=17.31, count=14)
    other = [value + (0 if index < 10 else 5.0) for index, value in enumerate(values)]  # agree in 10 of 14 periods
    add_series(database, "a", "cba_1", values)
    add_series(database, "b", "cba_2", other)
    assert match_series(database) == 0


def test_values_agree_within_the_last_decimal_place_of_the_less_precise_value(database):
    rows = database.execute("""SELECT values_agree(121042.37, 121042.36, 2), values_agree(197.07, 197.37, 2),
                                      values_agree(185202.0, 185201.6, decimal_places(185202.0)),
                                      values_agree(3.39732835646758, 3.39732682815557, 6),
                                      decimal_places(1.9737215407425), decimal_places(0.2045)""").fetchone()
    assert rows == (True, False, True, True, 6, 4)
