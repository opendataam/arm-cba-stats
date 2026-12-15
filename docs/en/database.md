# Database design

The main schema separates provenance, raw content, analytical observations and translations. `dim_dataset` identifies CBA sections. `dim_series` identifies a row within an exported table; `observation` stores one numeric value per series and original period label. `observation_source` retains both language-specific JSON values and their difference from the canonical English value.

`v_observation` unions generic observations with the specialist price and property tables. The `price` and `property` schemas preserve all base tables from their source projects, so specialist dimensions, comparison bases, units and quality tables remain available. `v_latest_observation` and `v_observation_lineage` provide cross-project analysis and provenance.

Raw workbook cells are stored by file, sheet, row and column, with text, numeric, Boolean and formula fields. PDF pages retain complete extracted text and embedded links. Significant Armenian PDF blocks additionally appear in `pdf_text_unit`. Ordered text from legacy DOC and modern DOCX files is preserved in `raw_document_text`; trilingual joins are available through `v_document_text` and `v_workbook_text`.

See the generated [data dictionary](../data_dictionary.md) for every main-schema column and catalog comment. Imported table columns are also listed there; their complete documentation remains in the corresponding `vendor/` project.
