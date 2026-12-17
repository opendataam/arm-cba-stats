# Data dictionary

Generated from the DuckDB catalog after the final build. Imported specialist objects retain their source-project column names; see their vendored documentation for full semantics.

## `main.dim_dataset`

Type: `BASE TABLE`. Top-level CBA statistical datasets and the two integrated specialist projects.

| Column | Type | Nullable | Description |
|---|---|---|---|
| dataset_id | VARCHAR | False | — |
| section_id | INTEGER | False | — |
| title_hy | VARCHAR | True | — |
| title_en | VARCHAR | True | — |
| title_ru | VARCHAR | True | — |
| source_url | VARCHAR | False | — |
| integration | VARCHAR | False | — |
| duplicate_of | VARCHAR | True | Canonical dataset whose complete export is byte-identical to this section's export. Series are normalized once, under the canonical dataset; NULL for canonical datasets. |

## `main.dim_series`

Type: `BASE TABLE`. Long-format generic series from complete CBA exports and selected CBA workbooks, with explicit frequency, measure and unit; translated labels are presentation fields.

| Column | Type | Nullable | Description |
|---|---|---|---|
| series_id | VARCHAR | False | Content-based identifier cba_<section>_<frequency>_<measure>_<hash>. The hash covers the section, the export table label (or the declared workbook table key), the normalized English row label and its occurrence number among identical labels, so it does not shift when CBA inserts or reorders other rows. |
| dataset_id | VARCHAR | False | — |
| source_kind | VARCHAR | False | json_export: complete JSON export of a portal section; workbook: table declared in workbook_series.py and read from raw_xlsx_cell; bulletin: Armenian-only table of the monthly Statistical overview (section 261) declared in bulletin.py, merged over its editions. |
| source_file_id | VARCHAR | False | English source file (meta_file) of the series: the JSON export or the workbook. |
| table_key | VARCHAR | False | Stable key of the source table: export/<table label> for JSON exports, the declared key for workbook tables. With the label it distinguishes series that share a label, such as the NACE 1.1 and NACE 2 tables of section 307. |
| frequency | VARCHAR | True | daily, monthly, quarterly, annual or irregular, from the export table label. |
| measure_code | VARCHAR | True | value, weight, base_index or same_period_previous_year_cumulative, from the export table label. Also exposed as v_observation.comparison_code. |
| unit_code | VARCHAR | True | Unit and scale of published values; see dim_unit. NULL when neither the labels nor a documented rule establish them. |
| unit_basis | VARCHAR | True | label: stated in the English or Armenian source label; cross_check: equal to a labelled series of another section; inferred: magnitude evidence; correction: the label states a wrong unit, which the values disprove. Rules are in data/metadata/unit_rules.csv. |
| unit_note | VARCHAR | True | Evidence for a unit that the source labels do not state. |
| table_index | INTEGER | False | Position of the table in the source export, or the worksheet number of a workbook series (the order of the block when one sheet stacks several tables, as in sections 114, 116, 117 and 235). Source position only, not an identifier. |
| row_index | INTEGER | False | Position of the row in the source table (for workbooks: the row, or the column when periods run down the sheet); preserves the source ordering and its implicit hierarchy. Not an identifier. |
| label_hy | VARCHAR | True | — |
| label_en | VARCHAR | True | — |
| label_ru | VARCHAR | True | — |
| label_text_id | VARCHAR | True | — |
| table_label_hy | VARCHAR | True | — |
| table_label_en | VARCHAR | True | — |
| table_label_ru | VARCHAR | True | — |
| source_metadata | VARCHAR | True | — |
| parent_series_id | VARCHAR | True | Aggregate of the same table, frequency and unit of which this series is an additive component, inferred from the values (hierarchy.py): the parent equals the sum of its components in the checked periods. Evidence per breakdown is in series_breakdown. NULL for top-level series, for non-additive measures (rates, indices, shares) and for rows whose total could not be verified, such as rows of an incomplete breakdown or memorandum items. |
| hierarchy_breakdown | INTEGER | True | Breakdown of the parent that this component belongs to. 1 is the first breakdown; 2 and higher are alternative breakdowns of the same total listed by CBA (transport by type and by mode, the monetary base by sources and by uses). Sum the components of one breakdown only. |
| hierarchy_sign | INTEGER | True | +1 for a component that is added, -1 for one that is subtracted (imports in net exports, liabilities in the net investment position). NULL without a parent. |
| hierarchy_level | INTEGER | False | Depth below the top-level series of the inferred hierarchy: 0 for series without a parent. |
| is_aggregate | BOOLEAN | False | true when other series are verified components of this one. Exclude aggregates (or keep only one level) before summing series of a table. |
| accumulation | VARCHAR | True | year_to_date: each value is the sum since the start of the calendar year (the second quarter holds the first two quarters); v_year_to_date_period derives the values of the periods themselves. NULL: values of the period itself or a stock. Rules with evidence are in data/metadata/accumulation.csv. |
| flow_sign | VARCHAR | True | Sign the period values of a year-to-date flow may take, set by the same rules: non_negative for income, expenses, premiums and claims, signed for profits, losses, net provisions and net income. The year_to_date_series check warns about negative period values of non_negative flows only. NULL when accumulation is NULL. |
| label_note | VARCHAR | True | Why the labels differ from the published ones: CBA labels the row wrongly in its own sources (data/metadata/label_corrections.csv). The published labels stay in source_text and observation_source.source_label. |

## `main.dim_unit`

Type: `BASE TABLE`. Units of v_observation.unit_code for generic, price and property series. Values are stored as published; multiply by multiplier to express them in base_unit.

| Column | Type | Nullable | Description |
|---|---|---|---|
| unit_code | VARCHAR | False | — |
| base_unit | VARCHAR | True | — |
| multiplier | DOUBLE | True | Scale of a published value in base_unit: 1e6 for million, 1 for unscaled units, percentages and indices. |
| value_kind | VARCHAR | False | monetary_amount, exchange_rate, percentage, percentage_change, index_level, index_percent, count or ratio. |
| label_hy | VARCHAR | False | — |
| label_en | VARCHAR | False | — |
| label_ru | VARCHAR | False | — |

## `main.integration_manifest`

Type: `BASE TABLE`. Checksums and provenance for the vendored arm-cba-pricemon and arm-cba-propmon databases.

| Column | Type | Nullable | Description |
|---|---|---|---|
| project | VARCHAR | False | — |
| source_path | VARCHAR | False | — |
| integrated_path | VARCHAR | False | — |
| database_path | VARCHAR | False | — |
| database_sha256 | VARCHAR | False | — |
| integrated_at | TIMESTAMP WITH TIME ZONE | False | — |
| table_counts | VARCHAR | False | — |

## `main.market_operation`

Type: `BASE TABLE`. Operations of the secondary government-bond market (section 286, market government_bonds), the interbank credit market (290, interbank_loans) and FX swaps (292, fx_swaps): one row per source row of the canonical language version, with the other language matched by date, currency, counterparties, security, amounts, deals and term.

| Column | Type | Nullable | Description |
|---|---|---|---|
| operation_id | VARCHAR | False | — |
| market | VARCHAR | False | — |
| section_id | INTEGER | False | — |
| operation_date | DATE | False | — |
| currency | VARCHAR | False | — |
| counterparty_1 | VARCHAR | True | English counterparty category: side 1 of a bond deal, or Interbank/Other for swaps; _hy is the label as published in Armenian, _ru the Russian category name. |
| counterparty_1_hy | VARCHAR | True | — |
| counterparty_1_ru | VARCHAR | True | — |
| counterparty_2 | VARCHAR | True | — |
| counterparty_2_hy | VARCHAR | True | — |
| counterparty_2_ru | VARCHAR | True | — |
| isin | VARCHAR | True | — |
| maturity_date | DATE | True | — |
| term_days | INTEGER | True | Interbank loans: term in days. FX swaps: maturity in days. |
| nominal_value | DOUBLE | True | Bonds: nominal value of the securities in the bond currency. |
| amount | DOUBLE | True | Interbank loans: loan amount in units of the loan currency. FX swaps: spot-leg notional in the underlying currency. |
| amount_amd | DOUBLE | True | Bonds: turnover value in AMD. FX swaps: AMD equivalent of the spot leg. |
| deals | INTEGER | True | — |
| rate_weighted_average | DOUBLE | True | Weighted average rate (bond yield, loan or swap rate), percent per year. The workbooks store rates as Excel fractions formatted as percentages. |
| rate_maximum | DOUBLE | True | — |
| rate_minimum | DOUBLE | True | — |
| source_lang | VARCHAR | False | Language version whose rows make the table: en for interbank loans and swaps; hy for bonds, because the Armenian bond workbook starts in January 2025 and the English one in January 2026. |
| en_file_id | VARCHAR | True | — |
| en_source_row | INTEGER | True | — |
| hy_file_id | VARCHAR | True | — |
| hy_source_row | INTEGER | True | — |
| rate_difference | DOUBLE | True | Largest difference in percentage points between the rates of the matched English and Armenian rows; NULL if no row of the other language matched. |

## `main.meta_extraction`

Type: `BASE TABLE`. Parser outcome for every downloaded JSON, XLSX, XLS and PDF source; failures are explicit quality-check items.

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | False | — |
| extractor | VARCHAR | False | — |
| status | VARCHAR | False | — |
| n_items | BIGINT | False | — |
| error | VARCHAR | True | — |

## `main.meta_file`

Type: `BASE TABLE`. All complete data exports and linked documents, including failed-source diagnostics and SHA-256 checksums.

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | False | — |
| section_id | INTEGER | True | — |
| lang | VARCHAR | False | — |
| file_kind | VARCHAR | False | — |
| format | VARCHAR | False | — |
| title | VARCHAR | True | — |
| url | VARCHAR | False | — |
| requested_url | VARCHAR | True | — |
| original_filename | VARCHAR | True | — |
| media_type | VARCHAR | True | — |
| size_bytes | BIGINT | True | — |
| sha256 | VARCHAR | True | — |
| downloaded_at | TIMESTAMP WITH TIME ZONE | True | — |
| local_path | VARCHAR | False | — |
| status | VARCHAR | False | — |
| error | VARCHAR | True | — |

## `main.meta_file_page`

Type: `BASE TABLE`. Many-to-many lineage between downloaded files and every CBA page linking them.

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | False | — |
| page_id | VARCHAR | False | — |

## `main.meta_language`

Type: `BASE TABLE`. Database languages. The CBA source website provides English and Armenian; Russian is translated locally.

| Column | Type | Nullable | Description |
|---|---|---|---|
| lang | VARCHAR | False | — |
| site_code | VARCHAR | True | — |
| name_en | VARCHAR | False | — |
| name_hy | VARCHAR | False | — |
| name_ru | VARCHAR | False | — |

## `main.meta_market_table`

Type: `BASE TABLE`. Parsing status of every declared market workbook (markets.py): operations stored, rows matched to the other language, rows of the other language without a partner and day-currency groups whose totals differ between the languages.

| Column | Type | Nullable | Description |
|---|---|---|---|
| market | VARCHAR | False | — |
| section_id | INTEGER | False | — |
| source_lang | VARCHAR | False | — |
| en_file_id | VARCHAR | True | — |
| hy_file_id | VARCHAR | True | — |
| operations | INTEGER | False | — |
| matched | INTEGER | False | — |
| unmatched_other | INTEGER | False | — |
| daily_differences | INTEGER | False | — |
| status | VARCHAR | False | — |
| error | VARCHAR | True | — |

## `main.meta_page`

Type: `BASE TABLE`. Every recursively discovered CBA statistics HTML page with immutable-source metadata.

| Column | Type | Nullable | Description |
|---|---|---|---|
| page_id | VARCHAR | False | — |
| section_id | INTEGER | True | — |
| lang | VARCHAR | False | — |
| url | VARCHAR | False | — |
| requested_url | VARCHAR | True | — |
| parent_page_id | VARCHAR | True | — |
| depth | INTEGER | True | — |
| title | VARCHAR | True | — |
| fetched_at | TIMESTAMP WITH TIME ZONE | True | — |
| size_bytes | BIGINT | True | — |
| sha256 | VARCHAR | True | — |
| local_path | VARCHAR | True | — |
| status | VARCHAR | False | — |

## `main.meta_sheet`

Type: `BASE TABLE`. Inventory and extraction outcome for every XLSX or legacy XLS worksheet.

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | False | — |
| sheet_index | INTEGER | False | — |
| sheet_name | VARCHAR | False | — |
| source_rows | INTEGER | False | — |
| source_columns | INTEGER | False | — |
| n_cells | INTEGER | False | — |
| numeric_cells | INTEGER | False | — |
| parse_status | VARCHAR | False | — |
| error | VARCHAR | True | — |

## `main.meta_workbook_table`

Type: `BASE TABLE`. Outcome of every workbook table declared in workbook_series.py or bulletin.py: source files, series and observations produced, Armenian series matched by value (for the Armenian-only Statistical overview, every series), and errors. For the Statistical overview hy_file_id is the latest edition and error lists editions that could not be read.

| Column | Type | Nullable | Description |
|---|---|---|---|
| table_key | VARCHAR | False | — |
| section_id | INTEGER | False | — |
| sheet_index | INTEGER | False | — |
| en_file_id | VARCHAR | True | — |
| hy_file_id | VARCHAR | True | — |
| series | INTEGER | False | — |
| observations | INTEGER | False | — |
| hy_matched | INTEGER | False | — |
| status | VARCHAR | False | — |
| error | VARCHAR | True | — |

## `main.observation`

Type: `BASE TABLE`. Canonical numeric observations from generic English JSON exports. Published values and units are never rescaled.

| Column | Type | Nullable | Description |
|---|---|---|---|
| observation_id | VARCHAR | False | — |
| series_id | VARCHAR | False | — |
| period_label | VARCHAR | False | — |
| period_date | DATE | True | Period end date as published by CBA (2025-03-31 for 2025 Q1, 2025-12-31 for 2025). |
| period_year | INTEGER | True | — |
| period_month | INTEGER | True | Calendar month for daily, monthly and irregular series; NULL for quarterly and annual series. |
| period_quarter | INTEGER | True | Calendar quarter; NULL for annual series. |
| value | DOUBLE | False | — |
| value_status | VARCHAR | False | reported; a zero at a series edge: leading_zero (before the first non-zero value), trailing_zero (after the last non-zero value) or all_zero_series. CBA exports use 0 both for true zeros and for periods outside an indicator's compiled range; treat edge zeros as missing unless a true zero is known. implausible_zero is a zero exchange rate or index level (a month without deals) and implausible_spike an isolated value of a rate, share, exchange rate or index far outside the series range and its neighbours (series_meta.implausible_status); the published value is kept, treat both as missing. source_error is a value that CBA published wrongly, documented in data/metadata/source_errors.csv and the source_error table; the published value is kept, treat it as missing. |
| scale_factor | DOUBLE | False | value * scale_factor is expressed in dim_series.unit_code. 1 except where data/metadata/scale_breaks.csv documents that CBA published some periods at another scale (for example million instead of thousand AMD). |

## `main.observation_source`

Type: `BASE TABLE`. Value-level lineage from canonical generic observations to English and Armenian JSON representations or workbook cells.

| Column | Type | Nullable | Description |
|---|---|---|---|
| observation_id | VARCHAR | False | — |
| file_id | VARCHAR | False | — |
| lang | VARCHAR | False | — |
| format | VARCHAR | False | — |
| source_section | VARCHAR | True | JSON table label, or sheet!cell for workbook series. |
| source_label | VARCHAR | True | — |
| source_period | VARCHAR | False | — |
| source_value | DOUBLE | True | — |
| source_value_text | VARCHAR | True | — |
| value_difference | DOUBLE | True | Source value minus the canonical value: the difference between language versions, or for the Statistical overview the revision of an earlier monthly edition against the latest one. The January-July 2025 editions exist only as PDF, which prints rounded values: a difference within half a unit of the last digit of source_value_text (the printed text) is rounding. |

## `main.pdf_link`

Type: `BASE TABLE`. Hyperlinks embedded in collected PDF documents.

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | False | — |
| page_number | INTEGER | False | — |
| link_index | INTEGER | False | — |
| url | VARCHAR | False | — |
| rectangle | VARCHAR | True | — |

## `main.pdf_text_unit`

Type: `BASE TABLE`. Significant Armenian PDF narrative, headings, captions and notes translated into English and Russian.

| Column | Type | Nullable | Description |
|---|---|---|---|
| text_id | VARCHAR | False | — |
| file_id | VARCHAR | False | — |
| page_number | INTEGER | False | — |
| unit_index | INTEGER | False | — |
| unit_kind | VARCHAR | False | — |
| text_hy | VARCHAR | False | — |
| text_en | VARCHAR | True | — |
| text_ru | VARCHAR | True | — |
| translation_status | VARCHAR | False | — |

## `main.qc_summary`

Type: `BASE TABLE`. Build-time source, translation, integrity and analytical coverage checks.

| Column | Type | Nullable | Description |
|---|---|---|---|
| check_name | VARCHAR | False | — |
| status | VARCHAR | False | — |
| details | VARCHAR | True | — |

## `main.raw_document_text`

Type: `BASE TABLE`. Ordered text units extracted from linked DOC and DOCX documents.

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | False | — |
| unit_index | INTEGER | False | — |
| raw_text | VARCHAR | False | — |

## `main.raw_pdf_page`

Type: `BASE TABLE`. Complete extracted text for every PDF page. Original PDF bytes remain in data/raw/files.

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | False | — |
| page_number | INTEGER | False | — |
| raw_text | VARCHAR | False | — |
| n_chars | INTEGER | False | — |
| n_links | INTEGER | False | — |

## `main.raw_xlsx_cell`

Type: `BASE TABLE`. Lossless non-empty cells from every downloaded XLSX and XLS workbook, including formulas where available.

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | False | — |
| sheet_index | INTEGER | False | — |
| row_num | INTEGER | False | — |
| col_num | INTEGER | False | — |
| cell_ref | VARCHAR | False | — |
| cell_type | VARCHAR | True | — |
| value_text | VARCHAR | True | — |
| value_number | DOUBLE | True | — |
| value_bool | BOOLEAN | True | — |
| formula | VARCHAR | True | — |
| formula_type | VARCHAR | True | — |
| formula_ref | VARCHAR | True | — |
| formula_shared_index | VARCHAR | True | — |

## `main.repeated_period`

Type: `BASE TABLE`. Table columns (section, table, frequency, measure and period) in which at least 3 series and at least half of the compared series repeat their previous value exactly, the signature of a column copied from the previous period. Compared are non-zero values that are not round multiples of ten, of monthly, quarterly and annual series that change in at least 80% of their periods. The repeated_periods check warns about columns that are not documented in data/metadata/source_errors.csv.

| Column | Type | Nullable | Description |
|---|---|---|---|
| dataset_id | VARCHAR | False | — |
| table_key | VARCHAR | False | — |
| frequency | VARCHAR | False | — |
| measure_code | VARCHAR | True | — |
| period_date | DATE | False | — |
| series_compared | INTEGER | False | — |
| series_repeated | INTEGER | False | — |
| series_documented | INTEGER | False | Repeated values flagged source_error. |

## `main.repo_operation`

Type: `BASE TABLE`. REPO market operations of section 288: one row per day, currency, security type, counterparty pair and term, from the English workbook with Armenian labels matched by date, amounts, deals and term.

| Column | Type | Nullable | Description |
|---|---|---|---|
| operation_id | VARCHAR | False | — |
| operation_date | DATE | False | — |
| currency | VARCHAR | False | — |
| security_type | VARCHAR | False | — |
| security_type_hy | VARCHAR | True | — |
| security_type_ru | VARCHAR | True | — |
| counterparty_1 | VARCHAR | False | — |
| counterparty_1_ru | VARCHAR | True | — |
| counterparty_2 | VARCHAR | False | — |
| counterparty_2_ru | VARCHAR | True | — |
| counterparties_hy | VARCHAR | True | — |
| term_days | INTEGER | True | — |
| nominal_value | DOUBLE | True | Nominal value of the securities, AMD equivalent (the workbook states no unit; USD, EUR and RUB operations have the magnitude of AMD operations). |
| turnover_value | DOUBLE | True | Money amount of the operations, AMD equivalent. |
| deals | INTEGER | True | — |
| rate_weighted_average | DOUBLE | True | Weighted average REPO rate, percent per year. The workbook stores rates as Excel fractions formatted as percentages. |
| rate_maximum | DOUBLE | True | — |
| rate_minimum | DOUBLE | True | — |
| file_id | VARCHAR | False | — |
| source_row | INTEGER | False | — |
| hy_file_id | VARCHAR | True | — |
| hy_source_row | INTEGER | True | — |
| hy_rate_difference | DOUBLE | True | Largest difference in percentage points between the English and Armenian rates of the matched row; NULL if no Armenian row matched. |

## `main.series_breakdown`

Type: `BASE TABLE`. Evidence for every inferred breakdown of an aggregate series: how many periods were checked and in how many the aggregate equals the signed sum of its components (value * scale_factor), within the rounding of the published values. Periods outside the aggregate's compiled range or before any component is compiled are not checked. A breakdown is accepted when it adds up in at least 80% of the checked periods; the remaining periods are inconsistencies of the source.

| Column | Type | Nullable | Description |
|---|---|---|---|
| parent_series_id | VARCHAR | False | — |
| breakdown | INTEGER | False | — |
| n_components | INTEGER | False | — |
| periods_checked | INTEGER | False | Periods in which the aggregate is compiled, at least one component is compiled, and the aggregate or the sum is non-zero. 0 for breakdowns of all-zero rows, which are placed by their labels. |
| periods_matched | INTEGER | False | — |
| max_abs_difference | DOUBLE | True | Largest absolute difference between the aggregate and the sum of its components over the checked periods, in the unit of the series. |

## `main.series_match`

Type: `BASE TABLE`. Pairs of monthly, quarterly or annual series of two sections that publish the same indicator: they share at least 12 periods and agree (values_agree: within one unit of the last decimal place or a millionth of the value) in at least 90% of them. The Statistical overview is not compared. v_cross_section_difference lists the periods in which they disagree.

| Column | Type | Nullable | Description |
|---|---|---|---|
| series_id | VARCHAR | False | — |
| other_series_id | VARCHAR | False | — |
| periods_compared | INTEGER | False | — |
| periods_equal | INTEGER | False | — |

## `main.source_error`

Type: `BASE TABLE`. Observations that CBA published wrongly, documented with evidence in data/metadata/source_errors.csv. A wrong value is kept as published and flagged observation.value_status = source_error: treat it as missing. Where only the English version is wrong (error_kind wrong_in_english), the Armenian value is canonical instead and value_status stays reported.

| Column | Type | Nullable | Description |
|---|---|---|---|
| observation_id | VARCHAR | False | — |
| series_id | VARCHAR | False | — |
| period_date | DATE | False | — |
| error_kind | VARCHAR | False | repeats_previous_period: the value repeats the previous period of the series (a copied column), flagged only while it still equals it; wrong_value: the row holds another quantity than its label says; wrong_in_english: the English and Armenian versions disagree and another section confirms the Armenian value, which observation.value then holds (the English value stays in observation_source). |
| evidence | VARCHAR | False | Why the value is wrong: the cells, the other sections or language versions and the values that show it. |

## `main.source_text`

Type: `BASE TABLE`. Significant Armenian labels, titles, notes and document text with any official English counterpart.

| Column | Type | Nullable | Description |
|---|---|---|---|
| text_id | VARCHAR | False | — |
| text_type | VARCHAR | False | — |
| source_key | VARCHAR | False | — |
| hy | VARCHAR | False | — |
| en_official | VARCHAR | True | — |

## `main.translation`

Type: `BASE TABLE`. Persistent local TranslateGemma outputs. Official English is preserved separately; machine output is not human-reviewed.

| Column | Type | Nullable | Description |
|---|---|---|---|
| text_id | VARCHAR | False | — |
| hy | VARCHAR | False | — |
| en | VARCHAR | True | — |
| ru | VARCHAR | True | — |
| en_official | VARCHAR | True | — |
| method | VARCHAR | True | — |
| model | VARCHAR | True | — |
| prompt_version | VARCHAR | True | — |
| reviewed | BOOLEAN | False | — |

## `main.v_cross_section_difference`

Type: `VIEW`. Periods in which two sections that publish the same indicator (series_match) disagree by more than one unit of the last decimal place of the less precise value and more than a millionth of the value. Values are in the unit of each series (value * scale_factor); value_difference = other_value_in_unit - value_in_unit. A value_status of source_error marks a side documented as wrong; otherwise neither section is known to be right (often one of them carries a later revision). See docs/en/data_quality.md, Errors of the source.

| Column | Type | Nullable | Description |
|---|---|---|---|
| dataset_id | VARCHAR | True | — |
| table_key | VARCHAR | True | — |
| series_id | VARCHAR | True | — |
| label_en | VARCHAR | True | — |
| unit_code | VARCHAR | True | — |
| period_date | DATE | True | — |
| period_label | VARCHAR | True | — |
| observation_id | VARCHAR | True | — |
| value_in_unit | DOUBLE | True | — |
| value_status | VARCHAR | True | — |
| other_dataset_id | VARCHAR | True | — |
| other_table_key | VARCHAR | True | — |
| other_series_id | VARCHAR | True | — |
| other_label_en | VARCHAR | True | — |
| other_observation_id | VARCHAR | True | — |
| other_value_in_unit | DOUBLE | True | — |
| other_value_status | VARCHAR | True | — |
| value_difference | DOUBLE | True | — |
| relative_difference | DOUBLE | True | — |

## `main.v_document_text`

Type: `VIEW`. Armenian DOC/DOCX text units joined to trilingual translations and source lineage.

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | True | — |
| unit_index | INTEGER | True | — |
| text_hy | VARCHAR | True | — |
| en_official | VARCHAR | True | — |
| text_en | VARCHAR | True | — |
| text_ru | VARCHAR | True | — |
| url | VARCHAR | True | — |
| local_path | VARCHAR | True | — |

## `main.v_file_coverage`

Type: `VIEW`. How far every catalogued file is processed. coverage: normalized (feeds observation or an operation table), duplicate_section (byte-identical export of another section), export_copy (XLSX/XML copy of a normalized JSON export), text_only (PDF/Word text), raw_only (workbook cells kept in raw_xlsx_cell but not normalized), not_downloaded.

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | True | — |
| section_id | INTEGER | True | — |
| lang | VARCHAR | True | — |
| file_kind | VARCHAR | True | — |
| format | VARCHAR | True | — |
| original_filename | VARCHAR | True | — |
| title | VARCHAR | True | — |
| download_status | VARCHAR | True | — |
| extraction | VARCHAR | True | — |
| normalized_into | VARCHAR | True | — |
| coverage | VARCHAR | True | — |

## `main.v_language_difference`

Type: `VIEW`. Values on which the English and Armenian versions of a source disagree: value is the canonical (usually English) value, other_value the value of the other language version and value_difference = other_value - value. Statistical overview revisions between editions are excluded; see docs/en/data_quality.md, Differences between language versions.

| Column | Type | Nullable | Description |
|---|---|---|---|
| dataset_id | VARCHAR | True | — |
| table_key | VARCHAR | True | — |
| series_id | VARCHAR | True | — |
| label_en | VARCHAR | True | — |
| unit_code | VARCHAR | True | — |
| observation_id | VARCHAR | True | — |
| period_date | DATE | True | — |
| period_label | VARCHAR | True | — |
| value | DOUBLE | True | — |
| other_lang | VARCHAR | True | — |
| other_value | DOUBLE | True | — |
| value_difference | DOUBLE | True | — |
| relative_difference | DOUBLE | True | — |
| other_file_id | VARCHAR | True | — |
| other_source_section | VARCHAR | True | — |

## `main.v_latest_observation`

Type: `VIEW`. Latest period for every logical series and comparison basis; endpoints may differ by series. value_status shows whether the latest value is an edge zero or implausible.

| Column | Type | Nullable | Description |
|---|---|---|---|
| origin | VARCHAR | True | — |
| observation_id | VARCHAR | True | — |
| dataset_id | VARCHAR | True | — |
| dataset_hy | VARCHAR | True | — |
| dataset_en | VARCHAR | True | — |
| dataset_ru | VARCHAR | True | — |
| series_id | VARCHAR | True | — |
| series_hy | VARCHAR | True | — |
| series_en | VARCHAR | True | — |
| series_ru | VARCHAR | True | — |
| table_key | VARCHAR | True | — |
| table_hy | VARCHAR | True | — |
| table_en | VARCHAR | True | — |
| table_ru | VARCHAR | True | — |
| parent_series_id | VARCHAR | True | — |
| hierarchy_level | INTEGER | True | — |
| is_aggregate | BOOLEAN | True | — |
| frequency | VARCHAR | True | — |
| comparison_code | VARCHAR | True | — |
| accumulation | VARCHAR | True | — |
| observation_date | DATE | True | — |
| period_label | VARCHAR | True | — |
| period_year | INTEGER | True | — |
| period_month | INTEGER | True | — |
| period_quarter | BIGINT | True | — |
| unit_code | VARCHAR | True | — |
| value | DOUBLE | True | — |
| value_in_unit | DOUBLE | True | — |
| value_status | VARCHAR | True | — |

## `main.v_market_daily`

Type: `VIEW`. Daily totals of market_operation by market and currency; rates and terms are weighted by the AMD amount (bonds, swaps) or by the amount in the operation currency (interbank loans).

| Column | Type | Nullable | Description |
|---|---|---|---|
| market | VARCHAR | True | — |
| operation_date | DATE | True | — |
| currency | VARCHAR | True | — |
| records | BIGINT | True | — |
| deals | HUGEINT | True | — |
| nominal_value | DOUBLE | True | — |
| amount | DOUBLE | True | — |
| amount_amd | DOUBLE | True | — |
| rate_weighted_average | DOUBLE | True | — |
| rate_minimum | DOUBLE | True | — |
| rate_maximum | DOUBLE | True | — |
| term_days_weighted_average | DOUBLE | True | — |

## `main.v_observation`

Type: `VIEW`. Unified long-format observations from generic CBA sections, price statistics and residential property statistics. Filter by frequency, comparison_code and unit_code before comparing or plotting series, use table_key to tell apart series with the same label, exclude is_aggregate rows (or keep one hierarchy_level) before summing series, analyse value_in_unit (value as published times observation.scale_factor), and treat value_status other than reported as missing.

| Column | Type | Nullable | Description |
|---|---|---|---|
| origin | VARCHAR | True | — |
| observation_id | VARCHAR | True | — |
| dataset_id | VARCHAR | True | — |
| dataset_hy | VARCHAR | True | — |
| dataset_en | VARCHAR | True | — |
| dataset_ru | VARCHAR | True | — |
| series_id | VARCHAR | True | — |
| series_hy | VARCHAR | True | — |
| series_en | VARCHAR | True | — |
| series_ru | VARCHAR | True | — |
| table_key | VARCHAR | True | — |
| table_hy | VARCHAR | True | — |
| table_en | VARCHAR | True | — |
| table_ru | VARCHAR | True | — |
| parent_series_id | VARCHAR | True | — |
| hierarchy_level | INTEGER | True | — |
| is_aggregate | BOOLEAN | True | — |
| frequency | VARCHAR | True | — |
| comparison_code | VARCHAR | True | — |
| accumulation | VARCHAR | True | — |
| observation_date | DATE | True | — |
| period_label | VARCHAR | True | — |
| period_year | INTEGER | True | — |
| period_month | INTEGER | True | — |
| period_quarter | BIGINT | True | — |
| unit_code | VARCHAR | True | — |
| value | DOUBLE | True | — |
| value_in_unit | DOUBLE | True | — |
| value_status | VARCHAR | True | — |

## `main.v_observation_lineage`

Type: `VIEW`. Cross-project source-value lineage, source URLs, local paths and checksums.

| Column | Type | Nullable | Description |
|---|---|---|---|
| origin | VARCHAR | True | — |
| observation_id | VARCHAR | True | — |
| file_id | VARCHAR | True | — |
| lang | VARCHAR | True | — |
| format | VARCHAR | True | — |
| source_section | VARCHAR | True | — |
| source_label | VARCHAR | True | — |
| source_period | VARCHAR | True | — |
| source_value | DOUBLE | True | — |
| value_difference | DOUBLE | True | — |
| url | VARCHAR | True | — |
| local_path | VARCHAR | True | — |
| sha256 | VARCHAR | True | — |

## `main.v_repo_daily`

Type: `VIEW`. Daily REPO market totals by currency, derived from repo_operation: amounts in AMD equivalent, rates and terms weighted by turnover.

| Column | Type | Nullable | Description |
|---|---|---|---|
| operation_date | DATE | True | — |
| currency | VARCHAR | True | — |
| records | BIGINT | True | — |
| deals | HUGEINT | True | — |
| nominal_value | DOUBLE | True | — |
| turnover_value | DOUBLE | True | — |
| rate_weighted_average | DOUBLE | True | — |
| rate_minimum | DOUBLE | True | — |
| rate_maximum | DOUBLE | True | — |
| term_days_weighted_average | DOUBLE | True | — |

## `main.v_series_hierarchy`

Type: `VIEW`. Inferred additive hierarchy of generic series with the full label path in three languages (for example Assets > Direct investment in the international investment position) and the evidence of the breakdown the series belongs to. Children of one breakdown sum, with their sign, to the parent.

| Column | Type | Nullable | Description |
|---|---|---|---|
| series_id | VARCHAR | True | — |
| dataset_id | VARCHAR | True | — |
| table_key | VARCHAR | True | — |
| frequency | VARCHAR | True | — |
| unit_code | VARCHAR | True | — |
| row_index | INTEGER | True | — |
| parent_series_id | VARCHAR | True | — |
| breakdown | INTEGER | True | — |
| sign | INTEGER | True | — |
| hierarchy_level | INTEGER | True | — |
| is_aggregate | BOOLEAN | True | — |
| root_series_id | VARCHAR | True | — |
| label_en | VARCHAR | True | — |
| label_hy | VARCHAR | True | — |
| label_ru | VARCHAR | True | — |
| path_en | VARCHAR | True | — |
| path_hy | VARCHAR | True | — |
| path_ru | VARCHAR | True | — |
| periods_checked | INTEGER | True | — |
| periods_matched | INTEGER | True | — |

## `main.v_translation_coverage`

Type: `VIEW`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| text_type | VARCHAR | True | — |
| source_strings | BIGINT | True | — |
| official_english | BIGINT | True | — |
| english_complete | BIGINT | True | — |
| russian_complete | BIGINT | True | — |
| human_reviewed | BIGINT | True | — |

## `main.v_translation_memory`

Type: `VIEW`. One trilingual translation-memory row per distinct Armenian source string.

| Column | Type | Nullable | Description |
|---|---|---|---|
| hy | VARCHAR | True | — |
| en_official | VARCHAR | True | — |
| en | VARCHAR | True | — |
| ru | VARCHAR | True | — |
| method | VARCHAR | True | — |
| model | VARCHAR | True | — |
| reviewed | BOOLEAN | True | — |

## `main.v_translation_required`

Type: `VIEW`. Analytical labels, notes and methodology requiring English/Russian translation; full PDF/workbook prose remains optional and preserved in Armenian.

| Column | Type | Nullable | Description |
|---|---|---|---|
| text_id | VARCHAR | True | — |
| text_type | VARCHAR | True | — |
| source_key | VARCHAR | True | — |
| hy | VARCHAR | True | — |
| en_official | VARCHAR | True | — |

## `main.v_workbook_text`

Type: `VIEW`. Armenian workbook text cells joined to trilingual translations with cell and file lineage.

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | True | — |
| sheet_index | INTEGER | True | — |
| row_num | INTEGER | True | — |
| col_num | INTEGER | True | — |
| cell_ref | VARCHAR | True | — |
| text_hy | VARCHAR | True | — |
| en_official | VARCHAR | True | — |
| text_en | VARCHAR | True | — |
| text_ru | VARCHAR | True | — |
| url | VARCHAR | True | — |
| local_path | VARCHAR | True | — |

## `main.v_year_to_date_period`

Type: `VIEW`. Values of the periods themselves for series published as sums since the start of the year (dim_series.accumulation = year_to_date): period_value is the year-to-date value less that of the previous period of the same year, or the value itself in the first period of the year; NULL when the previous period is missing. A negative period_value is legitimate for a signed flow (flow_sign), such as a profit that turns into a loss, and doubtful for a non_negative one.

| Column | Type | Nullable | Description |
|---|---|---|---|
| dataset_id | VARCHAR | True | — |
| table_key | VARCHAR | True | — |
| series_id | VARCHAR | True | — |
| label_en | VARCHAR | True | — |
| frequency | VARCHAR | True | — |
| unit_code | VARCHAR | True | — |
| flow_sign | VARCHAR | True | — |
| observation_id | VARCHAR | True | — |
| period_date | DATE | True | — |
| period_label | VARCHAR | True | — |
| year_to_date_value | DOUBLE | True | — |
| period_value | DOUBLE | True | — |

## `price.dim_comparison`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| comparison_code | VARCHAR | True | — |
| calc_type_id | INTEGER | True | — |
| section_order | INTEGER | True | — |
| period_code | VARCHAR | True | — |
| is_cumulative | BOOLEAN | True | — |
| label_hy | VARCHAR | True | — |
| label_en | VARCHAR | True | — |
| label_ru | VARCHAR | True | — |

## `price.dim_indicator`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| indicator_code | VARCHAR | True | — |
| source_order | INTEGER | True | — |
| family | VARCHAR | True | — |
| coicop_code | VARCHAR | True | — |
| label_hy | VARCHAR | True | — |
| label_en | VARCHAR | True | — |
| label_ru | VARCHAR | True | — |

## `price.dim_unit`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| unit_code | VARCHAR | True | — |
| label_hy | VARCHAR | True | — |
| label_en | VARCHAR | True | — |
| label_ru | VARCHAR | True | — |
| value_kind | VARCHAR | True | — |

## `price.meta_file`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | True | — |
| lang | VARCHAR | True | — |
| ext | VARCHAR | True | — |
| url | VARCHAR | True | — |
| original_filename | VARCHAR | True | — |
| media_type | VARCHAR | True | — |
| fetched_at | TIMESTAMP WITH TIME ZONE | True | — |
| size_bytes | BIGINT | True | — |
| sha256 | VARCHAR | True | — |
| local_path | VARCHAR | True | — |

## `price.meta_language`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| lang | VARCHAR | True | — |
| name_en | VARCHAR | True | — |
| name_native | VARCHAR | True | — |

## `price.meta_page`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| lang | VARCHAR | True | — |
| url | VARCHAR | True | — |
| title | VARCHAR | True | — |
| fetched_at | TIMESTAMP WITH TIME ZONE | True | — |
| size_bytes | BIGINT | True | — |
| sha256 | VARCHAR | True | — |
| local_path | VARCHAR | True | — |

## `price.meta_sheet`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | True | — |
| sheet_index | INTEGER | True | — |
| sheet_name | VARCHAR | True | — |
| comparison_code | VARCHAR | True | — |
| source_rows | INTEGER | True | — |
| n_cells | INTEGER | True | — |
| numeric_cells | INTEGER | True | — |
| placeholder_zeros | INTEGER | True | — |
| parsed_observations | INTEGER | True | — |
| parse_status | VARCHAR | True | — |

## `price.observation_source`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| observation_id | VARCHAR | True | — |
| file_id | VARCHAR | True | — |
| lang | VARCHAR | True | — |
| ext | VARCHAR | True | — |
| source_value | DOUBLE | True | — |
| value_difference | DOUBLE | True | — |
| sheet_index | INTEGER | True | — |
| row_num | INTEGER | True | — |
| col_num | INTEGER | True | — |
| cell_ref | VARCHAR | True | — |
| source_section | VARCHAR | True | — |
| source_label | VARCHAR | True | — |

## `price.price_observation`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| observation_id | VARCHAR | True | — |
| indicator_code | VARCHAR | True | — |
| comparison_code | VARCHAR | True | — |
| observation_date | DATE | True | — |
| period_year | INTEGER | True | — |
| period_month | INTEGER | True | — |
| unit_code | VARCHAR | True | — |
| value | DOUBLE | True | — |

## `price.qc_summary`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| check_name | VARCHAR | True | — |
| status | VARCHAR | True | — |
| details | VARCHAR | True | — |

## `price.qc_value_mismatch`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| observation_id | VARCHAR | True | — |
| file_id | VARCHAR | True | — |
| source_value | DOUBLE | True | — |
| canonical_value | DOUBLE | True | — |
| abs_difference | DOUBLE | True | — |

## `price.qc_xlsx_placeholder_zero`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | True | — |
| sheet_index | INTEGER | True | — |
| row_num | INTEGER | True | — |
| col_num | INTEGER | True | — |
| cell_ref | VARCHAR | True | — |
| indicator_code | VARCHAR | True | — |
| observation_date | DATE | True | — |

## `price.raw_xlsx_cell`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | True | — |
| sheet_index | INTEGER | True | — |
| row_num | INTEGER | True | — |
| col_num | INTEGER | True | — |
| cell_ref | VARCHAR | True | — |
| cell_type | VARCHAR | True | — |
| value_text | VARCHAR | True | — |
| value_number | DOUBLE | True | — |
| value_bool | BOOLEAN | True | — |
| formula | VARCHAR | True | — |
| formula_type | VARCHAR | True | — |
| formula_ref | VARCHAR | True | — |
| formula_shared_index | VARCHAR | True | — |

## `price.source_note`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| note_id | VARCHAR | True | — |
| note_type | VARCHAR | True | — |
| note_hy | VARCHAR | True | — |
| note_en | VARCHAR | True | — |
| note_ru | VARCHAR | True | — |
| source_url | VARCHAR | True | — |

## `price.source_text`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| text_id | VARCHAR | True | — |
| text_type | VARCHAR | True | — |
| source_key | VARCHAR | True | — |
| hy | VARCHAR | True | — |
| en_official | VARCHAR | True | — |

## `price.translation`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| text_id | VARCHAR | True | — |
| hy | VARCHAR | True | — |
| en | VARCHAR | True | — |
| ru | VARCHAR | True | — |
| en_official | VARCHAR | True | — |
| method | VARCHAR | True | — |
| model | VARCHAR | True | — |
| prompt_version | VARCHAR | True | — |
| reviewed | BOOLEAN | True | — |

## `property.dim_calc_type`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| calc_type_id | INTEGER | True | — |
| code | VARCHAR | True | — |
| name_hy | VARCHAR | True | — |
| name_en | VARCHAR | True | — |
| name_ru | VARCHAR | True | — |
| unit_code | VARCHAR | True | — |

## `property.dim_series`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| series_id | VARCHAR | True | — |
| series_kind | VARCHAR | True | — |
| property_type | VARCHAR | True | — |
| geography_code | VARCHAR | True | — |
| unit_code | VARCHAR | True | — |
| label_hy | VARCHAR | True | — |
| label_en | VARCHAR | True | — |
| label_ru | VARCHAR | True | — |
| label_en_source | VARCHAR | True | — |
| source_column | INTEGER | True | — |

## `property.dim_unit`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| unit_code | VARCHAR | True | — |
| name_hy | VARCHAR | True | — |
| name_en | VARCHAR | True | — |
| name_ru | VARCHAR | True | — |
| value_kind | VARCHAR | True | — |

## `property.meta_file`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | True | — |
| document_key | VARCHAR | True | — |
| source_lang | VARCHAR | True | — |
| file_kind | VARCHAR | True | — |
| format | VARCHAR | True | — |
| period_year | INTEGER | True | — |
| period_quarter | INTEGER | True | — |
| title | VARCHAR | True | — |
| title_en | VARCHAR | True | — |
| title_hy | VARCHAR | True | — |
| title_ru | VARCHAR | True | — |
| url | VARCHAR | True | — |
| original_filename | VARCHAR | True | — |
| size_bytes | BIGINT | True | — |
| sha256 | VARCHAR | True | — |
| downloaded_at | TIMESTAMP WITH TIME ZONE | True | — |
| local_path | VARCHAR | True | — |

## `property.meta_language`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| lang | VARCHAR | True | — |
| site_code | VARCHAR | True | — |
| name_en | VARCHAR | True | — |
| name_hy | VARCHAR | True | — |
| name_ru | VARCHAR | True | — |

## `property.meta_page`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| page_id | VARCHAR | True | — |
| lang | VARCHAR | True | — |
| page_kind | VARCHAR | True | — |
| section_id | INTEGER | True | — |
| url | VARCHAR | True | — |
| requested_url | VARCHAR | True | — |
| title | VARCHAR | True | — |
| title_en | VARCHAR | True | — |
| title_hy | VARCHAR | True | — |
| title_ru | VARCHAR | True | — |
| fetched_at | TIMESTAMP WITH TIME ZONE | True | — |
| sha256 | VARCHAR | True | — |
| local_path | VARCHAR | True | — |

## `property.meta_sheet`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | True | — |
| sheet_index | INTEGER | True | — |
| sheet_name | VARCHAR | True | — |
| calc_type_id | INTEGER | True | — |
| source_rows | INTEGER | True | — |
| source_columns | INTEGER | True | — |
| n_cells | INTEGER | True | — |
| numeric_cells | INTEGER | True | — |
| parsed_observations | INTEGER | True | — |
| parse_status | VARCHAR | True | — |

## `property.methodology_weight`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | True | — |
| weight_year | INTEGER | True | — |
| series_id | VARCHAR | True | — |
| weight_fraction | DOUBLE | True | — |
| source_page | INTEGER | True | — |

## `property.observation`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| observation_id | VARCHAR | True | — |
| series_id | VARCHAR | True | — |
| calc_type_id | INTEGER | True | — |
| period_date | DATE | True | — |
| period_year | INTEGER | True | — |
| period_quarter | INTEGER | True | — |
| value | DOUBLE | True | — |

## `property.observation_source`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| observation_id | VARCHAR | True | — |
| file_id | VARCHAR | True | — |
| sheet_index | INTEGER | True | — |
| row_num | INTEGER | True | — |
| col_num | INTEGER | True | — |
| cell_ref | VARCHAR | True | — |
| source_value | DOUBLE | True | — |

## `property.pdf_link`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | True | — |
| page_number | INTEGER | True | — |
| link_index | INTEGER | True | — |
| url | VARCHAR | True | — |
| rectangle | VARCHAR | True | — |

## `property.pdf_text_unit`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| text_id | VARCHAR | True | — |
| file_id | VARCHAR | True | — |
| page_number | INTEGER | True | — |
| unit_index | INTEGER | True | — |
| unit_kind | VARCHAR | True | — |
| text_hy | VARCHAR | True | — |
| text_en | VARCHAR | True | — |
| text_ru | VARCHAR | True | — |
| translation_status | VARCHAR | True | — |

## `property.qc_summary`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| check_name | VARCHAR | True | — |
| status | VARCHAR | True | — |
| details | VARCHAR | True | — |

## `property.raw_pdf_page`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | True | — |
| page_number | INTEGER | True | — |
| raw_text | VARCHAR | True | — |
| n_chars | INTEGER | True | — |
| n_links | INTEGER | True | — |

## `property.raw_xlsx_cell`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | True | — |
| sheet_index | INTEGER | True | — |
| row_num | INTEGER | True | — |
| col_num | INTEGER | True | — |
| cell_ref | VARCHAR | True | — |
| cell_type | VARCHAR | True | — |
| value_text | VARCHAR | True | — |
| value_number | DOUBLE | True | — |
| value_bool | BOOLEAN | True | — |
| formula | VARCHAR | True | — |

## `property.translation`

Type: `BASE TABLE`. 

| Column | Type | Nullable | Description |
|---|---|---|---|
| text_id | VARCHAR | True | — |
| hy | VARCHAR | True | — |
| en | VARCHAR | True | — |
| ru | VARCHAR | True | — |
| method | VARCHAR | True | — |
| model | VARCHAR | True | — |
| reviewed | BOOLEAN | True | — |
