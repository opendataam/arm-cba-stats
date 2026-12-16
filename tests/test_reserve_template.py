"""IMF reserve template (sections 223 and 36) and the international reserves table (102)."""

from datetime import date

import duckdb
import pytest

from arm_cba_stats.reserve_template import (
    check_wording,
    key_of,
    label_text,
    outline,
    read_sheet,
    read_template,
    row_path,
)
from arm_cba_stats.workbook_series import Grid, Layout, PeriodParser, Table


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


TABLE = Table(key="reserve_template", section=223, en_file="r26_en.xls", hy_file="r26_hy.xls", sheet=1,
              layout="template", frequency="monthly", measure="value", unit="million_usd",
              unit_text=r"in millions of us dollars", en=Layout(first=1, label_col=2), hy=Layout(first=1, label_col=1),
              more_files=(("r13_en.xls", "r13_hy.xls"), ("copy_en.xls", "copy_hy.xls")))


def english(date_cell=46326, scale=1):
    return [
        [None, "International Reserves and Foreign Currency Liquidity"],
        [None, "(monthly, in millions of US dollars)"],
        [None, "I. Official reserve assets and other foreign currency assets"],
        [None, None, date_cell],
        [None, "A. Official reserve assets 1), 2)", None, 10 * scale],
        [None, "(1) Foreign currency reserves", None, 9 * scale],
        [None, "(a) Securities", None, 5 * scale],
        [None, "of which: issuer headquartered in RA", None, 0],
        [None, "(5) other reserve assets", None, 1 * scale],
        [None, "—financial derivatives", None, 1 * scale],
        [None, "II. Predetermined short-term net drains 3)"],
        [None, "  ", None, None, "Maturity breakdown (residual maturity)"],
        [None, "  ", None, "Total", "Up to 1 month", "More than 1 and up to 3 months"],
        [None, "1. Foreign currency loans", None, -3 * scale, -2 * scale, -1 * scale],
        [None, "—outflows (-)", "Principal", -2 * scale, -1 * scale, -1 * scale],
        [None, None, "Interest", -1 * scale, -1 * scale, 0],
        [None, "Footnotes:"],
    ]


def armenian(month="Հոկտեմբեր 2026", scale=1):
    return [
        ["Միջազգային պահուստներ"],
        ["(ամսական, մլն ԱՄՆ դոլար)"],
        ["I. Պաշտոնական պահուստային ակտիվներ"],
        [None, None, month],
        ["I.Պաշտոնական պահուստային ակտիվներ", None, None, None, 10 * scale],
        ["1. Արտաքին պահուստային ակտիվներ", None, None, None, 9 * scale],
        ["1.1. Արժեթղթեր", None, None, None, 5 * scale],
        ["որոնցից: ՀՀ-ում գլխամասով", None, None, None, 0],
        ["5. Այլ պահուստային ակտիվներ", None, None, None, 1 * scale],
        ["—ֆինանսական ածանցյալներ", None, None, None, 1 * scale],
        ["II. Արտարժույթային ակտիվներով նախատեսված զուտ արտահոսքեր"],
        [None, None, None, "Տարանջատում ըստ ժամկետայնության"],
        [None, None, "Ընդամենը", "Մինչև 1 ամիս", "1 ամսից ավելի և մինչև 3 ամիս"],
        ["1. Արտարժույթով վարկեր", None, -3 * scale, -2 * scale, -1 * scale],
        ["—արտահոսք (-)", "Հիմնական գումար", -2 * scale, -1 * scale, -1 * scale],
        [None, "Տոկոսավճար", -1 * scale, -1 * scale, 0],
        ["Մեկնաբանություններ"],
    ]


def test_footnote_marks_are_removed_from_labels():
    assert label_text("A. Official reserve assets 1), 2), 3)") == "A. Official reserve assets"
    assert label_text("A. Official reserve assets *, **,") == "A. Official reserve assets"
    assert label_text("(b) Other contingent liabilities9)") == "(b) Other contingent liabilities"
    assert label_text("(c) pledged assets 14") == "(c) pledged assets"
    assert label_text("(4) +10 % (depreciation of 10%)") == "(4) +10 % (depreciation of 10%)"
    assert label_text("(2) IMF reserve position") == "(2) IMF reserve position"


def test_mon_yy_periods_with_a_footnote_mark():
    assert PeriodParser("monthly")("Dec-11 2", None) == date(2011, 12, 31)
    assert PeriodParser("monthly")("Apr-26 **", None) == date(2026, 4, 30)


def test_outline_paths_follow_the_imf_numbering_and_continuation_rows():
    sheet = read_sheet(Grid(cells_of(english())), 2, "31.10.26", {"original_filename": "en.xls"}, TABLE)
    assert sheet.period == date(2026, 10, 31)
    paths = outline(sheet.rows)
    labels = {sheet.rows[index].row: " / ".join(row_path(sheet.rows, path)) for index, path in enumerate(paths)}
    assert labels[8] == ("I. Official reserve assets and other foreign currency assets / A. Official reserve assets / "
                         "(1) Foreign currency reserves / (a) Securities / of which: issuer headquartered in RA")
    assert labels[10].endswith("A. Official reserve assets / (5) other reserve assets / —financial derivatives")
    assert labels[16] == ("II. Predetermined short-term net drains / 1. Foreign currency loans / —outflows (-) / "
                          "Interest")
    interest = next(row for row in sheet.rows if row.row == 16)
    assert sheet.headers[interest.section][5] == ["Maturity breakdown (residual maturity)", "Up to 1 month"]


def test_a_sheet_without_a_date_is_dated_by_its_name():
    rows = english(date_cell=None)
    sheet = read_sheet(Grid(cells_of(rows)), 2, "09.03", {"original_filename": "en.xls"}, TABLE)
    assert sheet.period == date(2003, 9, 30)


def test_keys_use_outline_codes_and_the_innermost_header():
    assert key_of(["I. Official reserve assets (approximate market value)", "A. Official reserve assets"],
                  ["Maturity breakdown (residual maturity, where applicable)", "Up to 1 month"]) == (
        "I.", "A.", "up to 1 month")
    assert key_of(["II. Drains", "—outflows (-)", "Principal"], []) == ("II.", "—outflows (-)", "principal")


def test_a_reassigned_number_fails_the_template():
    wordings = {}
    check_wording(wordings, ["I. Official reserve assets", "(2) IMF reserve position"])
    check_wording(wordings, ["I. Official reserve assets", "(2) IMF reserve position (approximate)"])
    with pytest.raises(ValueError, match="reads"):
        check_wording(wordings, ["I. Official reserve assets", "(2) SDRs"])


def connection_with(workbooks: dict) -> duckdb.DuckDBPyConnection:
    connection = duckdb.connect()
    connection.execute("CREATE TABLE meta_sheet (file_id VARCHAR, sheet_index INTEGER, sheet_name VARCHAR)")
    connection.execute("CREATE TABLE raw_xlsx_cell (file_id VARCHAR, sheet_index INTEGER, row_num INTEGER, "
                       "col_num INTEGER, cell_type VARCHAR, value_text VARCHAR, value_number DOUBLE)")
    for file_id, sheets in workbooks.items():
        for index, (name, rows) in enumerate(sheets, 1):
            connection.execute("INSERT INTO meta_sheet VALUES (?, ?, ?)", [file_id, index, name])
            for row, col, kind, text, value in cells_of(rows):
                connection.execute("INSERT INTO raw_xlsx_cell VALUES (?, ?, ?, ?, ?, ?, ?)",
                                   [file_id, index, row, col, kind, text, value])
    return connection


def test_template_series_join_years_languages_copies_and_armenian_only_months():
    workbooks = {
        "r26_en.xls": [("31.10.26", english())],
        "r26_hy.xls": [("31.10.26", armenian())],
        "r13_en.xls": [("Sheet1", [[None, "International Reserves"]])],  # holds no month of 2013
        "r13_hy.xls": [("09.2013", armenian("Սեպտեմբեր 2013", scale=2))],
        "copy_en.xls": [("31.10.26 ", english())],
        "copy_hy.xls": [("31.10.26", armenian())],
    }
    files = {(name[-6:-4], name): {"file_id": name, "original_filename": name, "lang": name[-6:-4], "format": "xls"}
             for name in workbooks}
    connection = connection_with(workbooks)
    series, aligned = read_template(connection, TABLE, files)
    assert len(series) == 15 and all(aligned)
    by_label = {item.label: index for index, item in enumerate(series)}
    index = by_label["II. Predetermined short-term net drains / 1. Foreign currency loans / —outflows (-) / Interest / "
                     "Maturity breakdown (residual maturity) / Up to 1 month"]
    interest = series[index]
    october, september = date(2026, 10, 31), date(2013, 9, 30)
    assert {period: value for period, (value, _, _) in interest.values.items()} == {october: -1, september: -2}
    assert interest.files[september]["lang"] == "hy"  # only the Armenian archive holds 2013
    assert [file["file_id"] for file, *_ in interest.extra[october]] == ["copy_en.xls"]
    hy = aligned[index]
    assert hy.path == ["II. Արտարժույթային ակտիվներով նախատեսված զուտ արտահոսքեր", "1. Արտարժույթով վարկեր",
                       "—արտահոսք (-)", "Տոկոսավճար", "Տարանջատում ըստ ժամկետայնության", "Մինչև 1 ամիս"]
    assert list(hy.values) == [october] and [file["file_id"] for file, *_ in hy.extra[october]] == ["copy_hy.xls"]


def test_an_english_sheet_without_the_unit_fails_the_template():
    rows = english()
    rows[1] = [None, "(monthly, in thousands of US dollars)"]
    connection = connection_with({"r26_en.xls": [("31.10.26", rows)]})
    files = {("en", "r26_en.xls"): {"file_id": "r26_en.xls", "original_filename": "r26_en.xls", "lang": "en",
                                    "format": "xls"}}
    table = Table(**{**TABLE.__dict__, "more_files": ()})
    with pytest.raises(ValueError, match="does not state"):
        read_template(connection, table, files)
