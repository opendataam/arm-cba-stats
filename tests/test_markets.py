"""Operation-level market workbooks (sections 286, 290, 292)."""

from datetime import date

import duckdb
import pytest

from arm_cba_stats.markets import Market, category, daily_differences, parse_market

MARKET = Market(
    name="test_loans", section=1, en_file="en.xls", hy_file="hy.xls", canonical="en", first=2,
    columns={"operation_date": 1, "currency": 2, "counterparty_1": 3, "amount": 4, "rate_weighted_average": 5,
             "deals": 6},
    headers={"en": {(1, 1): "date", (1, 4): "volume"}, "hy": {(1, 1): "ամսաթիվ"}})


def connection_with(workbooks: dict) -> duckdb.DuckDBPyConnection:
    connection = duckdb.connect()
    connection.execute("CREATE TABLE raw_xlsx_cell (file_id VARCHAR, sheet_index INTEGER, row_num INTEGER, "
                       "col_num INTEGER, value_text VARCHAR, value_number DOUBLE)")
    for file_id, rows in workbooks.items():
        for row_number, row in enumerate(rows, 1):
            for col_number, value in enumerate(row, 1):
                if value is not None:
                    text, number = (value, None) if isinstance(value, str) else (None, float(value))
                    connection.execute("INSERT INTO raw_xlsx_cell VALUES (?, 1, ?, ?, ?, ?)",
                                       [file_id, row_number, col_number, text, number])
    return connection


FILES = {("en", "en.xls"): {"file_id": "en", "original_filename": "en.xls"},
         ("hy", "hy.xls"): {"file_id": "hy", "original_filename": "hy.xls"}}


def test_categories_translate_both_languages_and_known_typos():
    assert category("Non Resodent") == ("Non Resident", "нерезидент")
    assert category("ոչ ռեզիդենտ") == ("Non Resident", "нерезидент")
    assert category("ԱՅԼ") == ("Other", "прочие")
    assert category(None) == (None, None)
    with pytest.raises(ValueError, match="Unknown counterparty"):
        category("Central bank")


def test_operations_are_matched_across_languages_and_rates_kept_in_percent():
    connection = connection_with({
        "en": [["Date", None, None, "Volume"], [45660, "AMD", "Bank", 1e9, 0.0715, 1],
               [45660, "USD", "Other", 2e6, 0.04, 1]],
        "hy": [["Ամսաթիվ"], [45660, "AMD", "Բանկ", 1e9, 0.0715, 1], [45660, "USD", "ԱՅԼ", 2e6, 0.041, 1]],
    })
    records, status = parse_market(connection, MARKET, FILES)
    assert (status["operations"], status["matched"], status["unmatched_other"]) == (2, 2, 0)
    amd = next(record for record in records if record["currency"] == "AMD")
    assert amd["operation_date"] == date(2025, 1, 3)
    assert amd["rate_weighted_average"] == pytest.approx(7.15)
    assert (amd["counterparty_1"], amd["counterparty_1_hy"], amd["counterparty_1_ru"]) == ("Bank", "Բանկ", "банк")
    usd = next(record for record in records if record["currency"] == "USD")
    assert usd["rate_difference"] == pytest.approx(0.1)


def test_a_changed_header_fails_visibly():
    connection = connection_with({"en": [["Date", None, None, "Amount"], [45660, "AMD", "Bank", 1e9, 0.07, 1]]})
    with pytest.raises(ValueError, match="does not start with 'volume'"):
        parse_market(connection, MARKET, FILES)


def test_daily_totals_tolerate_split_rows_but_not_different_amounts():
    day = date(2026, 1, 5)
    merged = [{"operation_date": day, "currency": "USD", "nominal_value": 2.36e6, "amount_amd": 9.6e8, "deals": 3}]
    split = [{"operation_date": day, "currency": "USD", "nominal_value": 2.06e6, "amount_amd": 8.4e8, "deals": 2},
             {"operation_date": day, "currency": "USD", "nominal_value": 0.3e6, "amount_amd": 1.2e8, "deals": 1}]
    assert daily_differences(split, merged) == 0
    assert daily_differences(split[:1], merged) == 1
    earlier = [{"operation_date": date(2025, 1, 3), "currency": "AMD", "nominal_value": 1.0, "deals": 1}]
    assert daily_differences(split + earlier, merged) == 0  # outside the other language's date range
