# Database design

The working database is `data/arm_cba_pricemon.duckdb`. It is rebuilt atomically: schema creation, parsing and quality checks take place in `arm_cba_pricemon.building.duckdb`, and an `ERROR` prevents replacement of the existing database.

## Observation model

`price_observation` contains one canonical row per `indicator_code`, `comparison_code` and month-end `observation_date`. Its surrogate `observation_id` is a deterministic hash of those natural keys. `value` is the full-precision English JSON index. `period_year` and `period_month` are explicit for convenient filtering.

| comparison code | canonical rows | first source month |
|---|---:|---|
| `previous_period` | 3,652 | 1993-01 |
| `same_period_previous_year` | 3,580 | 1994-01 |
| `december_previous_year` | 3,020 | 1993-01 |
| `same_period_previous_year_cumulative` | 3,007 | 1994-01 |

The four series concepts must remain separate. `v_price_observation` exposes all trilingual labels and adds `change_pct = value - 100`. No scaling is applied to `value`.

`v_latest_observation` uses a window function to select the latest date independently for each indicator and comparison code. `v_annual_december` filters year-ago observations to December; it does not calculate annual-average inflation.

## Dimensions

- `dim_indicator`: 18 stable indicator codes, source order, family, optional two-digit COICOP code, original Armenian label, official English label and TranslationGemma Russian label.
- `dim_comparison`: four comparison codes, CBA calculation ID, section order, monthly period code, cumulative flag and trilingual labels.
- `dim_unit`: the single `percent_index` unit. Values remain published indices around 100; the unit is not a stored percentage change.
- `meta_language`: Armenian, English and Russian language metadata. Russian is a consolidated-database target language, not a CBA page language in this section.

Official English is deliberately retained instead of replacing it with a machine alternative. Both model outputs remain available in `translation`.

## Provenance and lossless storage

`observation_source` has six rows per canonical observation, one for each language/format combination. It stores the representation's numeric value, difference from canonical JSON, source section and original label. XLSX rows additionally store sheet, row, column and cell reference.

`v_observation_lineage` joins these records to canonical natural keys and `meta_file`, exposing source URL, local path and SHA-256. Example:

```sql
SELECT indicator_code, comparison_code, observation_date,
       lang, ext, source_value, cell_ref, url
FROM v_observation_lineage
WHERE observation_id = (
    SELECT observation_id FROM v_latest_observation
    WHERE indicator_code = 'cpi' AND comparison_code = 'previous_period'
)
ORDER BY lang, ext;
```

`raw_xlsx_cell` preserves every non-empty XLSX cell, including text, numeric value, optional Boolean, formulas and coordinates. `meta_sheet` accounts for source rows, cells, numeric cells, parsed observations and zero placeholders on all eight worksheets.

`meta_page` and `meta_file` are the immutable-snapshot provenance layer. `v_sources` combines file metadata with workbook statistics.

## Text and translations

- `source_text`: stable text ID, text type, source key, Armenian original and official English counterpart where available.
- `translation`: TranslationGemma English/Russian outputs, official English context, method, model, prompt version and human-review flag.
- `source_note`: trilingual source attribution and its CBA URL.

The model's English output does not overwrite `en_official`. This separation makes terminology provenance explicit and allows future curated overrides without losing the publisher's wording.

## Quality objects

`qc_summary` contains build-time results. `qc_value_mismatch` retains cross-format differences above `1e-8`. `qc_xlsx_placeholder_zero` records technical zero-fill cells excluded from observations. Quality checks are generated in `sql/qc.sql` on every build.

## Common queries

Latest COICOP year-over-year changes:

```sql
SELECT coicop_code, indicator_en, observation_date, change_pct
FROM v_latest_observation
WHERE family = 'coicop' AND comparison_code = 'same_period_previous_year'
ORDER BY coicop_code;
```

Monthly headline changes without placeholder zeros:

```sql
SELECT observation_date, value, change_pct
FROM v_price_observation
WHERE indicator_code = 'cpi' AND comparison_code = 'previous_period'
ORDER BY observation_date;
```

Trilingual codebook:

```sql
SELECT indicator_code, family, coicop_code, label_hy, label_en, label_ru
FROM dim_indicator ORDER BY source_order;
```

The generated [data dictionary](../data_dictionary.md) gives exact column types, row counts and catalog comments for every table and view.
