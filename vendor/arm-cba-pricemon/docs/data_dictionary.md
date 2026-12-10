# Data dictionary

Generated from DuckDB catalog comments by the docs command; do not edit manually. Localized schema guides are in [Armenian](hy/database.md) and [Russian](ru/database.md).

## Metadata and provenance

### `meta_file` (table, 6 rows)

All six complete source exports: XLSX, JSON and XML in English and Armenian.

| column | type | description |
|---|---|---|
| `file_id` | VARCHAR |  |
| `lang` | VARCHAR |  |
| `ext` | VARCHAR |  |
| `url` | VARCHAR |  |
| `original_filename` | VARCHAR |  |
| `media_type` | VARCHAR |  |
| `fetched_at` | TIMESTAMP WITH TIME ZONE |  |
| `size_bytes` | BIGINT |  |
| `sha256` | VARCHAR |  |
| `local_path` | VARCHAR |  |

### `meta_language` (table, 3 rows)

Languages of the source website and consolidated database.

| column | type | description |
|---|---|---|
| `lang` | VARCHAR |  |
| `name_en` | VARCHAR |  |
| `name_native` | VARCHAR |  |

### `meta_page` (table, 2 rows)

English and Armenian price-statistics HTML pages with retrieval metadata.

| column | type | description |
|---|---|---|
| `lang` | VARCHAR |  |
| `url` | VARCHAR |  |
| `title` | VARCHAR |  |
| `fetched_at` | TIMESTAMP WITH TIME ZONE |  |
| `size_bytes` | BIGINT |  |
| `sha256` | VARCHAR |  |
| `local_path` | VARCHAR |  |

### `meta_sheet` (table, 8 rows)

Every XLSX worksheet, its comparison type and parsing/cell counts.

| column | type | description |
|---|---|---|
| `file_id` | VARCHAR |  |
| `sheet_index` | INTEGER |  |
| `sheet_name` | VARCHAR |  |
| `comparison_code` | VARCHAR |  |
| `source_rows` | INTEGER |  |
| `n_cells` | INTEGER |  |
| `numeric_cells` | INTEGER |  |
| `placeholder_zeros` | INTEGER |  |
| `parsed_observations` | INTEGER |  |
| `parse_status` | VARCHAR |  |

## Dimensions

### `dim_comparison` (table, 4 rows)

Four official index bases: previous month, year-ago month, previous December and cumulative year-ago period.

| column | type | description |
|---|---|---|
| `comparison_code` | VARCHAR |  |
| `calc_type_id` | INTEGER |  |
| `section_order` | INTEGER |  |
| `period_code` | VARCHAR |  |
| `is_cumulative` | BOOLEAN |  |
| `label_hy` | VARCHAR |  |
| `label_en` | VARCHAR | Official English source label; TranslationGemma alternatives remain in translation. |
| `label_ru` | VARCHAR |  |

### `dim_indicator` (table, 18 rows)

Eighteen price indicators with official Armenian/English labels and TranslationGemma Russian labels.

| column | type | description |
|---|---|---|
| `indicator_code` | VARCHAR |  |
| `source_order` | INTEGER |  |
| `family` | VARCHAR | headline \| core \| coicop \| broad_group. |
| `coicop_code` | VARCHAR | Two-digit COICOP division code for the 12 consumer-basket groups; otherwise NULL. |
| `label_hy` | VARCHAR |  |
| `label_en` | VARCHAR |  |
| `label_ru` | VARCHAR |  |

### `dim_unit` (table, 1 rows)

Units are stored as published. Index values around 100 are not percentage changes.

| column | type | description |
|---|---|---|
| `unit_code` | VARCHAR |  |
| `label_hy` | VARCHAR |  |
| `label_en` | VARCHAR |  |
| `label_ru` | VARCHAR |  |
| `value_kind` | VARCHAR |  |

## Canonical observations

### `price_observation` (table, 13,259 rows)

Canonical long-format monthly observations from the full-precision English JSON export.

| column | type | description |
|---|---|---|
| `observation_id` | VARCHAR |  |
| `indicator_code` | VARCHAR |  |
| `comparison_code` | VARCHAR |  |
| `observation_date` | DATE |  |
| `period_year` | INTEGER |  |
| `period_month` | INTEGER |  |
| `unit_code` | VARCHAR |  |
| `value` | DOUBLE | Published index value. Subtract 100 to obtain percentage change; the stored value is never rescaled. |

## Source lineage

### `observation_source` (table, 79,554 rows)

Value-level lineage to every JSON, XML and XLSX representation in both languages.

| column | type | description |
|---|---|---|
| `observation_id` | VARCHAR |  |
| `file_id` | VARCHAR |  |
| `lang` | VARCHAR |  |
| `ext` | VARCHAR |  |
| `source_value` | DOUBLE |  |
| `value_difference` | DOUBLE | Source representation value minus the canonical full-precision JSON value. |
| `sheet_index` | INTEGER |  |
| `row_num` | INTEGER |  |
| `col_num` | INTEGER |  |
| `cell_ref` | VARCHAR |  |
| `source_section` | VARCHAR |  |
| `source_label` | VARCHAR |  |

## Lossless source cells

### `raw_xlsx_cell` (table, 57,896 rows)

Lossless dump of every non-empty source XLSX cell and its worksheet coordinates.

| column | type | description |
|---|---|---|
| `file_id` | VARCHAR |  |
| `sheet_index` | INTEGER |  |
| `row_num` | INTEGER |  |
| `col_num` | INTEGER |  |
| `cell_ref` | VARCHAR |  |
| `cell_type` | VARCHAR |  |
| `value_text` | VARCHAR |  |
| `value_number` | DOUBLE |  |
| `value_bool` | BOOLEAN |  |
| `formula` | VARCHAR |  |
| `formula_type` | VARCHAR |  |
| `formula_ref` | VARCHAR |  |
| `formula_shared_index` | VARCHAR |  |

## Source text

### `source_note` (table, 1 rows)

Source attribution and other significant explanatory text from the CBA pages.

| column | type | description |
|---|---|---|
| `note_id` | VARCHAR |  |
| `note_type` | VARCHAR |  |
| `note_hy` | VARCHAR |  |
| `note_en` | VARCHAR |  |
| `note_ru` | VARCHAR |  |
| `source_url` | VARCHAR |  |

### `source_text` (table, 27 rows)

Significant Armenian source strings and official English counterparts used by the translation pipeline.

| column | type | description |
|---|---|---|
| `text_id` | VARCHAR |  |
| `text_type` | VARCHAR |  |
| `source_key` | VARCHAR |  |
| `hy` | VARCHAR |  |
| `en_official` | VARCHAR |  |

## Translations

### `translation` (table, 27 rows)

Persistent TranslationGemma memory. en and ru are local model outputs; en_official preserves published English.

| column | type | description |
|---|---|---|
| `text_id` | VARCHAR |  |
| `hy` | VARCHAR |  |
| `en` | VARCHAR |  |
| `ru` | VARCHAR |  |
| `en_official` | VARCHAR |  |
| `method` | VARCHAR |  |
| `model` | VARCHAR |  |
| `prompt_version` | VARCHAR |  |
| `reviewed` | BOOLEAN | False unless a human reviewer explicitly marks the translation as reviewed. |

## Data quality

### `qc_summary` (table, 18 rows)

Quality checks executed on every build. ERROR blocks replacement of the published database.

| column | type | description |
|---|---|---|
| `check_name` | VARCHAR |  |
| `status` | VARCHAR |  |
| `details` | VARCHAR |  |

### `qc_value_mismatch` (table, 0 rows)

Source representations differing from canonical JSON by more than 1e-8 index points.

| column | type | description |
|---|---|---|
| `observation_id` | VARCHAR |  |
| `file_id` | VARCHAR |  |
| `source_value` | DOUBLE |  |
| `canonical_value` | DOUBLE |  |
| `abs_difference` | DOUBLE |  |

### `qc_xlsx_placeholder_zero` (table, 28,018 rows)

XLSX zero-fill cells where JSON/XML have no observation. They are preserved but excluded from analytical data.

| column | type | description |
|---|---|---|
| `file_id` | VARCHAR |  |
| `sheet_index` | INTEGER |  |
| `row_num` | INTEGER |  |
| `col_num` | INTEGER |  |
| `cell_ref` | VARCHAR |  |
| `indicator_code` | VARCHAR |  |
| `observation_date` | DATE |  |

## Views

### `v_annual_december` (view, 282 rows)

December-over-December annual inflation for every available indicator.

| column | type | description |
|---|---|---|
| `observation_id` | VARCHAR |  |
| `indicator_code` | VARCHAR |  |
| `family` | VARCHAR |  |
| `coicop_code` | VARCHAR |  |
| `indicator_hy` | VARCHAR |  |
| `indicator_en` | VARCHAR |  |
| `indicator_ru` | VARCHAR |  |
| `comparison_code` | VARCHAR |  |
| `calc_type_id` | INTEGER |  |
| `is_cumulative` | BOOLEAN |  |
| `comparison_hy` | VARCHAR |  |
| `comparison_en` | VARCHAR |  |
| `comparison_ru` | VARCHAR |  |
| `observation_date` | DATE |  |
| `period_year` | INTEGER |  |
| `period_month` | INTEGER |  |
| `value` | DOUBLE |  |
| `change_pct` | DOUBLE |  |
| `unit_code` | VARCHAR |  |
| `unit_hy` | VARCHAR |  |
| `unit_en` | VARCHAR |  |
| `unit_ru` | VARCHAR |  |

### `v_latest_observation` (view, 68 rows)

Latest available month separately for every indicator and comparison base.

| column | type | description |
|---|---|---|
| `observation_id` | VARCHAR |  |
| `indicator_code` | VARCHAR |  |
| `family` | VARCHAR |  |
| `coicop_code` | VARCHAR |  |
| `indicator_hy` | VARCHAR |  |
| `indicator_en` | VARCHAR |  |
| `indicator_ru` | VARCHAR |  |
| `comparison_code` | VARCHAR |  |
| `calc_type_id` | INTEGER |  |
| `is_cumulative` | BOOLEAN |  |
| `comparison_hy` | VARCHAR |  |
| `comparison_en` | VARCHAR |  |
| `comparison_ru` | VARCHAR |  |
| `observation_date` | DATE |  |
| `period_year` | INTEGER |  |
| `period_month` | INTEGER |  |
| `value` | DOUBLE |  |
| `change_pct` | DOUBLE |  |
| `unit_code` | VARCHAR |  |
| `unit_hy` | VARCHAR |  |
| `unit_en` | VARCHAR |  |
| `unit_ru` | VARCHAR |  |

### `v_observation_lineage` (view, 79,554 rows)

Trace any canonical value to its six source representations and original local/remote files.

| column | type | description |
|---|---|---|
| `observation_id` | VARCHAR |  |
| `indicator_code` | VARCHAR |  |
| `comparison_code` | VARCHAR |  |
| `observation_date` | DATE |  |
| `lang` | VARCHAR |  |
| `ext` | VARCHAR |  |
| `file_id` | VARCHAR |  |
| `source_value` | DOUBLE |  |
| `value_difference` | DOUBLE |  |
| `sheet_index` | INTEGER |  |
| `row_num` | INTEGER |  |
| `col_num` | INTEGER |  |
| `cell_ref` | VARCHAR |  |
| `source_section` | VARCHAR |  |
| `source_label` | VARCHAR |  |
| `url` | VARCHAR |  |
| `local_path` | VARCHAR |  |
| `sha256` | VARCHAR |  |

### `v_price_observation` (view, 13,259 rows)

All canonical observations with trilingual labels and derived percentage change (value minus 100).

| column | type | description |
|---|---|---|
| `observation_id` | VARCHAR |  |
| `indicator_code` | VARCHAR |  |
| `family` | VARCHAR |  |
| `coicop_code` | VARCHAR |  |
| `indicator_hy` | VARCHAR |  |
| `indicator_en` | VARCHAR |  |
| `indicator_ru` | VARCHAR |  |
| `comparison_code` | VARCHAR |  |
| `calc_type_id` | INTEGER |  |
| `is_cumulative` | BOOLEAN |  |
| `comparison_hy` | VARCHAR |  |
| `comparison_en` | VARCHAR |  |
| `comparison_ru` | VARCHAR |  |
| `observation_date` | DATE |  |
| `period_year` | INTEGER |  |
| `period_month` | INTEGER |  |
| `value` | DOUBLE |  |
| `change_pct` | DOUBLE |  |
| `unit_code` | VARCHAR |  |
| `unit_hy` | VARCHAR |  |
| `unit_en` | VARCHAR |  |
| `unit_ru` | VARCHAR |  |

### `v_sources` (view, 6 rows)

Complete source-file inventory with page metadata, checksums and workbook statistics.

| column | type | description |
|---|---|---|
| `file_id` | VARCHAR |  |
| `lang` | VARCHAR |  |
| `ext` | VARCHAR |  |
| `url` | VARCHAR |  |
| `original_filename` | VARCHAR |  |
| `media_type` | VARCHAR |  |
| `size_bytes` | BIGINT |  |
| `sha256` | VARCHAR |  |
| `fetched_at` | TIMESTAMP WITH TIME ZONE |  |
| `local_path` | VARCHAR |  |
| `page_title` | VARCHAR |  |
| `page_url` | VARCHAR |  |
| `n_sheets` | BIGINT |  |
| `n_cells` | HUGEINT |  |

