"""Invariants of the built database; skipped when data/arm_cba_stats.duckdb has not been built."""

import re
from datetime import date


def one(db, sql, *params):
    return db.execute(sql, list(params)).fetchone()


def test_no_quality_check_fails(db):
    assert db.execute("SELECT check_name, details FROM qc_summary WHERE status = 'ERROR'").fetchall() == []


def test_every_generic_series_is_described(db):
    missing = one(db, """SELECT count(*) FROM dim_series WHERE frequency IS NULL OR measure_code IS NULL OR unit_code IS NULL
                         OR label_en IS NULL OR label_ru IS NULL OR table_key IS NULL""")[0]
    assert missing == 0


def test_series_identifiers_follow_the_documented_pattern(db):
    identifiers = [row[0] for row in db.execute("SELECT series_id FROM dim_series").fetchall()]
    assert all(re.fullmatch(r"cba_\d+_[a-z]_[a-z_]+_[0-9a-f]{10}", identifier) for identifier in identifiers)


def test_observation_keys_are_unique(db):
    assert one(db, """SELECT count(*) FROM (SELECT origin, series_id, comparison_code, observation_date FROM v_observation
                      GROUP BY ALL HAVING count(*) > 1)""")[0] == 0


def test_every_observation_has_a_source(db):
    assert one(db, "SELECT count(*) FROM observation o ANTI JOIN observation_source s USING (observation_id)")[0] == 0


def test_russian_series_labels_are_reviewed(db):
    unreviewed = one(db, """SELECT count(*) FROM dim_series s
                            LEFT JOIN (SELECT hy, bool_or(reviewed) reviewed FROM translation GROUP BY hy) t ON t.hy = s.label_hy
                            WHERE s.label_hy IS NOT NULL AND regexp_matches(s.label_hy, '[Ա-֏]') AND NOT coalesce(t.reviewed, false)
                              AND s.label_note IS NULL""")[0]  # corrected labels come with reviewed texts of their own
    assert unreviewed == 0


def test_hierarchy_points_inside_one_table_and_unit(db):
    assert one(db, """SELECT count(*) FROM dim_series c JOIN dim_series p ON p.series_id = c.parent_series_id
                      WHERE p.dataset_id <> c.dataset_id OR p.table_key <> c.table_key OR p.unit_code <> c.unit_code
                         OR p.frequency <> c.frequency OR NOT p.is_aggregate""")[0] == 0
    assert one(db, "SELECT count(*) FROM dim_series WHERE parent_series_id IS NOT NULL AND hierarchy_level = 0")[0] == 0


def test_fully_matched_breakdowns_add_up_in_their_latest_period(db):
    rows = db.execute("""
        WITH matched AS (SELECT parent_series_id, breakdown FROM series_breakdown
                      WHERE periods_checked > 0 AND periods_matched = periods_checked),
        latest AS (SELECT f.parent_series_id, f.breakdown, max(o.period_date) period_date
                   FROM matched f JOIN observation o ON o.series_id = f.parent_series_id AND o.value_status = 'reported'
                   GROUP BY ALL),
        sums AS (SELECT l.parent_series_id, l.breakdown, l.period_date,
                        sum(c.hierarchy_sign * coalesce(o.value * o.scale_factor, 0)) total, count(*) components
                 FROM latest l JOIN dim_series c ON c.parent_series_id = l.parent_series_id AND c.hierarchy_breakdown = l.breakdown
                 LEFT JOIN observation o ON o.series_id = c.series_id AND o.period_date = l.period_date
                 GROUP BY ALL)
        SELECT count(*), count(*) FILTER (WHERE abs(p.value * p.scale_factor - s.total)
                                          <= 0.51 * (s.components + 1) + 1e-6 * abs(p.value * p.scale_factor))
        FROM sums s JOIN observation p ON p.series_id = s.parent_series_id AND p.period_date = s.period_date""").fetchone()
    checked, adding_up = rows
    assert checked > 800
    assert adding_up / checked > 0.98


def test_statistical_overview_daily_rates_average_to_the_official_monthly_rate(db):
    rows = db.execute("""
        WITH daily AS (SELECT date_trunc('month', o.period_date) AS month_start, avg(o.value) AS rate
                       FROM observation o JOIN dim_series s USING (series_id)
                       WHERE s.table_key = 'statistical_overview/5.17' GROUP BY 1),
        monthly AS (SELECT date_trunc('month', o.period_date) AS month_start, o.value AS rate
                    FROM observation o JOIN dim_series s USING (series_id)
                    WHERE s.dataset_id = 'cba_227' AND s.frequency = 'monthly' AND s.measure_code = 'period_average'
                      AND s.unit_code = 'amd_per_usd')
        SELECT count(*), max(abs(d.rate - m.rate)) FROM daily d JOIN monthly m USING (month_start)""").fetchone()
    months, difference = rows
    assert months >= 12 and difference < 0.01


def test_statistical_overview_keeps_every_edition_and_chooses_one_of_them(db):
    assert one(db, """SELECT count(*) FROM (
                        SELECT o.observation_id, min(abs(src.value_difference)) closest
                        FROM observation o JOIN dim_series s USING (series_id) JOIN observation_source src USING (observation_id)
                        WHERE s.source_kind = 'bulletin' GROUP BY 1) WHERE closest > 1e-6""")[0] == 0


def test_scale_factors_are_documented(db):
    # 100 converts rates that a workbook stores as Excel fractions (sections 116 and 117) into percent.
    assert one(db, """SELECT count(*) FROM observation o JOIN dim_series s USING (series_id)
                      WHERE o.scale_factor NOT IN (1, 1000, 0.001)
                        AND NOT (o.scale_factor = 100 AND s.unit_code = 'percent')""")[0] == 0


def test_english_labels_have_no_armenian_letters_inside_latin_words(db):
    assert one(db, """SELECT count(*) FROM dim_series
                      WHERE regexp_matches(label_en, '[A-Za-z][Ա-֏]|[Ա-֏][A-Za-z]|[Ա-֏]/[A-Za-z]')""")[0] == 0


def test_implausible_values_are_flagged_but_kept(db):
    # October 2023 of the term deposit workbook (section 117) lists rates of 26-93% in both language versions.
    flagged = one(db, """SELECT count(*) FROM observation o JOIN dim_series s USING (series_id)
                         WHERE s.dataset_id = 'cba_117' AND o.period_date = DATE '2023-10-31'
                           AND o.value_status = 'implausible_spike' AND o.value * o.scale_factor > 25""")[0]
    assert flagged >= 4
    assert one(db, """SELECT count(*) FROM observation o JOIN dim_series s USING (series_id) JOIN dim_unit u USING (unit_code)
                      WHERE u.value_kind = 'exchange_rate' AND o.value = 0 AND o.value_status = 'reported'""")[0] == 0


def test_language_differences_are_listed_and_counted(db):
    rows, sections = one(db, "SELECT count(*), count(DISTINCT dataset_id) FROM v_language_difference")
    assert one(db, """SELECT count(*) FROM v_language_difference
                      WHERE other_lang NOT IN ('en', 'hy') OR value_difference = 0""")[0] == 0
    details = one(db, "SELECT details FROM qc_summary WHERE check_name = 'cross_language_value_mismatch'")[0]
    assert details.startswith(f"{rows} values") and (rows == 0 or details.count("cba_") == sections)
    assert one(db, "SELECT count(*) FROM qc_summary WHERE check_name = 'workbook_values_without_armenian'")[0] == 1


def test_year_to_date_insurance_flows_give_the_quarterly_claims_by_class(db):
    declared = one(db, "SELECT count(*) FROM dim_series WHERE dataset_id = 'cba_65' AND accumulation = 'year_to_date'")[0]
    assert declared == 3
    # Quarterly claims of section 279 are revised now and then, so single quarters may differ; years agree.
    checked, equal, years, equal_years = one(db, """
        WITH ytd AS (SELECT p.period_date, p.year_to_date_value, p.period_value FROM v_year_to_date_period p
                     WHERE p.dataset_id = 'cba_65' AND p.label_en ILIKE 'insurance claims%'),
        quarterly AS (SELECT o.period_date, o.value * o.scale_factor AS value FROM observation o JOIN dim_series s USING (series_id)
                      WHERE s.dataset_id = 'cba_279' AND s.label_en = 'Non-life insurance'),
        annual AS (SELECT year(period_date) AS y, sum(value) AS value, count(*) AS quarters FROM quarterly GROUP BY 1)
        SELECT count(*) FILTER (WHERE ytd.period_value IS NOT NULL),
               count(*) FILTER (WHERE abs(ytd.period_value / quarterly.value - 1) < 0.001),
               count(*) FILTER (WHERE month(period_date) = 12 AND annual.quarters = 4),
               count(*) FILTER (WHERE month(period_date) = 12 AND annual.quarters = 4
                                AND abs(ytd.year_to_date_value / annual.value - 1) < 0.01)
        FROM ytd JOIN quarterly USING (period_date) JOIN annual ON annual.y = year(ytd.period_date)""")
    assert checked >= 40 and equal >= 0.8 * checked
    assert years >= 10 and equal_years == years


def test_year_to_date_check_warns_only_about_flows_that_cannot_be_negative(db):
    assert one(db, "SELECT count(*) FROM dim_series WHERE (accumulation IS NULL) <> (flow_sign IS NULL)")[0] == 0
    signed = r"profit|loss|provisions|^net "
    assert one(db, f"""SELECT count(*) FROM dim_series
                       WHERE (flow_sign = 'signed') <> regexp_matches(lower(label_en), '{signed}')""")[0] == 0
    doubtful, negative_signed = one(db, """SELECT count(*) FILTER (WHERE flow_sign = 'non_negative'),
                                                  count(*) FILTER (WHERE flow_sign = 'signed')
                                           FROM v_year_to_date_period WHERE period_value < 0""")
    status, details = one(db, "SELECT status, details FROM qc_summary WHERE check_name = 'year_to_date_series'")
    assert status == ("OK" if doubtful == 0 else "WARN")
    assert f"; {doubtful} period values" in details and f"and {negative_signed} values of signed flows" in details


def test_gdp_by_expenditure_tables_differ_only_in_components_of_recent_years(db):
    # data_quality.md, Annual and quarterly tables: same GDP, other household consumption and trade for 2022-2025.
    rows = db.execute("""
        WITH s AS (SELECT series_id, label_en, frequency FROM dim_series WHERE dataset_id = 'cba_297' AND measure_code = 'value'),
        y AS (SELECT s.label_en, s.frequency, year(o.period_date) AS yr, count(*) AS periods, sum(o.value * o.scale_factor) AS total
              FROM observation o JOIN s USING (series_id) WHERE o.value_status = 'reported' GROUP BY ALL)
        SELECT a.label_en, a.yr, a.total - q.total FROM y a JOIN y q USING (label_en, yr)
        WHERE a.frequency = 'annual' AND q.frequency = 'quarterly' AND q.periods = 4""").fetchall()
    assert len(rows) > 150
    differing = {(label, year) for label, year, difference in rows if abs(difference) > 1}
    assert {label for label, _ in differing} <= {
        "Household final consumption expenditure", "Total final consumption expenditure", "Exports", "Imports",
        "Net Exports of goods and services", "Changes in inventories", "Gross capital formation"}
    assert min(year for _, year in differing) == 2022
    assert ("Household final consumption expenditure", 2024) in differing


def test_published_label_errors_are_corrected_with_a_note(db):
    label, note = one(db, "SELECT label_en, label_note FROM dim_series WHERE dataset_id = 'cba_70' AND row_index = 1")
    assert label == "Total non-life insurance amounts, thousand AMD" and "section 65" in note
    assert one(db, """SELECT count(*) FROM (SELECT label_en AS text FROM dim_series UNION ALL SELECT title_en FROM dim_dataset)
                      WHERE regexp_matches(text, '(?i)\\b(exteranl|mondatory|sevices|acommodation|securites|liqudity|ppublic|rezidents|sysytem)\\b')""")[0] == 0


def test_insurance_contracts_are_counted_in_items(db):
    unit, basis = one(db, """SELECT unit_code, unit_basis FROM dim_series
                             WHERE dataset_id = 'cba_65' AND label_en ILIKE 'number of active insurance contracts%'""")
    assert (unit, basis) == ("piece", "correction")


def test_tenfold_jumps_of_amounts_are_flagged(db):
    flagged = db.execute("""SELECT s.label_en, o.period_date FROM observation o JOIN dim_series s USING (series_id)
                            WHERE s.table_key IN ('statistical_overview/8.6', 'statistical_overview/8.8')
                              AND o.value_status = 'implausible_spike'""").fetchall()
    assert ("Total liabilities / In AMD", date(2025, 8, 31)) in flagged
    assert ("Charter capital", date(2026, 1, 31)) in flagged


def test_documented_source_errors_are_flagged(db):
    assert one(db, """SELECT count(*) FROM observation o FULL JOIN source_error e USING (observation_id)
                      WHERE (o.value_status = 'source_error')
                            IS DISTINCT FROM (e.observation_id IS NOT NULL AND e.error_kind <> 'wrong_in_english')""")[0] == 0
    flagged = set(db.execute("""SELECT s.dataset_id, s.label_en, o.period_date FROM source_error e
                                JOIN observation o USING (observation_id) JOIN dim_series s ON s.series_id = e.series_id""").fetchall())
    assert ("cba_49", "DRAM BROAD MONEY mln, AMD", date(2003, 1, 31)) in flagged
    assert ("cba_49", "DRAM BROAD MONEY mln, AMD", date(2003, 12, 31)) not in flagged
    assert ("cba_306", "Net stable funding ratio", date(2026, 9, 30)) in flagged
    assert ("cba_50", "Currency in circulation mln, AMD", date(2022, 3, 31)) in flagged
    assert ("cba_213", "NAV", date(2025, 10, 31)) in flagged


def test_the_armenian_value_is_taken_where_only_the_english_version_is_wrong(db):
    # SME loans of July 2025: the Armenian sheet equals sections 146-150, the English one does not
    rows = db.execute("""SELECT o.value, o.value_status, src.lang, src.source_value, src.value_difference
                         FROM observation o JOIN dim_series s USING (series_id) JOIN observation_source src USING (observation_id)
                         WHERE s.dataset_id = 'cba_110' AND s.label_en = 'Professional, scientific and technical activities'
                           AND o.period_date = DATE '2025-07-31' ORDER BY src.lang""").fetchall()
    (value, status, _, english, difference), (_, _, _, armenian, zero) = rows
    assert value == armenian and status == "reported" and zero == 0
    assert round(english, 4) == 19167312.2903 and difference == english - armenian
    assert one(db, """SELECT count(*) FROM v_cross_section_difference
                      WHERE dataset_id = 'cba_110' AND period_date = DATE '2025-07-31'""")[0] == 0


def test_every_column_repeating_the_previous_period_is_documented(db):
    status, details = one(db, "SELECT status, details FROM qc_summary WHERE check_name = 'repeated_periods'")
    assert status == "OK", details
    assert one(db, "SELECT count(*) FROM repeated_period WHERE series_documented < series_repeated")[0] == 0


def test_cross_section_differences_include_the_documented_errors(db):
    assert one(db, "SELECT count(*) FROM series_match")[0] > 400
    rows = db.execute("""SELECT period_date, value_status, other_value_status FROM v_cross_section_difference
                         WHERE dataset_id = 'cba_49' AND other_dataset_id = 'cba_50' AND label_en = 'DRAM BROAD MONEY mln, AMD'
                           AND other_label_en = 'M2 mln, AMD' AND year(period_date) = 2003""").fetchall()
    assert len(rows) == 11 and all(row[1] == "source_error" and row[2] == "reported" for row in rows)
    # a series is never paired with a series of its own section, nor with a Statistical overview series
    assert one(db, """SELECT count(*) FROM series_match m JOIN dim_series a ON a.series_id = m.series_id
                      JOIN dim_series b ON b.series_id = m.other_series_id
                      WHERE a.dataset_id = b.dataset_id OR 'bulletin' IN (a.source_kind, b.source_kind)""")[0] == 0
