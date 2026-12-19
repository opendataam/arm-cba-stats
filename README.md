# Central Bank of Armenia statistics in DuckDB

**English** | [Հայերեն](README.hy.md) | [Русский](README.ru.md)

A reproducible collector and trilingual [DuckDB](https://duckdb.org/) database for the Central Bank of Armenia [statistics portal](https://www.cba.am/en/statistics). The project recursively archives the English and Armenian portal, converts complete data exports to normalized observations, preserves linked XLS/XLSX/PDF content and integrates the existing `arm-cba-pricemon` and `arm-cba-propmon` projects. Its provenance and reproducibility design follows `arm-tax-stats`.

The current snapshot contains **352 HTML pages**, **467 successfully downloaded files** (256 complete exports and 211 linked documents), **859,083 analytical observations**, **2,282,448 preserved workbook cells** and **2,468 extracted PDF pages**. The translation pipeline covers **26,030 significant Armenian source strings**.

## Download

Ready-made snapshots are published in [GitHub Releases](https://github.com/opendataam/arm-cba-stats/releases) under tags made of `data-` and the date the portal was catalogued. Each release contains the compressed database `arm_cba_stats.duckdb.zst` (restore it with `zstd -d arm_cba_stats.duckdb.zst`), `arm_cba_stats-parquet.zip` with every table and view as Parquet, `arm_cba_stats-raw.zip` with the archived pages, original source files and catalogues, `release.json` with the commit, source dates, counts and quality checks, and `SHA256SUMS`.

## Deliverables

- `data/arm_cba_stats.duckdb` — consolidated database with generic CBA series and complete `price` and `property` schemas;
- `data/raw/pages/` and `data/raw/files/` — archived HTML and original source files;
- `data/catalog/` — recursive page/file manifests, checksums, download and extraction diagnostics;
- `data/translations/` — persistent local TranslateGemma memory and optional terminology overrides;
- `data/parquet/` and `data/arm_cba_stats.duckdb.zst` — verified portable snapshots written by `make snapshot`, with the checksum of the database they were taken from in `data/parquet/manifest.json`; they are build outputs, not kept in git;
- `data/release/` — release files staged by `make release` from the snapshot and the raw sources (see Download), not kept in git;
- `vendor/arm-cba-pricemon/` and `vendor/arm-cba-propmon/` — integrated source code, raw data and specialist databases;
- `docs/en/`, `docs/hy/`, `docs/ru/` — localized documentation and executed Jupyter notebooks.

## Install and build

The project uses Python 3.12: `make install` creates `.venv` with `uv` (`uv venv --python 3.12`) and falls back to `python3 -m venv` without `uv`; the package itself supports Python 3.10+. The two legacy DOC files also require `antiword` on `PATH`; DOCX and all other formats use project Python dependencies. Translation uses only **`translategemma-12b-it`** through LM Studio's OpenAI-compatible API at `http://127.0.0.1:1234`; no external translation service is called.

```bash
make install
lms server start
lms load translategemma-12b-it --ttl 7200
make all
```

`make all` performs recursive catalogue discovery, downloads, integration, an initial build, missing translations, the final build, documentation localization, notebook execution and verified snapshot export. `make catalog` resumes from archived pages; use `PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_stats catalog --refresh` (`.venv/bin/python` on Linux) to refresh the website snapshot.

A complete rebuild without network access is:

```bash
make integrate build docs notebook snapshot qc
```

On Windows, run `make` from PowerShell, cmd or Git Bash; it also works in WSL and Linux. The Makefile selects `.venv/Scripts/python.exe` or `.venv/bin/python` automatically. Useful commands include `make qc`, `make lint`, `make test`, `make notebook` and `make lab LANG=ru` (also `en` or `hy`).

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
```

Generic CBA series are selected the same way. Every series has a `frequency`, a measure in `comparison_code` and a `unit_code` described in `dim_unit`:

```python
rows = con.execute("""
    SELECT o.series_en, o.observation_date, o.value_in_unit, u.label_en AS unit
    FROM v_observation o JOIN dim_unit u USING (unit_code)
    WHERE o.dataset_id = 'cba_187' AND o.frequency = 'quarterly'
      AND o.comparison_code = 'value' AND o.value_status = 'reported'
    ORDER BY o.series_id, o.observation_date
""").fetchall()
con.close()
```

Use stable identifiers (`dataset_id`, `series_id`, `comparison_code`, `observation_id`) for joins. A generic `series_id` such as `cba_50_m_val_56626c3972` encodes the section, frequency and measure, followed by a hash of the export table label and the normalized English row label. It therefore does not change when CBA inserts or reorders other rows; it changes only when the row label itself changes. Trilingual labels are presentation fields. `v_latest_observation` returns the latest period per series and comparison basis; `v_observation_lineage` traces values to source URLs, files and checksums.

## Main objects

| Object | Contents |
|---|---|
| v_observation | Unified generic, price and property long-format observations |
| observation / dim_series / dim_dataset | Normalized generic CBA exports with frequency, measure, unit, edge-zero status and trilingual dimensions |
| dim_unit | Units and scales of every unit_code in v_observation |
| price.* | Complete specialist price-statistics tables imported from arm-cba-pricemon |
| property.* | Complete specialist residential-property tables imported from arm-cba-propmon |
| meta_page / meta_file / meta_extraction | Source inventory, checksums and explicit parser outcomes |
| meta_workbook_table | Outcome of every normalized workbook table: files, series, Armenian matches and errors |
| repo_operation / v_repo_daily | REPO market operations of section 288 and their daily totals by currency |
| market_operation / v_market_daily / meta_market_table | Operations of the secondary government-bond market (286), interbank loans (290) and FX swaps (292), their daily totals and parsing outcome |
| v_file_coverage | How far every catalogued file is processed: normalized, export copy, duplicate, text only or raw cells only |
| v_series_hierarchy / series_breakdown | Additive hierarchy of generic series (parent, breakdown, sign, level, label paths) and the evidence that each breakdown adds up |
| source_error / repeated_period / series_match / v_cross_section_difference | Values that CBA published wrongly, with evidence; table columns that repeat the previous period; series of two sections that publish the same indicator and the periods in which they disagree |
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

- Generic analytical observations come from complete JSON exports. Values retain their published units and are never rescaled. Frequency and measure come from the export table label (for example `value, quarter`). Units come from the English or Armenian row label; where the labels state only a currency, the scale is assigned by a documented rule in `data/metadata/unit_rules.csv`. `dim_series.unit_basis` records whether a unit was stated (`label`), established by equality with a labelled series of another section (`cross_check`) or inferred from magnitudes (`inferred`).
- Linked XLS/XLSX publications have heterogeneous layouts. Every non-empty cell is preserved in `raw_xlsx_cell`. Complete JSON exports supply most normalized generic series; in addition, the workbook tables declared in `src/arm_cba_stats/workbook_series.py` (exchange rates, interest rates, GDP, money transfers, loans by sector and inflation expectations) are normalized with the same fields and `dim_series.source_kind = 'workbook'`, and 32 tables of the Armenian-only monthly Statistical overview (section 261) are merged over its editions by `bulletin.py` with `source_kind = 'bulletin'`. Other workbooks are not coerced into a time-series model.
- `period_date` and `observation_date` are period end dates as published by CBA (2025-03-31 for 2025 Q1, 2025-12-31 for 2025). `period_month` is empty for quarterly and annual series, and `period_quarter` is empty for annual series. The original `period_label` is always retained.
- CBA exports write 0 both for true zeros and for periods outside an indicator's compiled range. Zero runs at the start or end of a series and all-zero series are flagged in `value_status` (`leading_zero`, `trailing_zero`, `all_zero_series`); treat them as missing unless a true zero is known. Zero exchange rates or index levels (`implausible_zero`) and isolated spikes of rates, shares, exchange rates and indices (`implausible_spike`) keep their published value but are flagged as well; treat them as missing too. So are values that CBA published wrongly (`source_error`), which `data/metadata/source_errors.csv` documents with evidence.
- Some portal sections serve a byte-identical export of another section (273 and 275, 51 and 245). Such data is normalized once, under the lower section number, and `dim_dataset.duplicate_of` links the other section to it.
- Price indices around 100 are not percentage changes; specialist price views provide derived changes. Property calculation modes and units must not be mixed.
- Only documents linked from the recursively discovered statistics portal at collection time are included. Broken links and parser failures remain visible in `meta_file` and `meta_extraction`.
- `dim_series.parent_series_id` links a component to the aggregate it adds up to. The hierarchy is inferred from the values: an aggregate equals the signed sum of a group of rows of the same table in the checked periods, and `series_breakdown` keeps the evidence. Rows of incomplete breakdowns and memorandum items stay without a parent, and some aggregates have alternative breakdowns (`hierarchy_breakdown`). Exclude `is_aggregate` rows, or keep one level, before summing series.
- Official English labels are preserved in `en_official`. The Russian labels of all generic series and the Russian names of sections and workbook tables are reviewed (`data/translations/overrides.csv`); balance-of-payments, investment-position and external-debt labels are composed from BPM6 terms. Other English and Russian outputs, such as page and file titles, notes and prose, are machine-generated locally, marked unreviewed and cached. Required coverage is limited to analytical labels, notes and methodology; full PDF/workbook prose remains available in Armenian.
- Each of the five Yerevan strata of the residential property price index covers one to three administrative districts (Centre: Kentron; North: Arabkir, Davtashen, Kanaker-Zeytun; East: Avan, Nor Nork, Nork-Marash; South: Erebuni, Nubarashen, Shengavit; West: Ajapnyak, Malatia-Sebastia, after the map in appendix A of the methodology). The mapping, with territory codes shared by the other Open Data Armenia repositories, is kept in [arm-territories](https://github.com/opendataam/arm-territories) (`data/links/arm-cba-stats.csv`). A stratum's value is not a district's.

## Documentation

[Sources](docs/en/sources.md) · [Database](docs/en/database.md) · [Data quality](docs/en/data_quality.md) · [Translations](docs/en/translations.md) · [Maintenance](docs/en/maintenance.md) · [Inventory](docs/en/inventory.md) · [Data dictionary](docs/data_dictionary.md)

Data source: Central Bank of Armenia, <https://www.cba.am>. Some source pages attribute data to other official publishers. Source-data rights remain with the original publishers. No repository-code licence has been selected.
