INSERT INTO qc_summary
SELECT * FROM (
    SELECT 'source_download_failures' AS check_name,
           CASE WHEN count(*) = 0 THEN 'OK' ELSE 'WARN' END AS status,
           count(*)::VARCHAR || ' catalogued files could not be downloaded; see meta_file.error' AS details
    FROM meta_file WHERE status <> 'ok'
    UNION ALL
    SELECT 'generic_observations', CASE WHEN count(*) > 0 THEN 'OK' ELSE 'ERROR' END,
           count(*)::VARCHAR || ' canonical observations' FROM observation
    UNION ALL
    SELECT 'generic_exports_without_rows', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'WARN' END,
           count(*)::VARCHAR || ' English JSON exports with no normalized series'
    FROM meta_file f
    WHERE f.file_kind = 'data_export' AND f.lang = 'en' AND f.format = 'json' AND f.status = 'ok'
      AND NOT EXISTS (SELECT 1 FROM dim_series s WHERE s.dataset_id = 'cba_' || f.section_id::VARCHAR)
      AND NOT EXISTS (SELECT 1 FROM dim_dataset d WHERE d.dataset_id = 'cba_' || f.section_id::VARCHAR
                                                    AND d.duplicate_of IS NOT NULL)
    UNION ALL
    SELECT 'duplicate_export_sections', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'WARN' END,
           count(*)::VARCHAR || ' sections publish a byte-identical copy of another section''s export ('
           || coalesce(string_agg(dataset_id || ' = ' || duplicate_of, ', ' ORDER BY dataset_id), '')
           || '); normalized once, see dim_dataset.duplicate_of'
    FROM dim_dataset WHERE duplicate_of IS NOT NULL
    UNION ALL
    SELECT 'unresolved_duplicate_exports', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ERROR' END,
           count(*)::VARCHAR || ' groups of byte-identical English JSON exports normalized more than once'
    FROM (
        SELECT f.sha256 FROM meta_file f
        JOIN dim_dataset d ON d.dataset_id = 'cba_' || f.section_id::VARCHAR
        WHERE f.file_kind = 'data_export' AND f.lang = 'en' AND f.format = 'json' AND f.status = 'ok'
          AND d.duplicate_of IS NULL
        GROUP BY f.sha256 HAVING count(*) > 1
    )
    UNION ALL
    SELECT 'workbook_tables', CASE WHEN count(*) FILTER (WHERE status <> 'ok') = 0 THEN 'OK' ELSE 'WARN' END,
           count(*) FILTER (WHERE status = 'ok')::VARCHAR || ' of ' || count(*)::VARCHAR
           || ' declared workbook tables normalized into ' || coalesce(sum(series), 0)::VARCHAR || ' series; '
           || coalesce(sum(hy_matched), 0)::VARCHAR || ' matched to Armenian workbooks'
           || coalesce('; failed: ' || string_agg(table_key || ' (' || error || ')', ', ') FILTER (WHERE status <> 'ok'), '')
    FROM meta_workbook_table
    UNION ALL
    SELECT 'generic_series_semantics', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ERROR' END,
           count(*)::VARCHAR || ' generic series without a recognised frequency or measure; extend series_meta.py'
    FROM dim_series WHERE frequency IS NULL OR measure_code IS NULL
    UNION ALL
    SELECT 'generic_series_units', CASE WHEN count(*) FILTER (WHERE unit_code IS NULL) = 0 THEN 'OK' ELSE 'WARN' END,
           count(*) FILTER (WHERE unit_code IS NULL)::VARCHAR || ' generic series without unit and scale; '
           || count(*) FILTER (WHERE unit_basis = 'label')::VARCHAR || ' from source labels, '
           || count(*) FILTER (WHERE unit_basis = 'cross_check')::VARCHAR || ' by cross-check, '
           || count(*) FILTER (WHERE unit_basis = 'inferred')::VARCHAR || ' inferred (data/metadata/unit_rules.csv)'
    FROM dim_series
    UNION ALL
    SELECT 'unknown_unit_codes', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ERROR' END,
           count(*)::VARCHAR || ' unit codes used in v_observation but missing from dim_unit'
    FROM (SELECT DISTINCT unit_code FROM v_observation WHERE unit_code IS NOT NULL) v
    WHERE NOT EXISTS (SELECT 1 FROM dim_unit u WHERE u.unit_code = v.unit_code)
    UNION ALL
    SELECT 'edge_zero_observations', CASE WHEN count(*) FILTER (WHERE value_status <> 'reported') = 0 THEN 'OK' ELSE 'WARN' END,
           count(*) FILTER (WHERE value_status = 'leading_zero')::VARCHAR || ' leading zeros, '
           || count(*) FILTER (WHERE value_status = 'trailing_zero')::VARCHAR || ' trailing zeros and '
           || count(*) FILTER (WHERE value_status = 'all_zero_series')::VARCHAR || ' values of all-zero series flagged in observation.value_status'
    FROM observation
    UNION ALL
    SELECT 'unified_observation_keys', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ERROR' END,
           count(*)::VARCHAR || ' duplicate (origin, series, comparison, date) keys in v_observation'
    FROM (SELECT 1 FROM v_observation GROUP BY origin, series_id, comparison_code, observation_date, period_label HAVING count(*) > 1)
    UNION ALL
    SELECT 'unpaired_armenian_exports', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'WARN' END,
           count(*)::VARCHAR || ' English JSON exports without an Armenian JSON counterpart'
    FROM meta_file e
    WHERE e.file_kind = 'data_export' AND e.lang = 'en' AND e.format = 'json' AND e.status = 'ok'
      AND NOT EXISTS (
          SELECT 1 FROM meta_file h WHERE h.file_kind = 'data_export' AND h.section_id = e.section_id
            AND h.lang = 'hy' AND h.format = 'json' AND h.status = 'ok'
      )
    UNION ALL
    SELECT 'generic_series', CASE WHEN count(*) > 0 THEN 'OK' ELSE 'ERROR' END,
           count(*)::VARCHAR || ' series in ' || count(DISTINCT dataset_id)::VARCHAR || ' datasets' FROM dim_series
    UNION ALL
    SELECT 'source_cell_lineage', CASE WHEN count(*) > 0 THEN 'OK' ELSE 'ERROR' END,
           count(*)::VARCHAR || ' generic value-level source links' FROM observation_source
    UNION ALL
    SELECT 'cross_language_value_mismatch',
           CASE WHEN count(*) = 0 THEN 'OK' ELSE 'WARN' END,
           count(*)::VARCHAR || ' values differing by more than 1e-8'
    FROM observation_source WHERE abs(value_difference) > 1e-8
    UNION ALL
    SELECT 'translation_english', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'WARN' END,
           count(*)::VARCHAR || ' Armenian source strings awaiting English translation'
    FROM v_translation_required t LEFT JOIN translation tr USING (text_id) WHERE tr.en IS NULL
    UNION ALL
    SELECT 'translation_russian', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'WARN' END,
           count(*)::VARCHAR || ' Armenian source strings awaiting Russian translation'
    FROM v_translation_required t LEFT JOIN translation tr USING (text_id) WHERE tr.ru IS NULL
    UNION ALL
    SELECT 'source_extraction_failures', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'WARN' END,
           count(*)::VARCHAR || ' files with parser errors; see meta_extraction.error'
    FROM meta_extraction WHERE status = 'error'
    UNION ALL
    SELECT 'raw_workbook_cells', CASE WHEN count(*) > 0 THEN 'OK' ELSE 'WARN' END,
           count(*)::VARCHAR || ' preserved workbook cells' FROM raw_xlsx_cell
    UNION ALL
    SELECT 'raw_pdf_pages', CASE WHEN count(*) > 0 THEN 'OK' ELSE 'WARN' END,
           count(*)::VARCHAR || ' extracted PDF pages' FROM raw_pdf_page
    UNION ALL
    SELECT 'raw_word_documents', CASE WHEN count(*) > 0 THEN 'OK' ELSE 'WARN' END,
           count(*)::VARCHAR || ' extracted DOC/DOCX text units' FROM raw_document_text
    UNION ALL
    SELECT 'integrated_price_observations', CASE WHEN count(*) > 0 THEN 'OK' ELSE 'ERROR' END,
           count(*)::VARCHAR || ' observations imported from arm-cba-pricemon' FROM price.price_observation
    UNION ALL
    SELECT 'integrated_property_observations', CASE WHEN count(*) > 0 THEN 'OK' ELSE 'ERROR' END,
           count(*)::VARCHAR || ' observations imported from arm-cba-propmon' FROM property.observation
    UNION ALL
    SELECT 'integrated_project_qc', CASE WHEN count(*) = 2 THEN 'OK' ELSE 'ERROR' END,
           count(*)::VARCHAR || ' vendored source databases verified with no ERROR quality checks' FROM integration_manifest
    UNION ALL
    SELECT 'duplicate_observation_keys', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ERROR' END,
           count(*)::VARCHAR || ' duplicate observation identifiers'
    FROM (SELECT observation_id FROM observation GROUP BY observation_id HAVING count(*) > 1)
);
