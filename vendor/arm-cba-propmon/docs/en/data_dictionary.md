# Data dictionary

Generated from DuckDB catalog comments after the final build.

## `dim_calc_type`

Type: `BASE TABLE`. CBA calculation modes: value, quarter-on-quarter, year-on-year, cumulative year-on-year, and base index.

| Column | Type | Nullable | Description |
|---|---|---|---|
| calc_type_id | INTEGER | False |  |
| code | VARCHAR | False |  |
| name_hy | VARCHAR | False |  |
| name_en | VARCHAR | False |  |
| name_ru | VARCHAR | True |  |
| unit_code | VARCHAR | True |  |

## `dim_series`

Type: `BASE TABLE`. Twenty-eight logical property-market indicators. English labels are official CBA labels; Armenian labels come from the matching column in the Armenian export.

| Column | Type | Nullable | Description |
|---|---|---|---|
| series_id | VARCHAR | False |  |
| series_kind | VARCHAR | False | price_index \| transaction_count \| transaction_value. |
| property_type | VARCHAR | False |  |
| geography_code | VARCHAR | False | AM \| YER \| YER_CENTER \| YER_EAST \| YER_NORTH \| YER_SOUTH \| YER_WEST \| OUTSIDE_YEREVAN. |
| unit_code | VARCHAR | True |  |
| label_hy | VARCHAR | False |  |
| label_en | VARCHAR | False |  |
| label_ru | VARCHAR | True |  |
| label_en_source | VARCHAR | False |  |
| source_column | INTEGER | False |  |

## `dim_unit`

Type: `BASE TABLE`. Published units; values are not implicitly rescaled.

| Column | Type | Nullable | Description |
|---|---|---|---|
| unit_code | VARCHAR | False |  |
| name_hy | VARCHAR | False |  |
| name_en | VARCHAR | False |  |
| name_ru | VARCHAR | True |  |
| value_kind | VARCHAR | False |  |

## `meta_file`

Type: `BASE TABLE`. Every collected XLSX, JSON, XML and PDF file with provenance and SHA-256 checksums.

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | False |  |
| document_key | VARCHAR | False |  |
| source_lang | VARCHAR | False |  |
| file_kind | VARCHAR | False |  |
| format | VARCHAR | False |  |
| period_year | INTEGER | True |  |
| period_quarter | INTEGER | True |  |
| title | VARCHAR | True |  |
| title_en | VARCHAR | True |  |
| title_hy | VARCHAR | True |  |
| title_ru | VARCHAR | True |  |
| url | VARCHAR | False |  |
| original_filename | VARCHAR | False |  |
| size_bytes | BIGINT | True |  |
| sha256 | VARCHAR | True |  |
| downloaded_at | TIMESTAMP WITH TIME ZONE | True |  |
| local_path | VARCHAR | False |  |

## `meta_language`

Type: `BASE TABLE`. Languages of the consolidated database; CBA source pages are English and Armenian.

| Column | Type | Nullable | Description |
|---|---|---|---|
| lang | VARCHAR | False |  |
| site_code | VARCHAR | True |  |
| name_en | VARCHAR | False |  |
| name_hy | VARCHAR | False |  |
| name_ru | VARCHAR | False |  |

## `meta_page`

Type: `BASE TABLE`. Archived CBA HTML pages. requested_url preserves the originally supplied /2777 address, which resolved to a 404 at collection time.

| Column | Type | Nullable | Description |
|---|---|---|---|
| page_id | VARCHAR | False |  |
| lang | VARCHAR | False |  |
| page_kind | VARCHAR | False |  |
| section_id | INTEGER | False |  |
| url | VARCHAR | False |  |
| requested_url | VARCHAR | False |  |
| title | VARCHAR | True |  |
| title_en | VARCHAR | True |  |
| title_hy | VARCHAR | True |  |
| title_ru | VARCHAR | True |  |
| fetched_at | TIMESTAMP WITH TIME ZONE | False |  |
| sha256 | VARCHAR | False |  |
| local_path | VARCHAR | False |  |

## `meta_sheet`

Type: `BASE TABLE`. Worksheet inventory and parsing outcome for each language-specific XLSX export.

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | False |  |
| sheet_index | INTEGER | False |  |
| sheet_name | VARCHAR | False |  |
| calc_type_id | INTEGER | True |  |
| source_rows | INTEGER | False |  |
| source_columns | INTEGER | False |  |
| n_cells | INTEGER | False |  |
| numeric_cells | INTEGER | False |  |
| parsed_observations | INTEGER | False |  |
| parse_status | VARCHAR | False |  |

## `methodology_weight`

Type: `BASE TABLE`. The 2025 RPPI aggregation weights printed in Figure 2 of the methodology PDF; fractions are stored in the 0–1 range.

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | False |  |
| weight_year | INTEGER | False |  |
| series_id | VARCHAR | False |  |
| weight_fraction | DOUBLE | False |  |
| source_page | INTEGER | False |  |

## `observation`

Type: `BASE TABLE`. Canonical quarterly observations from the complete English XLSX, deduplicated across language editions.

| Column | Type | Nullable | Description |
|---|---|---|---|
| observation_id | VARCHAR | False |  |
| series_id | VARCHAR | False |  |
| calc_type_id | INTEGER | False |  |
| period_date | DATE | False |  |
| period_year | INTEGER | False |  |
| period_quarter | INTEGER | False |  |
| value | DOUBLE | False |  |

## `observation_source`

Type: `BASE TABLE`. Two-way lineage from each canonical observation to its English and Armenian XLSX cells.

| Column | Type | Nullable | Description |
|---|---|---|---|
| observation_id | VARCHAR | False |  |
| file_id | VARCHAR | False |  |
| sheet_index | INTEGER | False |  |
| row_num | INTEGER | False |  |
| col_num | INTEGER | False |  |
| cell_ref | VARCHAR | False |  |
| source_value | DOUBLE | False |  |

## `pdf_link`

Type: `BASE TABLE`. External hyperlinks embedded in source PDF pages.

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | False |  |
| page_number | INTEGER | False |  |
| link_index | INTEGER | False |  |
| url | VARCHAR | False |  |
| rectangle | VARCHAR | True |  |

## `pdf_text_unit`

Type: `BASE TABLE`. Significant Armenian titles, narrative, captions and table blocks extracted from PDF files, translated by local Translategemma. Full unfiltered text remains in raw_pdf_page.

| Column | Type | Nullable | Description |
|---|---|---|---|
| text_id | VARCHAR | False |  |
| file_id | VARCHAR | False |  |
| page_number | INTEGER | False |  |
| unit_index | INTEGER | False |  |
| unit_kind | VARCHAR | False |  |
| text_hy | VARCHAR | False |  |
| text_en | VARCHAR | True |  |
| text_ru | VARCHAR | True |  |
| translation_status | VARCHAR | False |  |

## `qc_summary`

Type: `BASE TABLE`. Build-time completeness, cross-language, translation and arithmetic quality checks.

| Column | Type | Nullable | Description |
|---|---|---|---|
| check_name | VARCHAR | False |  |
| status | VARCHAR | False |  |
| details | VARCHAR | True |  |

## `raw_pdf_page`

Type: `BASE TABLE`. Complete extracted text for every PDF page in English and Armenian, including chart labels and table text.

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | False |  |
| page_number | INTEGER | False |  |
| raw_text | VARCHAR | False |  |
| n_chars | INTEGER | False |  |
| n_links | INTEGER | False |  |

## `raw_xlsx_cell`

Type: `BASE TABLE`. Lossless non-empty source cell values and formulas from both complete XLSX exports.

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | False |  |
| sheet_index | INTEGER | False |  |
| row_num | INTEGER | False |  |
| col_num | INTEGER | False |  |
| cell_ref | VARCHAR | False |  |
| cell_type | VARCHAR | True |  |
| value_text | VARCHAR | True |  |
| value_number | DOUBLE | True |  |
| value_bool | BOOLEAN | True |  |
| formula | VARCHAR | True |  |

## `translation`

Type: `BASE TABLE`. Persistent translation memory. Machine translations use the local LM Studio Translategemma model; official CBA English labels are identified in method.

| Column | Type | Nullable | Description |
|---|---|---|---|
| text_id | VARCHAR | False |  |
| hy | VARCHAR | False |  |
| en | VARCHAR | True |  |
| ru | VARCHAR | True |  |
| method | VARCHAR | True |  |
| model | VARCHAR | True |  |
| reviewed | BOOLEAN | False |  |

## `v_observation`

Type: `VIEW`. All canonical quarterly observations with trilingual indicator and calculation labels.

| Column | Type | Nullable | Description |
|---|---|---|---|
| observation_id | VARCHAR | True |  |
| period_date | DATE | True |  |
| period_year | INTEGER | True |  |
| period_quarter | INTEGER | True |  |
| calc_type_id | INTEGER | True |  |
| calc_type_code | VARCHAR | True |  |
| calc_type_hy | VARCHAR | True |  |
| calc_type_en | VARCHAR | True |  |
| calc_type_ru | VARCHAR | True |  |
| series_id | VARCHAR | True |  |
| series_kind | VARCHAR | True |  |
| property_type | VARCHAR | True |  |
| geography_code | VARCHAR | True |  |
| label_hy | VARCHAR | True |  |
| label_en | VARCHAR | True |  |
| label_ru | VARCHAR | True |  |
| unit_code | VARCHAR | True |  |
| value | DOUBLE | True |  |

## `v_observation_lineage`

Type: `VIEW`. Analytical observations expanded to one row per English/Armenian source cell.

| Column | Type | Nullable | Description |
|---|---|---|---|
| observation_id | VARCHAR | True |  |
| period_date | DATE | True |  |
| period_year | INTEGER | True |  |
| period_quarter | INTEGER | True |  |
| calc_type_id | INTEGER | True |  |
| calc_type_code | VARCHAR | True |  |
| calc_type_hy | VARCHAR | True |  |
| calc_type_en | VARCHAR | True |  |
| calc_type_ru | VARCHAR | True |  |
| series_id | VARCHAR | True |  |
| series_kind | VARCHAR | True |  |
| property_type | VARCHAR | True |  |
| geography_code | VARCHAR | True |  |
| label_hy | VARCHAR | True |  |
| label_en | VARCHAR | True |  |
| label_ru | VARCHAR | True |  |
| unit_code | VARCHAR | True |  |
| value | DOUBLE | True |  |
| file_id | VARCHAR | True |  |
| sheet_index | INTEGER | True |  |
| row_num | INTEGER | True |  |
| col_num | INTEGER | True |  |
| cell_ref | VARCHAR | True |  |
| source_value | DOUBLE | True |  |
| source_lang | VARCHAR | True |  |
| source_url | VARCHAR | True |  |
| source_path | VARCHAR | True |  |
| source_sha256 | VARCHAR | True |  |

## `v_series`

Type: `VIEW`. Trilingual series catalogue with native units, coverage and observation counts.

| Column | Type | Nullable | Description |
|---|---|---|---|
| series_id | VARCHAR | True |  |
| series_kind | VARCHAR | True |  |
| property_type | VARCHAR | True |  |
| geography_code | VARCHAR | True |  |
| unit_code | VARCHAR | True |  |
| label_hy | VARCHAR | True |  |
| label_en | VARCHAR | True |  |
| label_ru | VARCHAR | True |  |
| label_en_source | VARCHAR | True |  |
| source_column | INTEGER | True |  |
| unit_hy | VARCHAR | True |  |
| unit_en | VARCHAR | True |  |
| unit_ru | VARCHAR | True |  |
| first_period | DATE | True |  |
| last_period | DATE | True |  |
| observation_count | BIGINT | True |  |

## `v_sources`

Type: `VIEW`. Complete file inventory with source-page URLs and extracted object counts.

| Column | Type | Nullable | Description |
|---|---|---|---|
| file_id | VARCHAR | True |  |
| document_key | VARCHAR | True |  |
| source_lang | VARCHAR | True |  |
| file_kind | VARCHAR | True |  |
| format | VARCHAR | True |  |
| period_year | INTEGER | True |  |
| period_quarter | INTEGER | True |  |
| title | VARCHAR | True |  |
| title_en | VARCHAR | True |  |
| title_hy | VARCHAR | True |  |
| title_ru | VARCHAR | True |  |
| url | VARCHAR | True |  |
| original_filename | VARCHAR | True |  |
| size_bytes | BIGINT | True |  |
| sha256 | VARCHAR | True |  |
| downloaded_at | TIMESTAMP WITH TIME ZONE | True |  |
| local_path | VARCHAR | True |  |
| page_url | VARCHAR | True |  |
| pdf_pages | BIGINT | True |  |
| workbook_sheets | BIGINT | True |  |
