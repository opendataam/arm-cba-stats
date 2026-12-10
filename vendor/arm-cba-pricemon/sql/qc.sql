INSERT INTO qc_summary
SELECT 'source_files', CASE WHEN count(*) = 6 THEN 'OK' ELSE 'ERROR' END,
       count(*) || ' complete exports; ' || sum(size_bytes) || ' bytes' FROM meta_file;

INSERT INTO qc_summary
SELECT 'source_pages', CASE WHEN count(*) = 2 THEN 'OK' ELSE 'ERROR' END,
       count(*) || ' HTML pages' FROM meta_page;

INSERT INTO qc_summary
SELECT 'price_observations', CASE WHEN count(*) > 0 THEN 'OK' ELSE 'ERROR' END,
       count(*) || ' canonical observations' FROM price_observation;

INSERT INTO qc_summary
SELECT 'source_lineage_coverage', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ERROR' END,
       count(*) || ' observations without exactly six source representations'
FROM (
    SELECT observation_id FROM observation_source GROUP BY observation_id HAVING count(*) <> 6
) s;

INSERT INTO qc_summary
SELECT 'source_file_observation_counts', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ERROR' END,
       count(*) || ' source files with incomplete observation coverage'
FROM (
    SELECT file_id, count(*) AS n FROM observation_source GROUP BY file_id
    HAVING n <> (SELECT count(*) FROM price_observation)
) s;

INSERT INTO qc_summary
SELECT 'json_language_equality', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ERROR' END,
       count(*) || ' non-zero Armenian/English JSON differences'
FROM observation_source WHERE ext = 'json' AND value_difference <> 0;

INSERT INTO qc_value_mismatch
SELECT observation_id, file_id, source_value,
       source_value - value_difference AS canonical_value, abs(value_difference) AS abs_difference
FROM observation_source WHERE abs(value_difference) > 1e-8;

INSERT INTO qc_summary
SELECT 'cross_format_values', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ERROR' END,
       count(*) || ' differences above 1e-8 index points' FROM qc_value_mismatch;

INSERT INTO qc_summary
SELECT 'cross_format_precision', 'OK',
       'maximum absolute serialization difference ' || coalesce(round(max(abs(value_difference)), 12), 0)
FROM observation_source;

INSERT INTO qc_summary
SELECT 'xlsx_placeholder_zeros', 'OK', count(*) ||
       ' zero-fill cells preserved outside analytical observations' FROM qc_xlsx_placeholder_zero;

INSERT INTO qc_summary
SELECT 'raw_cells', CASE WHEN count(*) > 0 THEN 'OK' ELSE 'ERROR' END,
       count(*) || ' non-empty XLSX cells' FROM raw_xlsx_cell;

INSERT INTO qc_summary
SELECT 'sheet_cell_counts', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ERROR' END,
       count(*) || ' worksheet cell-count mismatches'
FROM meta_sheet s LEFT JOIN (
    SELECT file_id, sheet_index, count(*) AS n FROM raw_xlsx_cell GROUP BY ALL
) c USING (file_id, sheet_index)
WHERE s.n_cells <> coalesce(c.n, 0);

INSERT INTO qc_summary
SELECT 'xlsx_numeric_accounting', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ERROR' END,
       count(*) || ' worksheets with unexplained numeric cells'
FROM meta_sheet WHERE numeric_cells <> parsed_observations + placeholder_zeros;

INSERT INTO qc_summary
SELECT 'parsed_sheets', CASE WHEN count(*) = 8 THEN 'OK' ELSE 'ERROR' END,
       count(*) || ' fully parsed worksheets' FROM meta_sheet WHERE parse_status = 'parsed';

INSERT INTO qc_summary
SELECT 'month_end_dates', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ERROR' END,
       count(*) || ' observation dates that are not month ends'
FROM price_observation
WHERE observation_date <> (date_trunc('month', observation_date) + INTERVAL '1 month' - INTERVAL '1 day')::DATE;

INSERT INTO qc_summary
SELECT 'positive_index_values', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ERROR' END,
       count(*) || ' non-positive canonical index values' FROM price_observation WHERE value <= 0;

INSERT INTO qc_summary
SELECT 'core_comparison_availability', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ERROR' END,
       count(*) || ' core-inflation rows in unsupported comparison bases'
FROM price_observation
WHERE indicator_code IN ('core_adjusted', 'core_exclusion')
  AND comparison_code NOT IN ('previous_period', 'same_period_previous_year');

INSERT INTO qc_summary
WITH missing AS (
    SELECT count(*) AS n FROM source_text s LEFT JOIN translation t USING (text_id)
    WHERE s.hy ~ '[Ա-ֆև]' AND (t.en IS NULL OR t.ru IS NULL OR t.model <> 'translategemma-12b-it'
                               OR t.prompt_version <> 'professional_price_stats_v2')
    UNION ALL
    SELECT count(*) FROM dim_indicator WHERE label_ru IS NULL
    UNION ALL
    SELECT count(*) FROM dim_comparison WHERE label_ru IS NULL
    UNION ALL
    SELECT count(*) FROM source_note WHERE note_ru IS NULL
    UNION ALL
    SELECT count(*) FROM dim_unit WHERE label_ru IS NULL
)
SELECT 'translation_coverage', CASE WHEN sum(n) = 0 THEN 'OK' ELSE 'WARN' END,
       sum(n) || ' missing TranslationGemma labels/notes' FROM missing;

INSERT INTO qc_summary
SELECT 'translation_review_status', 'OK', count(*) ||
       ' machine translations; reviewed=true requires explicit human review'
FROM translation WHERE NOT reviewed;
