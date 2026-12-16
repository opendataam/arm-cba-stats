# Database design

The main schema separates provenance, raw content, analytical observations and translations. `dim_dataset` identifies CBA sections. `dim_series` identifies a row within an exported table; `observation` stores one numeric value per series and original period label. `observation_source` retains both language-specific JSON values and their difference from the canonical English value.

## Generic series

Generic series carry `frequency`, `measure_code` and `unit_code`, with `unit_basis` and `unit_note` explaining how the unit was established. `dim_unit` describes every unit code with its base unit and multiplier. `series_id` is derived from the section, export table label and normalized English row label, so it stays stable when CBA inserts or reorders other rows; `table_index` and `row_index` keep the source position, and `table_key` names the source table, so series that share a label (for example in the NACE 1.1 and NACE 2 tables of section 307) remain distinguishable. `observation.value_status` flags zeros at series edges, and `observation.scale_factor` corrects documented periods published at another scale: `value * scale_factor` is expressed in the series unit. Sections whose export is byte-identical to another section's are normalized once and linked through `dim_dataset.duplicate_of`.

## Workbook series

Exchange rates (section 227), interest rates (221), GDP by production and expenditure (28 and 297), historical GDP compiled under SNA 1993 by production, expenditure and income (307), money transfers of individuals by country (194, 247 and 251), loans to residents by sector (233) and household inflation expectations (103) have no complete JSON export. The tables declared in `workbook_series.py` are read from `raw_xlsx_cell` and stored in the same `dim_series` and `observation` tables with `source_kind = 'workbook'` and `source_file_id` pointing to the English workbook. Each declaration fixes the table layout, frequency, measure and unit, and the unit is checked against the sheet title. Armenian labels come from the Armenian workbook, whose series are matched by equal values. `observation_source.source_section` holds `sheet!cell` for both language versions, and `meta_workbook_table` records the outcome of every table.

## REPO operations

The REPO workbook of section 288 lists operations by day, currency, security type, counterparty pair and term rather than time series, so it is stored as `repo_operation`, one row per source row, with Armenian labels matched by date, amounts, deals and term and Russian labels of the categories. Amounts are AMD equivalents: the workbook states no unit, and USD, EUR and RUB operations have the magnitude of AMD operations. Rates are kept in percent; the workbook stores them as Excel fractions formatted as percentages. `v_repo_daily` derives daily totals by currency with turnover-weighted rates and terms.

## Series hierarchy

CBA tables list aggregates and their components as flat rows: in the international investment position and external debt an aggregate precedes its components, in loans by region it follows them, and the balance of payments interleaves net, credit and debit rows. `hierarchy.py` infers the tree from the values. Within one table, frequency and additive unit (amounts and counts), a row is the parent of a contiguous group of rows directly above or below it when it equals their sum in at least 80% of the checked periods; deeper groups are found first, so every group consists of complete subtrees. Net, credit and debit entries, financial assets and liabilities, and the kinds of change in the investment position form separate trees. A further group equal to the same total is stored as an alternative breakdown (`hierarchy_breakdown` 2 and higher, such as transport by type and by mode); a net row equal to the difference of two adjacent rows takes them with `hierarchy_sign` +1 and −1 (exports and imports, assets and liabilities); and a least-squares fit finds components separated by rows of an incomplete breakdown. All-zero rows cannot be placed by their values and follow their labels. `dim_series` stores `parent_series_id`, `hierarchy_breakdown`, `hierarchy_sign`, `hierarchy_level` and `is_aggregate`; `series_breakdown` records for every breakdown the checked and matching periods and the largest difference; and `v_series_hierarchy` adds label paths in three languages, such as Assets > Direct investment.

## Unified views and specialist schemas

`v_observation` unions generic observations with the specialist price and property tables and exposes `table_key` with trilingual table names, `frequency`, `comparison_code`, `unit_code`, the published `value`, `value_in_unit` and `value_status` for all three sources. The `price` and `property` schemas preserve all base tables from their source projects, so specialist dimensions, comparison bases, units and quality tables remain available. `v_latest_observation` and `v_observation_lineage` provide cross-project analysis and provenance.

## Raw content

Raw workbook cells are stored by file, sheet, row and column, with text, numeric, Boolean and formula fields. PDF pages retain complete extracted text and embedded links. Significant Armenian PDF blocks additionally appear in `pdf_text_unit`. Ordered text from legacy DOC and modern DOCX files is preserved in `raw_document_text`; trilingual joins are available through `v_document_text` and `v_workbook_text`.

## Data dictionary

See the generated [data dictionary](../data_dictionary.md) for every main-schema column and catalog comment. Imported table columns are also listed there; their complete documentation remains in the corresponding `vendor/` project.
