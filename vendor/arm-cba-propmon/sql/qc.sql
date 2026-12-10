CREATE OR REPLACE TEMP VIEW qc_counts AS
SELECT
    (SELECT count(*) FROM observation) AS observations,
    (SELECT count(*) FROM observation_source) AS observation_sources,
    (SELECT count(*) FROM dim_series) AS series,
    (SELECT count(*) FROM meta_file WHERE file_kind = 'quarterly_report') AS reports,
    (SELECT count(*) FROM meta_file WHERE file_kind = 'methodology') AS methodologies,
    (SELECT count(*) FROM meta_file WHERE file_kind = 'data_export') AS exports,
    (SELECT count(*) FROM pdf_text_unit) AS pdf_text_units,
    (SELECT count(*) FROM methodology_weight) AS weights;

CREATE OR REPLACE TEMP VIEW qc_language_differences AS
SELECT o.observation_id, max(src.source_value) - min(src.source_value) AS difference
FROM observation o
JOIN observation_source src USING (observation_id)
GROUP BY o.observation_id
HAVING count(*) <> 2 OR abs(max(src.source_value) - min(src.source_value)) > 0.000000001;

CREATE OR REPLACE TEMP VIEW qc_translation_missing AS
SELECT 'series_ru' AS field, count(*) AS missing FROM dim_series WHERE label_ru IS NULL OR trim(label_ru) = ''
UNION ALL SELECT 'calc_type_ru', count(*) FROM dim_calc_type WHERE name_ru IS NULL OR trim(name_ru) = ''
UNION ALL SELECT 'unit_ru', count(*) FROM dim_unit WHERE name_ru IS NULL OR trim(name_ru) = ''
UNION ALL SELECT 'pdf_en', count(*) FROM pdf_text_unit WHERE text_en IS NULL OR trim(text_en) = ''
UNION ALL SELECT 'pdf_ru', count(*) FROM pdf_text_unit WHERE text_ru IS NULL OR trim(text_ru) = '';

INSERT INTO qc_summary
SELECT 'canonical_observations', CASE WHEN observations = 1940 THEN 'OK' ELSE 'ERROR' END, observations || ' rows; expected 1940 from the current complete export' FROM qc_counts
UNION ALL
SELECT 'series_catalogue', CASE WHEN series = 28 THEN 'OK' ELSE 'ERROR' END, series || ' logical indicators; expected 28' FROM qc_counts
UNION ALL
SELECT 'source_files', CASE WHEN reports = 10 AND methodologies = 2 AND exports = 6 THEN 'OK' ELSE 'ERROR' END,
       reports || ' reports, ' || methodologies || ' methodologies, ' || exports || ' exports' FROM qc_counts
UNION ALL
SELECT 'bilingual_cell_lineage', CASE WHEN observation_sources = 3880 THEN 'OK' ELSE 'ERROR' END,
       observation_sources || ' source links; expected two per observation' FROM qc_counts
UNION ALL
SELECT 'cross_language_values', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ERROR' END,
       count(*) || ' observations with missing pairs or unequal language values' FROM qc_language_differences
UNION ALL
SELECT 'numeric_cell_coverage', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ERROR' END,
       count(*) || ' unmapped numeric observation cells' FROM raw_xlsx_cell r
       LEFT JOIN observation_source s ON s.file_id = r.file_id AND s.sheet_index = r.sheet_index
           AND s.row_num = r.row_num AND s.col_num = r.col_num
       WHERE r.value_number IS NOT NULL AND r.row_num >= 3 AND s.observation_id IS NULL
UNION ALL
SELECT 'methodology_weights', CASE WHEN weights = 10 THEN 'OK' ELSE 'ERROR' END, weights || ' weights extracted from Figure 2' FROM qc_counts
UNION ALL
SELECT 'pdf_text_extraction', CASE WHEN pdf_text_units >= 50 THEN 'OK' ELSE 'ERROR' END, pdf_text_units || ' significant Armenian text blocks' FROM qc_counts
UNION ALL
SELECT 'translation_coverage', CASE WHEN sum(missing) = 0 THEN 'OK' ELSE 'WARN' END,
       sum(missing) || ' missing translations; run translate and rebuild' FROM qc_translation_missing
UNION ALL
SELECT 'quarter_end_dates', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ERROR' END,
       count(*) || ' invalid quarter-end dates' FROM observation
       WHERE period_date != CAST(make_date(period_year, period_quarter * 3, 1) + INTERVAL 1 MONTH - INTERVAL 1 DAY AS DATE)
UNION ALL
SELECT 'nonnegative_market_totals', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ERROR' END,
       count(*) || ' negative transaction counts or values' FROM observation o JOIN dim_series s USING (series_id)
       WHERE s.series_kind IN ('transaction_count', 'transaction_value') AND o.value < 0
UNION ALL
SELECT 'trilingual_series_labels', CASE WHEN count(*) = 28 AND count(DISTINCT label_hy) = 28 AND count(DISTINCT label_en) = 28 AND count(DISTINCT label_ru) = 28 THEN 'OK' ELSE 'ERROR' END,
       count(*) || ' series with ' || count(DISTINCT label_hy) || ' HY, ' || count(DISTINCT label_en) || ' EN and ' || count(DISTINCT label_ru) || ' RU unique labels' FROM dim_series
UNION ALL
SELECT 'translation_target_text', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ERROR' END,
       count(*) || ' translations with missing target script or prompt artifacts' FROM translation
       WHERE (ru IS NOT NULL AND ru !~ '[А-Яа-яЁё]')
          OR ru ILIKE '%профессиональный переводчик%'
          OR en ILIKE '%professional translator%';
