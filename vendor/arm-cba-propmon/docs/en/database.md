# Database design

The DuckDB database separates canonical observations, source editions, analytical dimensions and document text. This avoids duplicating the time series merely because the publisher provides two languages.

## Observation model

`observation` contains one value per `series_id`, `calc_type_id` and quarter-end `period_date`. `observation_source` connects that value to the English and Armenian cells. `v_observation` joins labels and units for analysis; `v_observation_lineage` expands the two source links and adds URLs, paths and checksums.

`dim_series.series_kind` distinguishes `price_index`, `transaction_count` and `transaction_value`. `property_type` is `residential`, `apartment` or `house`. `geography_code` is stable and language-independent. Native units belong to series; price-change and base-index units belong to calculation types.

## Calculation types

| ID | Code | Meaning | Unit |
|---:|---|---|---|
| 1 | `value` | Native transaction count or value | piece or billion AMD |
| 5 | `qoq` | Change from the previous quarter | percent |
| 7 | `yoy` | Change from the same quarter of the previous year | percent |
| 15 | `ytd_yoy` | Cumulative change from the same period of the previous year | percent |
| 22 | `base_index` | Index level | 2018 = 100 |

## Documents and translations

`raw_xlsx_cell` stores all non-empty workbook cells. `raw_pdf_page` stores complete extracted text for every PDF page, while `pdf_link` stores external annotations. `pdf_text_unit` selects significant Armenian narrative, headings, captions and table blocks and adds English and Russian translations.

`translation` is the persistent Armenian-centred memory. Official CBA English indicator labels are identified separately from machine translations. Russian labels and Armenian PDF translations use local `translategemma-12b-it` through LM Studio. `reviewed = false` means that no human terminology review is claimed.

## Methodology weights

`methodology_weight` contains the ten 2025 weights printed in Figure 2 of the English methodology. Values are fractions: 79.6% is stored as 0.796. `series_id` connects weights to the corresponding price-index series.

## Quality checks

`qc_summary` is regenerated on every build. `ERROR` prevents replacement of the working database. `WARN` is used only for incomplete translation coverage during the initial pre-translation build; a finished build should contain only `OK` rows.

See the [data dictionary](data_dictionary.md) for every table and column, and the [examples notebook](examples.ipynb) for executable queries.
