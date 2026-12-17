CREATE VIEW v_observation AS
SELECT
    'generic' AS origin,
    o.observation_id,
    d.dataset_id,
    d.title_hy AS dataset_hy,
    d.title_en AS dataset_en,
    d.title_ru AS dataset_ru,
    s.series_id,
    s.label_hy AS series_hy,
    s.label_en AS series_en,
    s.label_ru AS series_ru,
    s.table_key,
    s.table_label_hy AS table_hy,
    s.table_label_en AS table_en,
    s.table_label_ru AS table_ru,
    s.parent_series_id,
    s.hierarchy_level,
    s.is_aggregate,
    s.frequency,
    s.measure_code AS comparison_code,
    s.accumulation,
    o.period_date AS observation_date,
    o.period_label,
    o.period_year,
    o.period_month,
    o.period_quarter,
    s.unit_code,
    o.value,
    o.value * o.scale_factor AS value_in_unit,
    o.value_status
FROM observation o
JOIN dim_series s USING (series_id)
JOIN dim_dataset d USING (dataset_id)
UNION ALL
SELECT
    'pricemon', p.observation_id, 'pricemon',
    d.title_hy, d.title_en, d.title_ru,
    p.indicator_code, i.label_hy, i.label_en, i.label_ru, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
    'monthly', p.comparison_code, NULL, p.observation_date, CAST(p.observation_date AS VARCHAR),
    p.period_year, p.period_month, quarter(p.observation_date), p.unit_code, p.value, p.value, 'reported'
FROM price.price_observation p
JOIN price.dim_indicator i ON i.indicator_code = p.indicator_code
CROSS JOIN (SELECT title_hy, title_en, title_ru FROM dim_dataset WHERE dataset_id = 'pricemon') d
UNION ALL
SELECT
    'propmon', p.observation_id, 'propmon',
    d.title_hy, d.title_en, d.title_ru,
    p.series_id, s.label_hy, s.label_en, s.label_ru, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
    'quarterly', c.code, NULL, p.period_date, CAST(p.period_date AS VARCHAR),
    p.period_year, NULL, p.period_quarter,
    -- property.dim_unit 'percent' holds percentage changes; the unified unit dimension calls them percent_change.
    CASE WHEN c.unit_code = 'percent' THEN 'percent_change' ELSE coalesce(c.unit_code, s.unit_code) END,
    p.value, p.value, 'reported'
FROM property.observation p
JOIN property.dim_series s ON s.series_id = p.series_id
JOIN property.dim_calc_type c ON c.calc_type_id = p.calc_type_id
CROSS JOIN (SELECT title_hy, title_en, title_ru FROM dim_dataset WHERE dataset_id = 'propmon') d;
COMMENT ON VIEW v_observation IS 'Unified long-format observations from generic CBA sections, price statistics and residential property statistics. Filter by frequency, comparison_code and unit_code before comparing or plotting series, use table_key to tell apart series with the same label, exclude is_aggregate rows (or keep one hierarchy_level) before summing series, analyse value_in_unit (value as published times observation.scale_factor), and treat value_status other than reported as missing.';

CREATE VIEW v_year_to_date_period AS
SELECT s.dataset_id, s.table_key, s.series_id, s.label_en, s.frequency, s.unit_code, s.flow_sign,
       o.observation_id, o.period_date, o.period_label,
       o.value * o.scale_factor AS year_to_date_value,
       CASE WHEN o.period_date = min(o.period_date) OVER calendar_year
                 AND month(o.period_date) = CASE s.frequency WHEN 'quarterly' THEN 3 ELSE 1 END
            THEN o.value * o.scale_factor
            WHEN lag(o.period_date) OVER calendar_year
                 = last_day(o.period_date - INTERVAL (CASE s.frequency WHEN 'quarterly' THEN 3 ELSE 1 END) MONTH)
            THEN o.value * o.scale_factor - lag(o.value * o.scale_factor) OVER calendar_year
       END AS period_value
FROM observation o
JOIN dim_series s USING (series_id)
WHERE s.accumulation = 'year_to_date' AND o.value_status = 'reported'
WINDOW calendar_year AS (PARTITION BY o.series_id, year(o.period_date) ORDER BY o.period_date);
COMMENT ON VIEW v_year_to_date_period IS 'Values of the periods themselves for series published as sums since the start of the year (dim_series.accumulation = year_to_date): period_value is the year-to-date value less that of the previous period of the same year, or the value itself in the first period of the year; NULL when the previous period is missing. A negative period_value is legitimate for a signed flow (flow_sign), such as a profit that turns into a loss, and doubtful for a non_negative one.';

CREATE VIEW v_series_hierarchy AS
WITH RECURSIVE path AS (
    SELECT series_id, series_id AS root_series_id, 0 AS depth,
           label_en AS path_en, label_hy AS path_hy, label_ru AS path_ru
    FROM dim_series
    WHERE parent_series_id IS NULL
    UNION ALL
    SELECT s.series_id, p.root_series_id, p.depth + 1,
           p.path_en || ' > ' || s.label_en, p.path_hy || ' > ' || s.label_hy, p.path_ru || ' > ' || s.label_ru
    FROM dim_series s
    JOIN path p ON s.parent_series_id = p.series_id
)
SELECT s.series_id, s.dataset_id, s.table_key, s.frequency, s.unit_code, s.row_index,
       s.parent_series_id, s.hierarchy_breakdown AS breakdown, s.hierarchy_sign AS sign,
       s.hierarchy_level, s.is_aggregate, path.root_series_id,
       s.label_en, s.label_hy, s.label_ru, path.path_en, path.path_hy, path.path_ru,
       b.periods_checked, b.periods_matched
FROM dim_series s
JOIN path USING (series_id)
LEFT JOIN series_breakdown b ON b.parent_series_id = s.parent_series_id AND b.breakdown = s.hierarchy_breakdown;
COMMENT ON VIEW v_series_hierarchy IS 'Inferred additive hierarchy of generic series with the full label path in three languages (for example Assets > Direct investment in the international investment position) and the evidence of the breakdown the series belongs to. Children of one breakdown sum, with their sign, to the parent.';

CREATE VIEW v_latest_observation AS
SELECT * EXCLUDE (position)
FROM (
    SELECT *, row_number() OVER (
        PARTITION BY origin, dataset_id, series_id, comparison_code
        ORDER BY observation_date DESC NULLS LAST, period_label DESC
    ) AS position
    FROM v_observation
)
WHERE position = 1;
COMMENT ON VIEW v_latest_observation IS 'Latest period for every logical series and comparison basis; endpoints may differ by series. value_status shows whether the latest value is an edge zero or implausible.';

CREATE VIEW v_observation_lineage AS
SELECT 'generic' AS origin, o.observation_id, src.file_id, src.lang, src.format, src.source_section,
       src.source_label, src.source_period, src.source_value, src.value_difference,
       f.url, f.local_path, f.sha256
FROM observation o
JOIN observation_source src USING (observation_id)
JOIN meta_file f USING (file_id)
UNION ALL
SELECT 'pricemon' AS origin, p.observation_id, src.file_id, src.lang, src.ext, src.source_section,
       src.source_label, CAST(p.observation_date AS VARCHAR), src.source_value,
       src.value_difference, f.url, 'vendor/arm-cba-pricemon/' || f.local_path AS local_path, f.sha256
FROM price.price_observation p
JOIN price.observation_source src USING (observation_id)
JOIN price.meta_file f USING (file_id)
UNION ALL
SELECT 'propmon' AS origin, p.observation_id, src.file_id, m.source_lang, m.format, NULL,
       s.label_en, CAST(p.period_date AS VARCHAR), src.source_value,
       src.source_value - p.value, m.url, 'vendor/arm-cba-propmon/' || m.local_path AS local_path, m.sha256
FROM property.observation p
JOIN property.observation_source src USING (observation_id)
JOIN property.meta_file m USING (file_id)
JOIN property.dim_series s ON s.series_id = p.series_id;
COMMENT ON VIEW v_observation_lineage IS 'Cross-project source-value lineage, source URLs, local paths and checksums.';

CREATE VIEW v_language_difference AS
SELECT s.dataset_id, s.table_key, s.series_id, s.label_en, s.unit_code, o.observation_id, o.period_date, o.period_label,
       o.value, src.lang AS other_lang, src.source_value AS other_value, src.value_difference,
       src.value_difference / nullif(abs(o.value), 0) AS relative_difference,
       src.file_id AS other_file_id, src.source_section AS other_source_section
FROM observation_source src
JOIN observation o USING (observation_id)
JOIN dim_series s USING (series_id)
WHERE s.source_kind <> 'bulletin'
  AND abs(src.value_difference) > 1e-9 * greatest(1, abs(o.value));
COMMENT ON VIEW v_language_difference IS 'Values on which the English and Armenian versions of a source disagree: value is the canonical (usually English) value, other_value the value of the other language version and value_difference = other_value - value. Statistical overview revisions between editions are excluded; see docs/en/data_quality.md, Differences between language versions.';

CREATE VIEW v_cross_section_difference AS
WITH compared AS (
    SELECT m.series_id, m.other_series_id, a.period_date, a.period_label,
           a.observation_id, a.value * a.scale_factor AS value_in_unit, a.value_status,
           b.observation_id AS other_observation_id, b.value * b.scale_factor AS other_value_in_unit,
           b.value_status AS other_value_status,
           least(decimal_places(a.value) - CAST(round(log10(a.scale_factor)) AS INTEGER),
                 decimal_places(b.value) - CAST(round(log10(b.scale_factor)) AS INTEGER)) AS places
    FROM series_match m
    JOIN observation a ON a.series_id = m.series_id
    JOIN observation b ON b.series_id = m.other_series_id AND b.period_date = a.period_date
    WHERE a.value_status IN ('reported', 'source_error') AND b.value_status IN ('reported', 'source_error')
)
SELECT s.dataset_id, s.table_key, c.series_id, s.label_en, s.unit_code, c.period_date, c.period_label,
       c.observation_id, c.value_in_unit, c.value_status,
       t.dataset_id AS other_dataset_id, t.table_key AS other_table_key, c.other_series_id, t.label_en AS other_label_en,
       c.other_observation_id, c.other_value_in_unit, c.other_value_status,
       c.other_value_in_unit - c.value_in_unit AS value_difference,
       (c.other_value_in_unit - c.value_in_unit) / nullif(abs(c.value_in_unit), 0) AS relative_difference
FROM compared c
JOIN dim_series s ON s.series_id = c.series_id
JOIN dim_series t ON t.series_id = c.other_series_id
WHERE NOT values_agree(c.value_in_unit, c.other_value_in_unit, c.places);
COMMENT ON VIEW v_cross_section_difference IS 'Periods in which two sections that publish the same indicator (series_match) disagree by more than one unit of the last decimal place of the less precise value and more than a millionth of the value. Values are in the unit of each series (value * scale_factor); value_difference = other_value_in_unit - value_in_unit. A value_status of source_error marks a side documented as wrong; otherwise neither section is known to be right (often one of them carries a later revision). See docs/en/data_quality.md, Errors of the source.';

CREATE VIEW v_repo_daily AS
SELECT operation_date, currency,
       count(*) AS records,
       sum(deals) AS deals,
       sum(nominal_value) AS nominal_value,
       sum(turnover_value) AS turnover_value,
       sum(rate_weighted_average * turnover_value) / nullif(sum(turnover_value), 0) AS rate_weighted_average,
       min(rate_minimum) AS rate_minimum,
       max(rate_maximum) AS rate_maximum,
       sum(term_days * turnover_value) / nullif(sum(turnover_value), 0) AS term_days_weighted_average
FROM repo_operation
GROUP BY operation_date, currency;
COMMENT ON VIEW v_repo_daily IS 'Daily REPO market totals by currency, derived from repo_operation: amounts in AMD equivalent, rates and terms weighted by turnover.';

CREATE VIEW v_market_daily AS
SELECT market, operation_date, currency,
       count(*) AS records,
       sum(deals) AS deals,
       sum(nominal_value) AS nominal_value,
       sum(amount) AS amount,
       sum(amount_amd) AS amount_amd,
       sum(rate_weighted_average * coalesce(amount_amd, amount))
           / nullif(sum(coalesce(amount_amd, amount)) FILTER (WHERE rate_weighted_average IS NOT NULL), 0)
           AS rate_weighted_average,
       min(coalesce(rate_minimum, rate_weighted_average)) AS rate_minimum,
       max(coalesce(rate_maximum, rate_weighted_average)) AS rate_maximum,
       sum(term_days * coalesce(amount_amd, amount))
           / nullif(sum(coalesce(amount_amd, amount)) FILTER (WHERE term_days IS NOT NULL), 0)
           AS term_days_weighted_average
FROM market_operation
GROUP BY market, operation_date, currency;
COMMENT ON VIEW v_market_daily IS 'Daily totals of market_operation by market and currency; rates and terms are weighted by the AMD amount (bonds, swaps) or by the amount in the operation currency (interbank loans).';

CREATE VIEW v_file_coverage AS
WITH normalized AS (
    SELECT file_id, 'observation' AS target FROM observation_source
    UNION SELECT source_file_id, 'observation' FROM dim_series
    UNION SELECT file_id, 'repo_operation' FROM repo_operation
    UNION SELECT hy_file_id, 'repo_operation' FROM repo_operation WHERE hy_file_id IS NOT NULL
    UNION SELECT en_file_id, 'market_operation' FROM market_operation WHERE en_file_id IS NOT NULL
    UNION SELECT hy_file_id, 'market_operation' FROM market_operation WHERE hy_file_id IS NOT NULL
), targets AS (
    SELECT file_id, string_agg(DISTINCT target, ', ' ORDER BY target) AS normalized_into
    FROM normalized GROUP BY file_id
), extraction AS (
    SELECT file_id, string_agg(extractor || ':' || status, ', ' ORDER BY extractor) AS extraction
    FROM meta_extraction GROUP BY file_id
)
SELECT f.file_id, f.section_id, f.lang, f.file_kind, f.format, f.original_filename, f.title,
       f.status AS download_status, e.extraction, t.normalized_into,
       CASE WHEN f.status <> 'ok' THEN 'not_downloaded'
            WHEN t.normalized_into IS NOT NULL THEN 'normalized'
            WHEN f.file_kind = 'data_export' AND d.duplicate_of IS NOT NULL THEN 'duplicate_section'
            WHEN f.file_kind = 'data_export' AND f.format IN ('xlsx', 'xml') THEN 'export_copy'
            WHEN f.format IN ('pdf', 'doc', 'docx') THEN 'text_only'
            ELSE 'raw_only' END AS coverage
FROM meta_file f
LEFT JOIN extraction e USING (file_id)
LEFT JOIN targets t USING (file_id)
LEFT JOIN dim_dataset d ON d.dataset_id = 'cba_' || f.section_id::VARCHAR;
COMMENT ON VIEW v_file_coverage IS 'How far every catalogued file is processed. coverage: normalized (feeds observation or an operation table), duplicate_section (byte-identical export of another section), export_copy (XLSX/XML copy of a normalized JSON export), text_only (PDF/Word text), raw_only (workbook cells kept in raw_xlsx_cell but not normalized), not_downloaded.';

CREATE VIEW v_translation_memory AS
SELECT hy,
       max(en_official) AS en_official,
       max(en) AS en,
       max(ru) AS ru,
       max(method) AS method,
       max(model) AS model,
       max(reviewed::INTEGER)::BOOLEAN AS reviewed
FROM translation
GROUP BY hy;
COMMENT ON VIEW v_translation_memory IS 'One trilingual translation-memory row per distinct Armenian source string.';

CREATE VIEW v_workbook_text AS
SELECT c.file_id, c.sheet_index, c.row_num, c.col_num, c.cell_ref,
       c.value_text AS text_hy, t.en_official, t.en AS text_en, t.ru AS text_ru,
       f.url, f.local_path
FROM raw_xlsx_cell c
JOIN v_translation_memory t ON t.hy = trim(regexp_replace(c.value_text, '[[:space:]]+', ' ', 'g'))
JOIN meta_file f USING (file_id);
COMMENT ON VIEW v_workbook_text IS 'Armenian workbook text cells joined to trilingual translations with cell and file lineage.';

CREATE VIEW v_document_text AS
SELECT d.file_id, d.unit_index, d.raw_text AS text_hy,
       t.en_official, t.en AS text_en, t.ru AS text_ru, f.url, f.local_path
FROM raw_document_text d
JOIN v_translation_memory t ON t.hy = trim(regexp_replace(d.raw_text, '[[:space:]]+', ' ', 'g'))
JOIN meta_file f USING (file_id);
COMMENT ON VIEW v_document_text IS 'Armenian DOC/DOCX text units joined to trilingual translations and source lineage.';

CREATE VIEW v_translation_required AS
SELECT text_id, text_type, source_key, hy, en_official
FROM source_text
WHERE text_type IN ('page_title', 'page_note', 'file_title', 'series_label', 'table_title', 'document_text')
   OR (
       text_type = 'pdf_text'
       AND EXISTS (
           SELECT 1 FROM meta_file f
           WHERE f.file_id = split_part(source_text.source_key, '/', 1)
             AND f.section_id IN (171, 330, 225, 138, 231)
       )
   );
COMMENT ON VIEW v_translation_required IS 'Analytical labels, notes and methodology requiring English/Russian translation; full PDF/workbook prose remains optional and preserved in Armenian.';

CREATE VIEW v_translation_coverage AS
SELECT t.text_type,
       count(*) AS source_strings,
       count(t.en_official) AS official_english,
       count(tr.en) AS english_complete,
       count(tr.ru) AS russian_complete,
       count(*) FILTER (tr.reviewed) AS human_reviewed
FROM v_translation_required t
LEFT JOIN translation tr USING (text_id)
GROUP BY t.text_type
ORDER BY t.text_type;
