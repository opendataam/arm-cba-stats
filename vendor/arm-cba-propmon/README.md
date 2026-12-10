# Armenia residential property market: CBA data in DuckDB

**English** | [Հայերեն](README.hy.md) | [Русский](README.ru.md)

A reproducible collector, trilingual [DuckDB](https://duckdb.org/) database and executable documentation for the Central Bank of Armenia's [Residential Property Price Index](https://www.cba.am/en/statistics/residential-property-price-index/277). The design follows the companion `arm-tax-stats` project: source manifests, checksums, lossless raw cells, normalized observations, persistent translation memories and executed notebooks.

The snapshot collected on **9 December 2026** contains **18 source files**, **28 indicators**, **1,940 canonical quarterly observations**, **3,880 English/Armenian cell links**, **108 translated Armenian PDF text blocks** and **10 methodology weights**. Data cover **2018Q1–2026Q3**; the currently linked reports cover **2025Q3–2026Q3**.

> The address originally supplied for this project ends in `/2777` and returned HTTP 404 during collection. The live CBA section is `/277`. Both addresses are recorded in `meta_page`.

## Deliverables

- `data/arm_cba_propmon.duckdb` — trilingual analytical database with complete source lineage;
- `data/raw/` — four HTML pages and all XLSX, JSON, XML and PDF sources;
- `data/catalog/` — URLs, reporting periods, file sizes, timestamps and SHA-256 checksums;
- `data/translations/` — persistent label and prose translation memories plus manual overrides;
- `data/parquet/` and `data/arm_cba_propmon.duckdb.zst` — portable snapshots;
- `docs/en/`, `docs/hy/`, `docs/ru/` — localized documentation and executed Jupyter notebooks.

## Install and build

Python 3.10+ and [uv](https://docs.astral.sh/uv/) are recommended. Translations require LM Studio with `translategemma-12b-it`; no external translation service is used.

```bash
make install
lms server start
lms load translategemma-12b-it --ttl 7200
make all
```

`make all` runs catalogue discovery, downloads, an initial build, missing translations, the final build, documentation localization, notebook execution and snapshot export. A complete rebuild from the collected sources without changing translations is:

```bash
make build docs notebook qc
```

Useful commands:

```bash
make qc                 # stored quality checks
make notebook           # execute all three notebooks and save outputs
make lab LANG=ru        # open Russian examples; also en or hy
make lint               # static checks
make snapshot           # verified Parquet and ZStandard snapshots
```

On Windows, run these commands in Git Bash when `make` is available. The Makefile selects `.venv/Scripts/python.exe` automatically. A complete pipeline without `make` is:

```bash
uv venv --allow-existing --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -e '.[dev,notebook,snapshot]'
export PYTHONPATH=src
PY=.venv/Scripts/python.exe
$PY -m arm_cba_propmon catalog
$PY -m arm_cba_propmon fetch
$PY -m arm_cba_propmon build
$PY -m arm_cba_propmon translate
$PY -m arm_cba_propmon build
$PY -m arm_cba_propmon docs
$PY scripts/generate_notebooks.py
$PY scripts/run_notebook.py
$PY -m arm_cba_propmon snapshot
$PY -m arm_cba_propmon qc
```

On Unix, replace `PY` with `.venv/bin/python`. Individual CLI commands accept `catalog`, `fetch`, `build`, `translate`, `docs`, `snapshot` and `qc`.

## Query

```sql
SELECT period_date, label_en, value
FROM v_observation
WHERE series_id = 'index_residential_am'
  AND calc_type_code = 'yoy'
ORDER BY period_date;
```

Use `v_observation` for analysis and `v_observation_lineage` to trace every value to both language-specific XLSX cells. The `series_id`, `calc_type_code`, `unit_code` and `period_date` fields are stable analytical keys; translated labels are for presentation, not for joining.

## Main objects

| Object | Contents |
|---|---|
| `v_observation` | 1,940 quarterly values with trilingual labels and units |
| `observation_source`, `v_observation_lineage` | English and Armenian source-cell lineage for every observation |
| `dim_series`, `dim_calc_type`, `dim_unit` | Trilingual analytical dimensions |
| `meta_page`, `meta_file`, `meta_sheet` | Source inventory, checksums and parsing status |
| `raw_xlsx_cell` | Lossless cells from both complete workbooks |
| `raw_pdf_page`, `pdf_link` | Complete extracted PDF text and embedded links |
| `pdf_text_unit` | Significant Armenian narrative, captions and tables translated into English and Russian |
| `methodology_weight` | 2025 aggregation weights from methodology Figure 2 |
| `translation` | Translation provenance, model and review status |
| `qc_summary` | Build-time quality checks |

## Jupyter notebooks

- [English examples](docs/en/examples.ipynb)
- [Հայերեն օրինակներ](docs/hy/examples.ipynb)
- [Русские примеры](docs/ru/examples.ipynb)

Each notebook contains 18 practical sections and 12 charts covering source inventory, trilingual search, base indices, annual and quarterly changes, cumulative changes, geography, transaction counts and values, derived average transaction value, methodology weights, PDF search, quality checks and source-cell lineage. Outputs are saved for direct reading.

## Repository layout

```text
├── Makefile                     reproducible pipeline
├── pyproject.toml               package and dependencies
├── src/arm_cba_propmon/
│   ├── catalog.py, fetch.py     discovery, downloads and validation
│   ├── xlsx.py, pdf.py          source-specific parsers
│   ├── translations.py, prose.py local Translategemma and persistent caches
│   ├── build.py                 atomic DuckDB rebuild
│   ├── docs.py                  inventory, dictionary and localization
│   └── snapshot.py              verified Parquet and ZStandard export
├── sql/                         schema, analytical views and quality checks
├── scripts/                     notebook generation, execution and JupyterLab settings
├── data/
│   ├── raw/                     immutable collected sources
│   ├── catalog/                 source manifests
│   ├── translations/            translation memories and overrides
│   └── parquet/                 portable table/view snapshots
└── docs/en, docs/hy, docs/ru    localized documentation and notebooks
```

## Important caveats

- The source exports label price-index columns with `(%)` even in base-index mode. The database treats calculation type `22` as an index level with **2018 = 100**, not as a percentage change.
- `yoy`, `qoq` and `ytd_yoy` are distinct measures. Do not mix them in a single time series.
- Transaction values are stored in **billion AMD** and counts in transactions. Average transaction values shown in notebooks are derived as `value / count × 1000`, giving million AMD; they are not average property prices or prices per square metre.
- English and Armenian XLSX values are paired by sheet and cell coordinates and must agree exactly. No value is silently averaged or corrected.
- PDF chart values that duplicate XLSX series are not digitized. Full extracted PDF text is retained; significant Armenian text blocks are machine-translated and marked unreviewed.
- Only documents linked from the live CBA pages at collection time are included. The page does not currently link quarterly reports before 2025Q3.
- Manual terminology belongs in `data/translations/overrides.csv`; machine output is not represented as human-reviewed.

## Documentation

[Sources](docs/en/sources.md) · [Database](docs/en/database.md) · [Data quality](docs/en/data_quality.md) · [Maintenance](docs/en/maintenance.md) · [Inventory](docs/en/inventory.md) · [Data dictionary](docs/en/data_dictionary.md)

Data source: Central Bank of Armenia, <https://www.cba.am>. Source-data rights remain with the publisher. No repository-code licence has been selected.
