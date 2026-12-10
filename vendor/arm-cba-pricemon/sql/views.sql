CREATE VIEW v_price_observation AS
SELECT o.observation_id, o.indicator_code, i.family, i.coicop_code,
       i.label_hy AS indicator_hy, i.label_en AS indicator_en, i.label_ru AS indicator_ru,
       o.comparison_code, c.calc_type_id, c.is_cumulative,
       c.label_hy AS comparison_hy, c.label_en AS comparison_en, c.label_ru AS comparison_ru,
       o.observation_date, o.period_year, o.period_month, o.value,
       o.value - 100.0 AS change_pct, o.unit_code,
       u.label_hy AS unit_hy, u.label_en AS unit_en, u.label_ru AS unit_ru
FROM price_observation o
JOIN dim_indicator i USING (indicator_code)
JOIN dim_comparison c USING (comparison_code)
JOIN dim_unit u USING (unit_code);
COMMENT ON VIEW v_price_observation IS 'All canonical observations with trilingual labels and derived percentage change (value minus 100).';

CREATE VIEW v_latest_observation AS
SELECT * EXCLUDE (observation_rank)
FROM (
    SELECT *, row_number() OVER (
        PARTITION BY indicator_code, comparison_code ORDER BY observation_date DESC
    ) AS observation_rank
    FROM v_price_observation
)
WHERE observation_rank = 1;
COMMENT ON VIEW v_latest_observation IS 'Latest available month separately for every indicator and comparison base.';

CREATE VIEW v_annual_december AS
SELECT * FROM v_price_observation
WHERE comparison_code = 'same_period_previous_year' AND period_month = 12;
COMMENT ON VIEW v_annual_december IS 'December-over-December annual inflation for every available indicator.';

CREATE VIEW v_observation_lineage AS
SELECT s.observation_id, o.indicator_code, o.comparison_code, o.observation_date,
       s.lang, s.ext, s.file_id, s.source_value, s.value_difference,
       s.sheet_index, s.row_num, s.col_num, s.cell_ref, s.source_section, s.source_label,
       f.url, f.local_path, f.sha256
FROM observation_source s
JOIN price_observation o USING (observation_id)
JOIN meta_file f USING (file_id);
COMMENT ON VIEW v_observation_lineage IS 'Trace any canonical value to its six source representations and original local/remote files.';

CREATE VIEW v_sources AS
SELECT f.file_id, f.lang, f.ext, f.url, f.original_filename, f.media_type,
       f.size_bytes, f.sha256, f.fetched_at, f.local_path,
       p.title AS page_title, p.url AS page_url,
       count(DISTINCT s.sheet_index) AS n_sheets,
       sum(s.n_cells) AS n_cells
FROM meta_file f
JOIN meta_page p USING (lang)
LEFT JOIN meta_sheet s USING (file_id)
GROUP BY ALL;
COMMENT ON VIEW v_sources IS 'Complete source-file inventory with page metadata, checksums and workbook statistics.';
