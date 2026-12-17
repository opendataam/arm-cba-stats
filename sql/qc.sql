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
    SELECT 'market_operations',
           CASE WHEN count(*) FILTER (WHERE status <> 'ok' OR operations = 0) = 0 AND sum(daily_differences) = 0
                THEN 'OK' ELSE 'WARN' END,
           coalesce(sum(operations), 0)::VARCHAR || ' operations ('
           || coalesce(string_agg(market || ' ' || operations::VARCHAR, ', ' ORDER BY market), '') || '); '
           || coalesce(sum(matched), 0)::VARCHAR || ' matched to the other language, '
           || coalesce(sum(unmatched_other), 0)::VARCHAR || ' rows of the other language split or labelled differently, '
           || coalesce(sum(daily_differences), 0)::VARCHAR || ' day-currency totals differing between the languages'
           || coalesce('; failed: ' || string_agg(market || ' (' || error || ')', ', ') FILTER (WHERE status <> 'ok'), '')
    FROM meta_market_table
    UNION ALL
    SELECT 'unnormalized_workbooks', CASE WHEN sum(files) IS NULL THEN 'OK' ELSE 'WARN' END,
           coalesce(sum(files), 0)::VARCHAR || ' downloaded workbooks in ' || count(*)::VARCHAR
           || ' sections are kept only as raw cells, not normalized'
           || coalesce(' (sections ' || string_agg(section_id::VARCHAR, ', ' ORDER BY section_id) || ')', '')
           || '; see v_file_coverage'
    FROM (SELECT section_id, count(*) AS files FROM v_file_coverage
          WHERE coverage = 'raw_only' AND format IN ('xls', 'xlsx') GROUP BY section_id)
    UNION ALL
    SELECT 'scale_adjusted_observations', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'WARN' END,
           count(*)::VARCHAR || ' observations in ' || count(DISTINCT series_id)::VARCHAR
           || ' series were published at another scale than their unit; value_in_unit = value * scale_factor'
           || ' (data/metadata/scale_breaks.csv and scale rules of Statistical overview tables in bulletin.py)'
    FROM observation WHERE scale_factor <> 1
    UNION ALL
    SELECT 'bulletin_scale_conflicts', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'WARN' END,
           count(*)::VARCHAR || ' Statistical overview edition values differ from the chosen value by about 1000 times'
           || ' (an undeclared change of scale between editions; declare it in bulletin.py)'
    FROM observation_source src JOIN observation o USING (observation_id) JOIN dim_series s USING (series_id)
    WHERE s.source_kind = 'bulletin' AND o.value * o.scale_factor <> 0
      -- In either direction: the latest edition, which holds the chosen value, may be the one at the wrong scale.
      AND (abs((src.value_difference + o.value * o.scale_factor) / (o.value * o.scale_factor)) BETWEEN 700 AND 1400
           OR abs((src.value_difference + o.value * o.scale_factor) / (o.value * o.scale_factor))
              BETWEEN 1.0 / 1400 AND 1.0 / 700)
    UNION ALL
    SELECT 'unexplained_scale_breaks', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'WARN' END,
           count(DISTINCT series_id)::VARCHAR || ' series with a stable level shift of about 1000 times'
           || coalesce(' (' || string_agg(DISTINCT dataset_id, ', ') || ')', '')
           || '; document real scale breaks in data/metadata/scale_breaks.csv'
    FROM (
        SELECT o.series_id, s.dataset_id,
               median(o.value * o.scale_factor) OVER w_before AS level_before,
               min(o.value * o.scale_factor) OVER w_before AS min_before, max(o.value * o.scale_factor) OVER w_before AS max_before,
               count(*) OVER w_before AS n_before,
               median(o.value * o.scale_factor) OVER w_after AS level_after,
               min(o.value * o.scale_factor) OVER w_after AS min_after, max(o.value * o.scale_factor) OVER w_after AS max_after,
               count(*) OVER w_after AS n_after
        FROM observation o JOIN dim_series s USING (series_id)
        WHERE o.value_status = 'reported' AND o.value > 0
        WINDOW w_before AS (PARTITION BY o.series_id ORDER BY o.period_date ROWS BETWEEN 6 PRECEDING AND 1 PRECEDING),
               w_after AS (PARTITION BY o.series_id ORDER BY o.period_date ROWS BETWEEN CURRENT ROW AND 5 FOLLOWING)
    )
    WHERE n_before = 6 AND n_after = 6 AND max_before <= 2 * min_before AND max_after <= 2 * min_after
      AND (level_after / level_before BETWEEN 850 AND 1180 OR level_before / level_after BETWEEN 850 AND 1180)
    UNION ALL
    SELECT 'series_label_collisions', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'WARN' END,
           count(*)::VARCHAR || ' groups of series share dataset, table, frequency, measure, unit and English label'
           || ' (identical source rows); tell them apart by series_id and row_index'
    FROM (SELECT 1 FROM dim_series GROUP BY dataset_id, table_key, frequency, measure_code, unit_code, label_en
          HAVING count(*) > 1)
    UNION ALL
    SELECT 'series_hierarchy', CASE WHEN count(*) FILTER (WHERE periods_matched < 0.8 * periods_checked) > 0 THEN 'ERROR'
                                    WHEN count(*) FILTER (WHERE periods_matched < periods_checked) > 0 THEN 'WARN'
                                    ELSE 'OK' END,
           count(*)::VARCHAR || ' verified breakdowns of ' || count(DISTINCT parent_series_id)::VARCHAR
           || ' aggregates place ' || (SELECT count(*) FROM dim_series WHERE parent_series_id IS NOT NULL)::VARCHAR
           || ' series under a parent; ' || count(*) FILTER (WHERE periods_matched < periods_checked)::VARCHAR
           || ' do not add up in every checked period (source inconsistencies, lowest share '
           || coalesce(round(100 * min(periods_matched / periods_checked) FILTER (WHERE periods_checked > 0))::VARCHAR, '-')
           || '%); see series_breakdown'
    FROM series_breakdown
    UNION ALL
    SELECT 'repo_operations', CASE WHEN count(*) > 0 AND count(*) FILTER (WHERE hy_rate_difference > 1e-8) = 0
                                   AND count(*) = count(hy_source_row) THEN 'OK' ELSE 'WARN' END,
           count(*)::VARCHAR || ' REPO operation records on ' || count(DISTINCT operation_date)::VARCHAR || ' days; '
           || count(hy_source_row)::VARCHAR || ' matched to the Armenian workbook, '
           || count(*) FILTER (WHERE hy_rate_difference > 1e-8)::VARCHAR || ' with rate differences'
    FROM repo_operation
    UNION ALL
    SELECT 'generic_series_semantics', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ERROR' END,
           count(*)::VARCHAR || ' generic series without a recognised frequency or measure; extend series_meta.py'
    FROM dim_series WHERE frequency IS NULL OR measure_code IS NULL
    UNION ALL
    SELECT 'generic_series_units', CASE WHEN count(*) FILTER (WHERE unit_code IS NULL) = 0 THEN 'OK' ELSE 'WARN' END,
           count(*) FILTER (WHERE unit_code IS NULL)::VARCHAR || ' generic series without unit and scale; '
           || count(*) FILTER (WHERE unit_basis = 'label')::VARCHAR || ' from source labels, '
           || count(*) FILTER (WHERE unit_basis = 'cross_check')::VARCHAR || ' by cross-check, '
           || count(*) FILTER (WHERE unit_basis = 'inferred')::VARCHAR || ' inferred, '
           || count(*) FILTER (WHERE unit_basis = 'correction')::VARCHAR || ' corrected against a wrong label (data/metadata/unit_rules.csv)'
    FROM dim_series
    UNION ALL
    SELECT 'unknown_unit_codes', CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ERROR' END,
           count(*)::VARCHAR || ' unit codes used in v_observation but missing from dim_unit'
    FROM (SELECT DISTINCT unit_code FROM v_observation WHERE unit_code IS NOT NULL) v
    WHERE NOT EXISTS (SELECT 1 FROM dim_unit u WHERE u.unit_code = v.unit_code)
    UNION ALL
    SELECT 'edge_zero_observations',
           CASE WHEN count(*) FILTER (WHERE value_status IN ('leading_zero', 'trailing_zero', 'all_zero_series')) = 0
                THEN 'OK' ELSE 'WARN' END,
           count(*) FILTER (WHERE value_status = 'leading_zero')::VARCHAR || ' leading zeros, '
           || count(*) FILTER (WHERE value_status = 'trailing_zero')::VARCHAR || ' trailing zeros and '
           || count(*) FILTER (WHERE value_status = 'all_zero_series')::VARCHAR || ' values of all-zero series flagged in observation.value_status'
    FROM observation
    UNION ALL
    SELECT 'year_to_date_series',
           CASE WHEN (SELECT count(*) FROM v_year_to_date_period WHERE period_value < 0 AND flow_sign = 'non_negative') = 0
                THEN 'OK' ELSE 'WARN' END,
           count(*)::VARCHAR || ' series (' || coalesce(string_agg(DISTINCT dataset_id, ', '), '')
           || ') are published as sums since the start of the year (dim_series.accumulation); '
           || (SELECT count(*) FROM v_year_to_date_period WHERE period_value < 0 AND flow_sign = 'non_negative')::VARCHAR
           || ' period values derived in v_year_to_date_period are negative although the flow cannot be'
           || coalesce((SELECT ' (' || string_agg(item, '; ' ORDER BY item) || ')'
                        FROM (SELECT table_key || ' ' || label_en || ': ' || string_agg(period_label, ', ' ORDER BY period_date) AS item
                              FROM v_year_to_date_period WHERE period_value < 0 AND flow_sign = 'non_negative'
                              GROUP BY table_key, label_en)), '')
           || ', and ' || (SELECT count(*) FROM v_year_to_date_period WHERE period_value < 0 AND flow_sign = 'signed')::VARCHAR
           || ' values of signed flows (profits, losses, net provisions) are negative'
    FROM dim_series WHERE accumulation = 'year_to_date'
    UNION ALL
    SELECT 'label_corrections', 'OK',
           count(*)::VARCHAR || ' series labels corrected where CBA labels the row wrongly in its own sources'
           || coalesce(' (' || string_agg(dataset_id, ', ') || '); see dim_series.label_note', '')
    FROM dim_series WHERE label_note IS NOT NULL
    UNION ALL
    SELECT 'implausible_values',
           CASE WHEN count(*) = 0 THEN 'OK' ELSE 'WARN' END,
           count(*) FILTER (WHERE o.value_status = 'implausible_spike')::VARCHAR || ' isolated spikes (of them '
           || count(*) FILTER (WHERE o.value_status = 'implausible_spike' AND u.value_kind IN ('monetary_amount', 'count'))::VARCHAR
           || ' tenfold jumps of amounts or counts) in '
           || count(DISTINCT o.series_id) FILTER (WHERE o.value_status = 'implausible_spike')::VARCHAR || ' series ('
           || coalesce(string_agg(DISTINCT s.dataset_id, ', ' ORDER BY s.dataset_id) FILTER (WHERE o.value_status = 'implausible_spike'), '')
           || ') and ' || count(*) FILTER (WHERE o.value_status = 'implausible_zero')::VARCHAR
           || ' zero exchange rates or index levels flagged in observation.value_status; the published value is kept'
    FROM observation o JOIN dim_series s USING (series_id) LEFT JOIN dim_unit u USING (unit_code)
    WHERE o.value_status IN ('implausible_spike', 'implausible_zero')
    UNION ALL
    SELECT 'implausible_operation_rates',
           CASE WHEN count(*) = 0 THEN 'OK' ELSE 'WARN' END,
           count(*)::VARCHAR || ' market and REPO operations with a negative rate, a rate above 50% or a weighted average'
           || ' outside the minimum and maximum'
           || coalesce(' (' || string_agg(DISTINCT kind || ' ' || currency, ', ') || ')', '')
    FROM (SELECT market AS kind, currency, rate_weighted_average, rate_minimum, rate_maximum FROM market_operation
          UNION ALL
          SELECT 'repo', currency, rate_weighted_average, rate_minimum, rate_maximum FROM repo_operation)
    WHERE least(rate_weighted_average, rate_minimum, rate_maximum) < 0
       OR greatest(rate_weighted_average, rate_minimum, rate_maximum) > 50
       OR rate_weighted_average < rate_minimum - 1e-9 OR rate_weighted_average > rate_maximum + 1e-9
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
           CASE WHEN sum(n) IS NULL THEN 'OK' ELSE 'WARN' END,
           coalesce(sum(n), 0)::VARCHAR || ' values on which the English and Armenian versions differ by more than 1e-9 of'
           || ' their magnitude' || coalesce(' (' || string_agg(dataset_id || ' ' || n::VARCHAR, ', ' ORDER BY n DESC, dataset_id)
           || '); see v_language_difference', '')
    FROM (SELECT dataset_id, count(*) AS n FROM v_language_difference GROUP BY dataset_id)
    UNION ALL
    SELECT 'workbook_values_without_armenian',
           CASE WHEN sum(n) IS NULL THEN 'OK' ELSE 'WARN' END,
           coalesce(sum(n), 0)::VARCHAR || ' workbook values have no Armenian counterpart to check them against (an'
           || ' Armenian sheet or column that is missing or cannot be paired)'
           || coalesce(' (' || string_agg(dataset_id || ' ' || n::VARCHAR || ' in ' || periods::VARCHAR || ' periods', ', '
                                          ORDER BY n DESC, dataset_id) || ')', '')
    FROM (SELECT dataset_id, count(*) AS n, count(DISTINCT period_date) AS periods
          FROM (SELECT s.dataset_id, o.period_date
                FROM observation o JOIN dim_series s USING (series_id) JOIN observation_source src USING (observation_id)
                WHERE s.source_kind = 'workbook'
                GROUP BY s.dataset_id, o.period_date, o.observation_id
                HAVING NOT bool_or(src.lang = 'hy'))
          GROUP BY dataset_id)
    UNION ALL
    SELECT 'bulletin_revisions', 'OK',
           count(DISTINCT o.observation_id)::VARCHAR || ' of ' || (SELECT count(*) FROM observation JOIN dim_series USING (series_id)
                                                                  WHERE source_kind = 'bulletin')::VARCHAR
           || ' Statistical overview observations were revised between monthly editions; the latest edition is kept'
           || ' and every edition remains in observation_source (a value counts only beyond the rounding of the'
           || ' digits a PDF edition prints or a workbook edition stores)'
    FROM observation_source src JOIN observation o USING (observation_id) JOIN dim_series s USING (series_id)
    WHERE s.source_kind = 'bulletin' AND abs(src.value_difference) > 1e-8
      AND NOT (src.format = 'pdf' AND abs(src.value_difference)
               <= 0.5 * power(10, -length(split_part(src.source_value_text, '.', 2))) + 1e-9)
      -- Most workbook editions store tables 8.2, 8.4 and 8.6 in whole units, two editions with decimals. The rounding
      -- is scaled by the edition's scale factor: the source value times it is the canonical value plus the difference.
      AND NOT (src.format = 'xlsx' AND src.source_value <> 0 AND src.source_value_text NOT LIKE '%e%'
               AND abs(src.value_difference)
                   <= 0.5 * power(10, -length(rtrim(split_part(src.source_value_text, '.', 2), '0')))
                      * abs((o.value * o.scale_factor + src.value_difference) / src.source_value) + 1e-9)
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
    UNION ALL
    SELECT 'source_errors', 'OK',
           coalesce(sum(n), 0)::VARCHAR || ' values documented as published wrongly by CBA'
           || coalesce(' (' || string_agg(dataset_id || ' ' || n::VARCHAR, ', ' ORDER BY n DESC, dataset_id) || ')', '')
           || ': ' || coalesce(sum(flagged), 0)::VARCHAR || ' flagged source_error and '
           || coalesce(sum(n - flagged), 0)::VARCHAR || ' taken from the Armenian version where only the English one is wrong'
           || '; see the source_error table and data/metadata/source_errors.csv'
    FROM (SELECT s.dataset_id, count(*) AS n, count(*) FILTER (WHERE e.error_kind <> 'wrong_in_english') AS flagged
          FROM source_error e JOIN dim_series s USING (series_id) GROUP BY s.dataset_id)
    UNION ALL
    SELECT 'repeated_periods',
           CASE WHEN count(*) FILTER (WHERE series_documented < series_repeated) = 0 THEN 'OK' ELSE 'WARN' END,
           count(*)::VARCHAR || ' table columns repeat the previous period in at least half of their series, '
           || count(*) FILTER (WHERE series_documented = series_repeated)::VARCHAR
           || ' of them documented in data/metadata/source_errors.csv'
           || coalesce('; not documented: ' || string_agg(dataset_id || ' ' || table_key || ' ' || strftime(period_date, '%Y-%m-%d')
                                                          || ' (' || series_repeated::VARCHAR || ' of ' || series_compared::VARCHAR || ')',
                                                          ', ' ORDER BY dataset_id, period_date)
                                               FILTER (WHERE series_documented < series_repeated), '')
           || '; see repeated_period'
    FROM repeated_period
    UNION ALL
    SELECT 'cross_section_value_mismatch',
           CASE WHEN coalesce(sum(n) FILTER (WHERE NOT documented), 0) = 0 THEN 'OK' ELSE 'WARN' END,
           coalesce(sum(n), 0)::VARCHAR || ' values differ between two sections that publish the same indicator ('
           || (SELECT count(*) FROM series_match)::VARCHAR || ' pairs of series in series_match), '
           || coalesce(sum(n) FILTER (WHERE documented), 0)::VARCHAR || ' of them where a side is flagged source_error'
           || coalesce('; not documented: ' || string_agg(pair || ' ' || n::VARCHAR, ', ' ORDER BY n DESC, pair)
                                               FILTER (WHERE NOT documented), '')
           || '; see v_cross_section_difference'
    FROM (SELECT dataset_id || '/' || other_dataset_id AS pair,
                 'source_error' IN (value_status, other_value_status) AS documented, count(*) AS n
          FROM v_cross_section_difference GROUP BY ALL)
);
