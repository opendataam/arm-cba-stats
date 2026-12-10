CREATE VIEW v_observation AS
SELECT
    o.observation_id,
    o.period_date,
    o.period_year,
    o.period_quarter,
    o.calc_type_id,
    c.code AS calc_type_code,
    c.name_hy AS calc_type_hy,
    c.name_en AS calc_type_en,
    c.name_ru AS calc_type_ru,
    s.series_id,
    s.series_kind,
    s.property_type,
    s.geography_code,
    s.label_hy,
    s.label_en,
    s.label_ru,
    COALESCE(c.unit_code, s.unit_code) AS unit_code,
    o.value
FROM observation o
JOIN dim_series s USING (series_id)
JOIN dim_calc_type c USING (calc_type_id);
COMMENT ON VIEW v_observation IS 'All canonical quarterly observations with trilingual indicator and calculation labels.';

CREATE VIEW v_observation_lineage AS
SELECT
    v.*,
    src.file_id,
    src.sheet_index,
    src.row_num,
    src.col_num,
    src.cell_ref,
    src.source_value,
    f.source_lang,
    f.url AS source_url,
    f.local_path AS source_path,
    f.sha256 AS source_sha256
FROM v_observation v
JOIN observation_source src USING (observation_id)
JOIN meta_file f USING (file_id);
COMMENT ON VIEW v_observation_lineage IS 'Analytical observations expanded to one row per English/Armenian source cell.';

CREATE VIEW v_sources AS
SELECT
    f.*,
    p.url AS page_url,
    (SELECT count(*) FROM raw_pdf_page r WHERE r.file_id = f.file_id) AS pdf_pages,
    (SELECT count(*) FROM meta_sheet s WHERE s.file_id = f.file_id) AS workbook_sheets
FROM meta_file f
LEFT JOIN meta_page p ON p.lang = f.source_lang
    AND p.page_kind = CASE WHEN f.file_kind = 'methodology' THEN 'methodology' ELSE 'main' END;
COMMENT ON VIEW v_sources IS 'Complete file inventory with source-page URLs and extracted object counts.';

CREATE VIEW v_series AS
SELECT
    s.*,
    u.name_hy AS unit_hy,
    u.name_en AS unit_en,
    u.name_ru AS unit_ru,
    (SELECT min(period_date) FROM observation o WHERE o.series_id = s.series_id) AS first_period,
    (SELECT max(period_date) FROM observation o WHERE o.series_id = s.series_id) AS last_period,
    (SELECT count(*) FROM observation o WHERE o.series_id = s.series_id) AS observation_count
FROM dim_series s
LEFT JOIN dim_unit u USING (unit_code);
COMMENT ON VIEW v_series IS 'Trilingual series catalogue with native units, coverage and observation counts.';
