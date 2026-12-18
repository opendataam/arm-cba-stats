"""Statistical overview editions published only as PDF, read against the sheet of a workbook edition (section 261)."""

from datetime import date

import duckdb
import pytest

from arm_cba_stats.bulletin import BulletinTable, columns_items, cross_section_items, daily_items, rows_items
from arm_cba_stats.bulletin_pdf import (
    FOOTER,
    Line,
    columns_grid,
    cross_section_grid,
    daily_grid,
    detached_signs,
    key,
    layout_line,
    overprinted,
    pdf_edition,
    rounding,
    rows_grid,
    take_values,
)
from arm_cba_stats.workbook_series import Grid


def grid_of(rows: list[list]) -> Grid:
    cells = []
    for row_number, row in enumerate(rows, 1):
        for col_number, value in enumerate(row, 1):
            if isinstance(value, str):
                cells.append((row_number, col_number, "s", value, None))
            elif value is not None:
                cells.append((row_number, col_number, "n", None, float(value)))
    return Grid(cells)


def lines(*texts: str) -> list[Line]:
    return [Line(7, text) for text in texts]


def table(layout: str = "columns") -> BulletinTable:
    return BulletinTable("statistical_overview/test", "8.2", layout, "million_amd")


def values(items) -> dict:
    return {(item.path[-1], period): value for item in items for period, (value, _, _) in item.values.items()}


def test_labels_are_compared_without_spaces_footnote_marks_and_ligatures():
    assert key("Շահույթ / վնաս2") == key("Շահույթ / վնաս") == "շահույթվնաս"
    assert key("հազար ﬕավոր") == key("հազար միավոր")
    assert FOOTER.match("ՀՈՒԼԻՍ 2025 17") and FOOTER.match("62") and not FOOTER.match("Հունվար 9681")


def tokens(text: str) -> list[str]:
    return Line(1, text).tokens


def test_the_last_tokens_of_a_line_fill_the_value_columns_and_footnote_marks_stay_in_the_label():
    assert take_values(tokens("Այլ ծախսեր 3 118237 132906 14669"), ["value"] * 3) == (
        ["Այլ", "ծախսեր", "3"], ["118237", "132906", "14669"])
    assert take_values(tokens("Եվրո - 409.05"), ["value", "value"]) == (["Եվրո"], [None, "409.05"])
    # A fixed text of the template, such as the limit of a ratio, must be printed as it is (any dash).
    limit = ["value", "value", ("text", "2 – 10")]
    assert take_values(tokens("Ն11 33.03 32.17 2 – 10"), limit) == (["Ն11"], ["33.03", "32.17", None])
    assert take_values(tokens("Ն11 33.03 32.17 2 -10"), limit) == (["Ն11"], ["33.03", "32.17", None])
    assert take_values(tokens("Այլ ծախսեր2 3773 -3773"), ["value"] * 3) is None  # an empty cell cannot be placed


def test_minus_signs_printed_apart_from_their_numbers():
    # One space before the number: the minus belongs to it. Several spaces: a dash alone in its column.
    assert layout_line(1, "Վարկեր   -14684    - 14982      -15585").text == "Վարկեր -14684 -14982 -15585"
    assert layout_line(1, "Եվրո      -       -      166.9").text == "Եվրո - - 166.9"
    # Signs printed above their numbers end on the label line: the table of that edition is not used.
    assert detached_signs(Line(1, "Համախառն արտաքին - -")) and not detached_signs(Line(1, "Ցուցանիշներ (-)"))
    region = lines("Ցուցանիշներ 30.06.2025 31.07.2025 (30.06.2025)-(31.07.2025)", "Հաշվեկշռային -",
                   "կապիտալ 1806716 1798255 8462", "Ցպահանջ պարտավորություններ 1184 927 -257",
                   "Ն11 (ընդհանուր) 20.49 20.11 11")
    with pytest.raises(ValueError, match="minus signs"):
        columns_grid(grid_of(DATED), region)


DATED = [
    [None], [None], ["ՀԻՄՆԱԿԱՆ ՑՈՒՑԱՆԻՇՆԵՐԸ"], ["մլն ՀՀ դրամ"], [None],
    ["Ցուցանիշներ", "31.07.2025", "31.08.2025", "(31.07.2025)-(31.08.2025)"],
    ["Հաշվեկշռային կապիտալ", 1798255, 1832008, 33753],
    ["այդ թվում՝"],
    ["Ցպահանջ պարտավորություններ ֆիզիկական և իրավաբանական անձանց նկատմամբ", 1184, 927, -257],
    ["Ն11 (ընդհանուր կապիտալի և ռիսկով կշռված ակտիվների գումարների հարաբերություն)", 20.11, 20.17, 11],
]


def test_a_dated_table_takes_its_dates_and_values_from_the_pdf_and_its_labels_from_the_template():
    region = lines("մլն ՀՀ դրամ", "Ցուցանիշներ 30.06.2025 31.07.2025 (30.06.2025)-", "(31.07.2025)",
                   "Հաշվեկշռային կապիտալ 1806716 1798255 -8462", "այդ թվում՝",
                   "Ցպահանջ պարտավորություններ ֆիզիկական և իրավաբանական անձանց 1184 927 -257", "նկատմամբ",
                   "Ն11 (ընդհանուր կապիտալի և ռիսկով կշռված ակտիվների գումարների",
                   "հարաբերություն) 20.49 20.11 11", "1 Ներկայացված են ՀՀ-ում գործող 18 առևտրային բանկերի տվյալները:")
    grid, pages = columns_grid(grid_of(DATED), region)
    found = values(columns_items(grid, table()))
    assert found[("Հաշվեկշռային կապիտալ", date(2025, 6, 30))] == 1806716
    assert found[("Հաշվեկշռային կապիտալ", date(2025, 7, 31))] == 1798255
    assert found[(DATED[9][0], date(2025, 6, 30))] == 20.49
    assert len(found) == 6 and set(pages.values()) == {7}  # the column of changes names two dates: no period
    assert rounding(grid, "B10") == 0.005 and rounding(grid, "B7") == 0.5


def test_the_column_of_changes_may_print_its_dates_without_parentheses():
    region = lines("Ցուցանիշներ 31.08.2025 30.09.2025 30.09.2025-", "31.08.2025",
                   "Հաշվեկշռային կապիտալ 1832008 1869455 37447", "Ցպահանջ պարտավորություններ 927 967 40",
                   "Ն11 (ընդհանուր) 20.17 20.23 11")
    grid, _ = columns_grid(grid_of(DATED), region)
    assert values(columns_items(grid, table()))[("Հաշվեկշռային կապիտալ", date(2025, 9, 30))] == 1869455


def test_a_pdf_line_that_does_not_fit_the_template_row_rejects_the_table():
    region = lines("Ցուցանիշներ 30.06.2025 31.07.2025 (30.06.2025)-(31.07.2025)",
                   "Հաշվեկշռային կապիտալ 1806716 -8462", "Ցպահանջ պարտավորություններ 1184 927 -257",
                   "Ն11 (ընդհանուր) 20.49 20.11 11")
    with pytest.raises(ValueError, match="does not match row"):
        columns_grid(grid_of(DATED), region)
    swapped = lines("Ցուցանիշներ 30.06.2025 31.07.2025 (30.06.2025)-(31.07.2025)",
                    "Ն11 (ընդհանուր) 20.49 20.11 11", "Հաշվեկշռային կապիտալ 1806716 1798255 -8462")
    with pytest.raises(ValueError):
        columns_grid(grid_of(DATED), swapped)


MONTHLY = [
    [None], [None], ["ԿԱՌԱՎԱՐՄԱՆ ՎԵՐՑՎԱԾ ՄԻՋՈՑՆԵՐ"], ["մլն ՀՀ դրամ"], [None],
    ["Ցուցանիշներ", 2024, 2025],
    [None, "Դ", "Հ", "Փ", "Մ", "Ա"],
    ["Դրամական միջոցներ", 0, 0, 0, 153, 114],
    ["Արժեթղթեր", 65, 65, 65, 18361, 24178],
]


def test_a_table_of_months_takes_as_many_months_as_the_pdf_prints():
    region = lines("2024 2025", "Ցուցանիշներ Դ 2 Հ Փ", "Դրամական միջոցներ 0 1 2", "Արժեթղթեր 65 66 67")
    grid, _ = columns_grid(grid_of(MONTHLY), region)
    found = values(columns_items(grid, table()))
    assert sorted({period for _, period in found}) == [date(2024, 12, 31), date(2025, 1, 31), date(2025, 2, 28)]
    assert found[("Արժեթղթեր", date(2025, 2, 28))] == 67


ROWS = [
    [None], [None], ["ԱՐԺՈՒԹԱՅԻՆ ՇՈՒԿԱՅՈՒՄ ԻՐԱԿԱՆԱՑՎԱԾ ԳՈՐԾԱՌՆՈՒԹՅՈՒՆՆԵՐԸ"], [None],
    ["Արժույթը", "Միջբանկ.", None],
    [None, "Ծավալ", "Փոխարժեք"],
    [2025],
    ["ԱՄՆ դոլար"],
    ["Հունվար", 80, 399.95],
    ["Փետրվար", 57.5, 396.42],
    ["Մարտ", 52, 393.65],
]


def test_a_table_of_months_down_takes_years_groups_months_and_dashes_from_the_pdf():
    region = lines("Արժույթը Միջբանկ.", "Ծավալ Փոխարժեք", "2025", "ԱՄՆ դոլար", "Հունվար 80.0 399.95",
                   "Փետրվար - -", "Ընդամենը 80.0 399.95", "1 Ներառյալ՝ ռեպո համաձայնագրերը:")
    grid, _ = rows_grid(grid_of(ROWS), region)
    items = rows_items(grid, table("rows"))
    assert {item.path for item in items} == {("ԱՄՆ դոլար", "Միջբանկ.", "Ծավալ"), ("ԱՄՆ դոլար", "Միջբանկ.", "Փոխարժեք")}
    assert values(items) == {("Ծավալ", date(2025, 1, 31)): 80, ("Փոխարժեք", date(2025, 1, 31)): 399.95}
    with pytest.raises(ValueError, match="values"):
        rows_grid(grid_of(ROWS), lines("2025", "ԱՄՆ դոլար", "Հունվար 80.0"))


def test_the_edition_month_comes_from_the_running_heads_of_the_pages():
    connection = duckdb.connect()
    connection.execute("CREATE TABLE raw_pdf_page (file_id VARCHAR, page_number INTEGER, raw_text VARCHAR)")
    connection.executemany("INSERT INTO raw_pdf_page VALUES ('f', ?, ?)",
                           [(1, "ՀՈՒԼԻՍ 2025\n17"), (2, "ՀՈՒԼԻՍ 2025\n19"), (3, "ՀՈՒՆԻՍ 2025 a chart")])
    assert pdf_edition(connection, "f") == date(2025, 7, 31)
    assert pdf_edition(connection, "missing") is None


def test_the_pdf_only_editions_extend_the_tables_of_main_indicators(db):
    first = dict(db.execute(
        "SELECT s.table_key, min(o.period_date) FROM observation o JOIN dim_series s USING (series_id) "
        "WHERE s.table_key IN ('statistical_overview/8.2', 'statistical_overview/8.12') GROUP BY 1").fetchall())
    assert first == {"statistical_overview/8.2": date(2024, 12, 31), "statistical_overview/8.12": date(2024, 12, 31)}
    editions = db.execute(
        "SELECT src.format, regexp_extract(src.source_period, 'edition (\\d{4}-\\d{2})', 1) AS edition "
        "FROM observation_source src JOIN observation o USING (observation_id) JOIN dim_series s USING (series_id) "
        "WHERE s.source_kind = 'bulletin' GROUP BY ALL").fetchall()
    pdf = {edition for kind, edition in editions if kind == "pdf"}
    assert pdf == {f"2025-{month:02d}" for month in range(1, 8)}
    assert not pdf & {edition for kind, edition in editions if kind == "xlsx"}  # one format per edition


def test_a_number_printed_over_itself_is_read_once():
    assert overprinted("----13557135571355713557") == "-13557" and overprinted("----1355713557") == "-13557"
    assert overprinted("-1212") == "-1212" and overprinted("13557") == "13557"
    assert layout_line(1, "ԶԱԱ (փոխարկելի)   ----1355713557   -13653").text == "ԶԱԱ (փոխարկելի) -13557 -13653"


NET = [
    [None], [None], ["ԱՄՓՈՓ ՑՈՒՑԱՆԻՇՆԵՐ"], ["մլն ՀՀ դրամ"], [None],
    ["Ցուցանիշներ", 2024, 2025],
    [None, "Դ", "Հ"],
    ["ԶԱԱ (փոխարկելի արտարժույթով)", -13557, -13653],
    ["Արտաքին ակտիվներ փոխարկելի արտարժույթով", 41263, 42274],
    ["ՊԿՊ", 9359, 9440],
    ["այդ թվում` բորսայական", "-", "-"],
    ["ՊՄՊ", 39609, 37205],
]


def test_a_label_only_contained_in_the_line_before_and_this_line_belongs_to_another_row():
    # The garbled first line of ԶԱԱ is skipped; the next line must not be taken for ԶԱԱ because the skipped line
    # happens to hold its label.
    region = lines("2024 2025", "ՑՈՒՑԱՆԻՇՆԵՐ Դ Հ", "ԶԱԱ (փոխարկելի արտարժույթով) -13557x -13653",
                   "Արտաքին ակտիվներ փոխարկելի արտարժույթով 41263 42274", "ՊԿՊ 9359 9440",
                   "այդ թվում` բորսայական - -", "ՊՄՊ 39609 37205")
    with pytest.raises(ValueError, match="does not match row 8"):
        columns_grid(grid_of(NET), region)


def test_a_template_row_of_dashes_matches_its_pdf_line():
    region = lines("2024 2025", "ՑՈՒՑԱՆԻՇՆԵՐ Դ Հ", "ԶԱԱ (փոխարկելի արտարժույթով) -13557 -13653",
                   "Արտաքին ակտիվներ փոխարկելի արտարժույթով 41263 42274", "ՊԿՊ 9359 9440",
                   "այդ թվում` բորսայական - 12", "ՊՄՊ 39609 37205")
    grid, _ = columns_grid(grid_of(NET), region)
    found = values(columns_items(grid, table()))
    assert found[("ՊՄՊ", date(2025, 1, 31))] == 37205
    assert found[("այդ թվում` բորսայական", date(2025, 1, 31))] == 12  # a value in this edition


def test_x_marks_a_value_that_does_not_apply():
    # The January edition of table 8.6 writes X for the change of flows summed since the start of the year.
    flows = [*DATED[:6], ["Ապահովագրավճարների համախառն մեծությունը", 50162, 57050, 6888]]
    region = lines("Ցուցանիշներ 31.12.2024 31.01.2025 (31.01.2025)-(31.12.2024)",
                   "Ապահովագրավճարների համախառն մեծությունը 73637 7160 X")
    grid, _ = columns_grid(grid_of(flows), region)
    assert values(columns_items(grid, table())) == {
        ("Ապահովագրավճարների համախառն մեծությունը", date(2024, 12, 31)): 73637,
        ("Ապահովագրավճարների համախառն մեծությունը", date(2025, 1, 31)): 7160}
    assert not detached_signs(Line(1, "Ապահովագրական գումարներ X"))


@pytest.mark.parametrize("head", [
    ("2024 2025", "Ամսաթիվ", "Դ Հ Փ"),          # 5.17: years, label and letters on separate lines
    ("Ամսաթիվ 2024 2025", "Դ Հ Փ"),             # 5.18: the label before the years
    ("2024 2025", "Ամսաթիվ Դ Հ Փ"),             # 5.19: the label before the letters
])
def test_a_daily_table_takes_years_letters_and_one_rate_or_dash_per_month_from_the_pdf(head):
    region = lines(*head, "1 - - -", "2 397.88 - -", "3 399.59 396.90 396.99", "31 - 397.35 -",
                   "Ժամանակահատվածի վերջ 396.56 397.35 393.35", "Ժամանակահատվածի միջին 396.55 397.89 395.60")
    grid, pages = daily_grid(None, region)
    item, = daily_items(grid, BulletinTable("statistical_overview/test", "5.17", "daily", "amd_per_usd",
                                            frequency="daily", label="rate"))
    assert {period: value for period, (value, _, _) in item.values.items()} == {
        date(2024, 12, 2): 397.88, date(2024, 12, 3): 399.59, date(2025, 1, 3): 396.90, date(2025, 2, 3): 396.99,
        date(2025, 1, 31): 397.35}
    assert rounding(grid, item.values[date(2025, 1, 3)][2]) == pytest.approx(0.005)  # printed 396.90
    assert set(pages.values()) == {7}


def test_a_daily_line_without_a_value_for_every_month_or_years_that_do_not_fit_reject_the_table():
    with pytest.raises(ValueError, match="2 values for 3 months"):
        daily_grid(None, lines("2024 2025", "Դ Հ Փ", "1 - -"))
    with pytest.raises(ValueError, match="year line reads"):
        daily_grid(None, lines("2025", "Դ Հ Փ", "1 - - -"))  # December, January and February span 2024-2025
    with pytest.raises(ValueError, match="no line of years"):
        daily_grid(None, lines("Դ Հ Փ", "1 - - -"))


CROSS_SECTION = [
    [None], [None], ["ԲԱՆԿԵՐԻ ԵՎ ՎԱՐԿԱՅԻՆ ԿԱԶՄԱԿԵՐՊՈՒԹՅՈՒՆՆԵՐԻ ԿՈՂՄԻՑ ՕԳՈՍՏՈՍ ԱՄՍՎԱ ԸՆԹԱՑՔՈՒՄ"], [None],
    ["Մարզ", "ՀՀ դրամ"],
    [None, "ընդամենը", None, "որից՝ բանկեր", None],
    [None, "մինչև 1 տարի", "1−5 տարի", "մինչև 1 տարի", "1−5 տարի"],
    ["Երևան", 14.9, 17.0, 14.8, 17.2],
    ["Շիրակ", 15.2, "-", 15.2, 18.1],
    [None],
    ["Մարզ", "Արտարժույթ"],
    [None, "ընդամենը", None, "որից՝ բանկեր", None],
    [None, "մինչև 1 տարի", "1−5 տարի", "մինչև 1 տարի", "1−5 տարի"],
    ["Երևան", 6.0, 8.3, 6.0, 8.1],
    ["Շիրակ", "-", "-", "-", "-"],
]


def test_a_cross_section_takes_its_values_from_the_pdf_and_its_headers_and_labels_from_the_template():
    # The PDF prints the column headers of the lenders but not the rotated maturities, and spells Երևան with եւ.
    head = ("ՀՀ դրամ", "ընդամենը որից՝ բանկեր", "Մարզ")
    region = lines(*head, "Երեւան 14.6 16.5 14.5 16.7", "Շիրակ 15.4 - 15.4 17.9",
                   "Արտարժույթ", *head[1:], "Երեւան 10.4 8.6 10.4 8.6", "Շիրակ - - - 12.0",
                   "1 Ներկայացված են վարկերի միջին կշռված տոկոսադրույքներն ըստ վարկային ռեգիստրի տվյալների:")
    grid, pages = cross_section_grid(grid_of(CROSS_SECTION), region)
    items = cross_section_items(grid, table("cross_section"), date(2025, 5, 31))
    found = {item.path: item.values[date(2025, 5, 31)][0] for item in items}
    assert found[("Երևան", "ՀՀ դրամ", "ընդամենը", "1−5 տարի")] == 16.5
    assert found[("Շիրակ", "Արտարժույթ", "որից՝ բանկեր", "1−5 տարի")] == 12.0  # a value where the template has a dash
    assert ("Շիրակ", "ՀՀ դրամ", "ընդամենը", "1−5 տարի") not in found
    assert len(found) == 12 and set(pages.values()) == {7}
    # A line with a cell left blank (the Vayots Dzor line of May 2025) cannot be placed: the edition is not read.
    blank = lines(*head, "Երեւան 14.6 16.5 14.5 16.7", "Շիրակ 15.4 15.4 17.9", "Արտարժույթ", *head[1:],
                  "Երեւան 10.4 8.6 10.4 8.6", "Շիրակ - - - -")
    with pytest.raises(ValueError, match="does not match row"):
        cross_section_grid(grid_of(CROSS_SECTION), blank)


def test_the_daily_rates_of_the_pdf_only_editions_equal_the_workbooks(db):
    rows = db.execute(
        "SELECT s.table_key, count(*), count(*) FILTER (WHERE abs(src.value_difference) > 1e-9) "
        "FROM observation_source src JOIN observation o USING (observation_id) JOIN dim_series s USING (series_id) "
        "WHERE s.frequency = 'daily' AND s.source_kind = 'bulletin' AND src.format = 'pdf' GROUP BY 1").fetchall()
    assert sorted(rows) == [(f"statistical_overview/{sheet}", 711, 0) for sheet in ("5.17", "5.18", "5.19")]
