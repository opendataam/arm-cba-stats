# Central Bank of Armenia statistics in DuckDB

**English** | [Հայերեն](README.hy.md) | [Русский](README.ru.md)

A reproducible collector and trilingual [DuckDB](https://duckdb.org/) database for the Central Bank of Armenia [statistics portal](https://www.cba.am/en/statistics). The project recursively archives the English and Armenian portal, converts complete data exports to normalized observations, preserves linked XLS/XLSX/PDF content and integrates the existing `arm-cba-pricemon` and `arm-cba-propmon` projects. Its provenance and reproducibility design follows `arm-tax-stats`.

The current snapshot contains **352 HTML pages**, **467 successfully downloaded files** (256 complete exports and 211 linked documents), **471,175 analytical observations**, **2,282,448 preserved workbook cells** and **2,468 extracted PDF pages**. The translation pipeline covers **18,446 significant Armenian source strings**.

## Deliverables

- `data/arm_cba_stats.duckdb` — consolidated database with generic CBA series and complete `price` and `property` schemas;
- `data/raw/pages/` and `data/raw/files/` — archived HTML and original source files;
- `data/catalog/` — recursive page/file manifests, checksums, download and extraction diagnostics;
- `data/translations/` — persistent local TranslateGemma memory and optional terminology overrides;
- `data/parquet/` and `data/arm_cba_stats.duckdb.zst` — verified portable snapshots;
- `vendor/arm-cba-pricemon/` and `vendor/arm-cba-propmon/` — integrated source code, raw data and specialist databases;
- `docs/en/`, `docs/hy/`, `docs/ru/` — localized documentation and executed Jupyter notebooks.

## Install and build

Python 3.10+ is required. `make install` uses `uv` when available. The two legacy DOC files also require `antiword` on `PATH`; DOCX and all other formats use project Python dependencies. Translation uses only **`translategemma-12b-it`** through LM Studio's OpenAI-compatible API at `http://127.0.0.1:1234`; no external translation service is called.

```bash
make install
lms server start
lms load translategemma-12b-it --ttl 7200
make all
```

`make all` performs recursive catalogue discovery, downloads, integration, an initial build, missing translations, the final build, documentation localization, notebook execution and verified snapshot export. `make catalog` resumes from archived pages; use `PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_stats catalog --refresh` to refresh the website snapshot.

A complete rebuild without network access is:

```bash
make integrate build docs notebook snapshot qc
```

On Windows, run commands in Git Bash. The Makefile selects `.venv/Scripts/python.exe` automatically. Useful commands include `make qc`, `make lint`, `make notebook` and `make lab LANG=ru` (also `en` or `hy`).

## Query

```python
import duckdb

con = duckdb.connect("data/arm_cba_stats.duckdb", read_only=True)
rows = con.execute("""
    SELECT dataset_en, series_en, observation_date, value
    FROM v_observation
    WHERE origin = 'pricemon'
      AND series_id = 'cpi'
      AND comparison_code = 'same_period_previous_year'
    ORDER BY observation_date DESC
    LIMIT 12
""").fetchall()
con.close()
```

Use stable identifiers (`dataset_id`, `series_id`, `comparison_code`, `observation_id`) for joins. Trilingual labels are presentation fields. `v_latest_observation` returns the latest period per series and comparison basis; `v_observation_lineage` traces values to source URLs, files and checksums.

## Main objects

| Object | Contents |
|---|---|
| v_observation | Unified generic, price and property long-format observations |
| observation / dim_series / dim_dataset | Normalized generic CBA exports and trilingual dimensions |
| price.* | Complete specialist price-statistics tables imported from arm-cba-pricemon |
| property.* | Complete specialist residential-property tables imported from arm-cba-propmon |
| meta_page / meta_file / meta_extraction | Source inventory, checksums and explicit parser outcomes |
| raw_xlsx_cell / raw_pdf_page / raw_document_text | Lossless workbook cells and complete extracted PDF/DOC/DOCX text |
| observation_source / v_observation_lineage | Value-level source provenance |
| source_text / translation / pdf_text_unit | Armenian sources, official English context and local English/Russian translations |
| qc_summary | Build-time completeness, integrity and translation checks |

## Jupyter notebooks

- [English examples](docs/en/examples.ipynb)
- [Հայերեն օրինակներ](docs/hy/examples.ipynb)
- [Русские примеры](docs/ru/examples.ipynb)

Each notebook contains read-only SQL, practical examples across the monetary, financial, external, real-sector, price and property datasets, source documents, translations and quality checks, with numerous tables and charts. Outputs are stored for direct reading. Run `make notebook` to reproduce all three.

## Important caveats

- Generic analytical observations come from complete JSON exports. Values retain their published units and are never implicitly rescaled. The generic schema does not infer a common unit or comparison basis from heterogeneous labels.
- Linked XLS/XLSX publications have heterogeneous layouts. Every non-empty cell is preserved in `raw_xlsx_cell`; they are not falsely coerced into one time-series model. Complete JSON exports supply the normalized generic series.
- `period_date` uses the first day of the published year, month, quarter or exact date as a sorting key. The original `period_label` is always retained. Unparsed period labels remain available with a null date.
- Price indices around 100 are not percentage changes; specialist price views provide derived changes. Property calculation modes and units must not be mixed.
- Only documents linked from the recursively discovered statistics portal at collection time are included. Broken links and parser failures remain visible in `meta_file` and `meta_extraction`.
- Official English labels are preserved in `en_official`. Other English and Russian outputs are machine-generated locally, marked unreviewed and cached. Required coverage is limited to analytical labels, notes and methodology; full PDF/workbook prose remains available in Armenian. Manual terminology belongs in `data/translations/overrides.csv`.

## Documentation

[Sources](docs/en/sources.md) · [Database](docs/en/database.md) · [Data quality](docs/en/data_quality.md) · [Translations](docs/en/translations.md) · [Maintenance](docs/en/maintenance.md) · [Inventory](docs/en/inventory.md) · [Data dictionary](docs/data_dictionary.md)

Data source: Central Bank of Armenia, <https://www.cba.am>. Some source pages attribute data to other official publishers. Source-data rights remain with the original publishers. No repository-code licence has been selected.
