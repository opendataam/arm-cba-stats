# Central Bank of Armenia price statistics in DuckDB

**English** | [Հայերեն](README.hy.md) | [Русский](README.ru.md)

A reproducible collector, trilingual [DuckDB](https://duckdb.org/) database and executable Jupyter examples for the Central Bank of Armenia (CBA) [Price statistics section](https://www.cba.am/en/statistics/price-statistics/27). The repository follows the source-lineage, quality-check and documentation approach used in `arm-tax-stats`.

The current snapshot contains **13,259 canonical monthly observations** for **18 indicators** and four comparison bases. Headline CPI and broad groups begin in January 1993; the current export extends through November 2026. All six complete English/Armenian XLSX, JSON and XML exports are preserved, with **79,554 value-level lineage records** and **57,896 raw XLSX cells**.

## Deliverables

- `data/arm_cba_pricemon.duckdb` — consolidated analytical database with trilingual dimensions, source lineage and quality checks;
- `data/raw/` — two source HTML pages and all six complete XLSX/JSON/XML exports;
- `data/catalog/` — URLs, original filenames, retrieval timestamps, sizes and SHA-256 checksums;
- `data/translations/` — persistent TranslationGemma memory for 27 Armenian source strings, with 54 English/Russian outputs and terminology overrides;
- `data/parquet/` — every table and view as a separately verified Parquet file, plus a manifest;
- `docs/en/`, `docs/hy/`, `docs/ru/` — localized documentation and executed notebooks with 17 sections and 15 charts each.

## Data scope

| indicator family | codes | coverage and comparison bases |
|---|---|---|
| Headline CPI | `cpi` | previous period from 1993-01; other bases from 1993/1994 |
| Core inflation | `core_adjusted`, `core_exclusion` | 2002-01 onward for previous period; 2003-01 onward for year-ago comparison |
| COICOP divisions | `coicop_01` … `coicop_12` | 2017-01 onward; 12 consumer-basket divisions |
| Broad groups | `food_goods`, `non_food_goods`, `services` | long series from 1993/1994 |

Published values are indices around 100, **not percentage changes**. The stored `value` is never rescaled. Views provide `change_pct = value - 100`; for example, 104.3 becomes 4.3%.

| comparison code | CBA calculation ID | meaning |
|---|---:|---|
| `previous_period` | 5 | month compared with the previous month |
| `same_period_previous_year` | 7 | month compared with the same month of the previous year |
| `december_previous_year` | 6 | month compared with December of the previous year |
| `same_period_previous_year_cumulative` | 15 | elapsed-year average compared with the corresponding previous-year period |

See [source details](docs/en/sources.md) and [important data-quality notes](docs/en/data_quality.md).

## Install and build

Python 3.10+ is required. With `make`:

```bash
make install
make all
```

`make all` runs collection, an initial build, local translation, the final build, generated documentation, all three notebooks and verified Parquet export. To rebuild entirely from the preserved raw snapshot without network access:

```bash
make build
make docs
make notebook
make snapshot
```

On Windows without `make`, run the module from the repository root in Git Bash:

```bash
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon all
```

The individual commands are `collect`, `build`, `translate`, `docs`, `notebook`, `snapshot` and `qc`. See [maintenance](docs/en/maintenance.md).

### TranslationGemma in LM Studio

Translation uses only the locally installed **`translategemma-12b-it`** through LM Studio's OpenAI-compatible API at `http://127.0.0.1:1234`. No external translation service is called.

```bash
lms server start
lms load translategemma-12b-it
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon translate
```

The full translation prompt includes the official English CBA label as terminology context and a small glossary for Armenian abbreviations. Prompt version, model and review status are stored in `translation`. Official English labels remain in `en_official` and are preferred in analytical dimensions; Russian labels and model-produced English alternatives come from TranslationGemma. Cached translations make later builds offline and reproducible. Machine outputs are not represented as human-reviewed.

## Query

Open the database read-only and select the latest year-over-year CPI observations:

```python
import duckdb

con = duckdb.connect("data/arm_cba_pricemon.duckdb", read_only=True)
rows = con.execute("""
    SELECT indicator_code, indicator_en, observation_date, value, change_pct
    FROM v_latest_observation
    WHERE comparison_code = 'same_period_previous_year'
    ORDER BY family, coicop_code, indicator_code
""").fetchall()
con.close()
```

Useful objects:

| object | contents |
|---|---|
| `v_price_observation` | complete long-format series with Armenian, English and Russian labels and derived percentage change |
| `v_latest_observation` | latest month for each indicator/comparison pair |
| `v_annual_december` | December-over-December inflation; not annual-average inflation |
| `v_observation_lineage` | six JSON/XML/XLSX representations of every value, including XLSX coordinates |
| `price_observation` | canonical full-precision observations from English JSON |
| `dim_indicator`, `dim_comparison`, `dim_unit` | stable codes and trilingual descriptive dimensions |
| `translation`, `source_text`, `source_note` | model outputs, official English context and source attribution |
| `qc_summary` | build-time completeness, cross-format, date, workbook and translation checks |
| `raw_xlsx_cell` | lossless non-empty source cells, including technical zero placeholders |

The generated [data dictionary](docs/data_dictionary.md) lists every column and DuckDB catalog comment.

## Jupyter notebooks

- [English examples](docs/en/examples.ipynb)
- [Հայերեն օրինակներ](docs/hy/examples.ipynb)
- [Русские примеры](docs/ru/examples.ipynb)

Each notebook executes read-only SQL and saves its tables and charts. Topics include source inventory, coverage, latest values, long-run and December inflation, monthly seasonality, core methods, COICOP groups, broad groups, cumulative indices, distributions, extremes, independent arithmetic reconciliation, translations, quality checks and cell-level lineage.

```bash
make notebook          # execute all three and save outputs
make lab LANG=en      # open interactively; use hy or ru for other languages
```

## Repository layout

```text
├── Makefile
├── pyproject.toml
├── src/arm_cba_pricemon/
│   ├── collect.py        CBA pages and complete exports → raw snapshot/catalogs
│   ├── parser.py         JSON/XML/XLSX alignment and value lineage
│   ├── xlsx.py           streaming lossless XLSX reader
│   ├── build.py          atomic DuckDB build
│   ├── translations.py   local TranslationGemma client and translation memory
│   ├── docs.py           generated inventories and data dictionary
│   └── snapshot.py       verified Parquet export
├── sql/
│   ├── schema.sql
│   ├── views.sql
│   └── qc.sql
├── scripts/
│   ├── generate_notebooks.py
│   ├── run_notebook.py
│   └── jupyter_lab_config.py
├── data/
│   ├── raw/  catalog/  translations/  parquet/
│   └── arm_cba_pricemon.duckdb
└── docs/
    ├── en/  hy/  ru/
    └── data_dictionary.md
```

## Important caveats

- XLSX uses zero to fill unavailable cells. JSON/XML omit them. The build excludes **28,018** such placeholders from analytical observations but preserves them in `raw_xlsx_cell` and `qc_xlsx_placeholder_zero`.
- Do not combine different comparison bases in one sum or treat December-over-December inflation as an annual average.
- Core inflation is absent from the December and cumulative comparison sheets by source design. One source value, Communication cumulative for January 2017, is absent and is not imputed.
- Current headline data extend through November 2026; core inflation currently ends in October 2026. `v_latest_observation` handles these different endpoints per series.
- The snapshot preserves current complete exports, not a history of CBA revisions. Early high-inflation values are retained without smoothing.
- Armenian and English JSON values agree exactly. Serialization differences across XLSX/XML are at most about `5e-12` index points and are checked against a strict `1e-8` threshold.

## Documentation

- [Sources](docs/en/sources.md) · [Database](docs/en/database.md) · [Data quality](docs/en/data_quality.md)
- [Translation pipeline](docs/en/translations.md) · [Maintenance](docs/en/maintenance.md) · [Inventory](docs/en/inventory.md)
- [Armenian documentation](docs/hy/) · [Русская документация](docs/ru/)

Data source: Central Bank of Armenia, <https://www.cba.am>. The page attributes CPI data to the Statistical Committee of the Republic of Armenia. No code license has been selected; rights in source data remain with the original publishers.
