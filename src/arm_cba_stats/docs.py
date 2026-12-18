import logging

import duckdb

from . import config
from .prose import ProseTranslator

log = logging.getLogger(__name__)


def markdown_table(headers, rows) -> str:
    def cell(value):
        return str(value if value is not None else "—").replace("|", "\\|").replace("\n", " ")

    lines = ["| " + " | ".join(map(cell, headers)) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines.extend("| " + " | ".join(cell(value) for value in row) + " |" for row in rows)
    return "\n".join(lines)


def counts(connection) -> dict:
    queries = {
        "pages": "SELECT count(*) FROM meta_page",
        "files": "SELECT count(*) FROM meta_file WHERE status = 'ok'",
        "exports": "SELECT count(*) FROM meta_file WHERE file_kind = 'data_export' AND status = 'ok'",
        "documents": "SELECT count(*) FROM meta_file WHERE file_kind = 'linked_document' AND status = 'ok'",
        "observations": "SELECT count(*) FROM v_observation",
        "generic": "SELECT count(*) FROM observation",
        "series": "SELECT count(*) FROM v_observation GROUP BY origin, dataset_id, series_id, comparison_code",
        "cells": "SELECT count(*) FROM raw_xlsx_cell",
        "pdf_pages": "SELECT count(*) FROM raw_pdf_page",
        "word_units": "SELECT count(*) FROM raw_document_text",
        "translations": "SELECT count(*) FROM source_text",
    }
    result = {}
    for key, query in queries.items():
        if key == "series":
            result[key] = connection.execute(f"SELECT count(*) FROM ({query})").fetchone()[0]
        else:
            result[key] = connection.execute(query).fetchone()[0]
    return result


def readme(c: dict) -> str:
    return f"""# Central Bank of Armenia statistics in DuckDB

**English** | [Հայերեն](README.hy.md) | [Русский](README.ru.md)

A reproducible collector and trilingual [DuckDB](https://duckdb.org/) database for the Central Bank of Armenia [statistics portal](https://www.cba.am/en/statistics). The project recursively archives the English and Armenian portal, converts complete data exports to normalized observations, preserves linked XLS/XLSX/PDF content and integrates the existing `arm-cba-pricemon` and `arm-cba-propmon` projects. Its provenance and reproducibility design follows `arm-tax-stats`.

The current snapshot contains **{c['pages']} HTML pages**, **{c['files']} successfully downloaded files** ({c['exports']} complete exports and {c['documents']} linked documents), **{c['observations']:,} analytical observations**, **{c['cells']:,} preserved workbook cells** and **{c['pdf_pages']:,} extracted PDF pages**. The translation pipeline covers **{c['translations']:,} significant Armenian source strings**.

## Download

Ready-made snapshots are published in [GitHub Releases]({config.REPOSITORY_URL}/releases) under tags made of `data-` and the date the portal was catalogued. Each release contains the compressed database `arm_cba_stats.duckdb.zst` (restore it with `zstd -d arm_cba_stats.duckdb.zst`), `arm_cba_stats-parquet.zip` with every table and view as Parquet, `arm_cba_stats-raw.zip` with the archived pages, original source files and catalogues, `release.json` with the commit, source dates, counts and quality checks, and `SHA256SUMS`.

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
rows = con.execute(\"\"\"
    SELECT dataset_en, series_en, observation_date, value
    FROM v_observation
    WHERE origin = 'pricemon'
      AND series_id = 'cpi'
      AND comparison_code = 'same_period_previous_year'
    ORDER BY observation_date DESC
    LIMIT 12
\"\"\").fetchall()
```

Generic CBA series are selected the same way. Every series has a `frequency`, a measure in `comparison_code` and a `unit_code` described in `dim_unit`:

```python
rows = con.execute(\"\"\"
    SELECT o.series_en, o.observation_date, o.value_in_unit, u.label_en AS unit
    FROM v_observation o JOIN dim_unit u USING (unit_code)
    WHERE o.dataset_id = 'cba_187' AND o.frequency = 'quarterly'
      AND o.comparison_code = 'value' AND o.value_status = 'reported'
    ORDER BY o.series_id, o.observation_date
\"\"\").fetchall()
con.close()
```

Use stable identifiers (`dataset_id`, `series_id`, `comparison_code`, `observation_id`) for joins. A generic `series_id` such as `cba_50_m_val_56626c3972` encodes the section, frequency and measure, followed by a hash of the export table label and the normalized English row label. It therefore does not change when CBA inserts or reorders other rows; it changes only when the row label itself changes. Trilingual labels are presentation fields. `v_latest_observation` returns the latest period per series and comparison basis; `v_observation_lineage` traces values to source URLs, files and checksums.

## Main objects

{markdown_table(("Object", "Contents"), [
    ("v_observation", "Unified generic, price and property long-format observations"),
    ("observation / dim_series / dim_dataset", "Normalized generic CBA exports with frequency, measure, unit, edge-zero status and trilingual dimensions"),
    ("dim_unit", "Units and scales of every unit_code in v_observation"),
    ("price.*", "Complete specialist price-statistics tables imported from arm-cba-pricemon"),
    ("property.*", "Complete specialist residential-property tables imported from arm-cba-propmon"),
    ("meta_page / meta_file / meta_extraction", "Source inventory, checksums and explicit parser outcomes"),
    ("meta_workbook_table", "Outcome of every normalized workbook table: files, series, Armenian matches and errors"),
    ("repo_operation / v_repo_daily", "REPO market operations of section 288 and their daily totals by currency"),
    ("market_operation / v_market_daily / meta_market_table", "Operations of the secondary government-bond market (286), interbank loans (290) and FX swaps (292), their daily totals and parsing outcome"),
    ("v_file_coverage", "How far every catalogued file is processed: normalized, export copy, duplicate, text only or raw cells only"),
    ("v_series_hierarchy / series_breakdown", "Additive hierarchy of generic series (parent, breakdown, sign, level, label paths) and the evidence that each breakdown adds up"),
    ("source_error / repeated_period / series_match / v_cross_section_difference", "Values that CBA published wrongly, with evidence; table columns that repeat the previous period; series of two sections that publish the same indicator and the periods in which they disagree"),
    ("raw_xlsx_cell / raw_pdf_page / raw_document_text", "Lossless workbook cells and complete extracted PDF/DOC/DOCX text"),
    ("observation_source / v_observation_lineage", "Value-level source provenance"),
    ("source_text / translation / pdf_text_unit", "Armenian sources, official English context and local English/Russian translations"),
    ("qc_summary", "Build-time completeness, integrity and translation checks"),
])}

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

## Documentation

[Sources](docs/en/sources.md) · [Database](docs/en/database.md) · [Data quality](docs/en/data_quality.md) · [Translations](docs/en/translations.md) · [Maintenance](docs/en/maintenance.md) · [Inventory](docs/en/inventory.md) · [Data dictionary](docs/data_dictionary.md)

Data source: Central Bank of Armenia, <https://www.cba.am>. Some source pages attribute data to other official publishers. Source-data rights remain with the original publishers. No repository-code licence has been selected.
"""


def static_docs(c: dict) -> dict[str, str]:
    return {
        "sources.md": f"""# Sources and collection scope

The root source is the [CBA statistics portal](https://www.cba.am/en/statistics). Discovery recursively follows same-host links under `/en/statistics` and `/hy/statistics`, including intermediate dataset lists. Price statistics (section 27) and residential property statistics (section 277) are not downloaded again: their existing repositories and quality-checked databases are vendored and imported.

## Snapshot accounting

{markdown_table(("Metric", "Count"), [(key.replace('_', ' ').title(), value) for key, value in c.items()])}

Every page and file has a stable identifier, original URL, retrieval timestamp, local path and SHA-256 where available. `meta_file_page` retains every page that links a document. `collection.json`, `files.json`, `pages.json`, `fetch_summary.json` and `integrations.json` are the machine-readable manifests.

The collection includes complete XLSX, JSON and XML exports where offered, plus linked legacy XLS, XLSX, PDF, DOC and DOCX publications. Original bytes are retained even when a parser cannot interpret a legacy or damaged file. Failures are never silently dropped. When the live link to `PRESS_RELEASE_2025Q2.pdf` failed, the identical publication was collected from the official `old.cba.am` archive; `requested_url` preserves the original live-site address. The two section-108 XLSX endpoints remain source-side HTTP 500 failures, while their JSON and XML data are collected.
""",
        "database.md": """# Database design

The main schema separates provenance, raw content, analytical observations and translations. `dim_dataset` identifies CBA sections. `dim_series` identifies a row within an exported table; `observation` stores one numeric value per series and original period label. `observation_source` retains both language-specific JSON values and their difference from the canonical English value.

## Generic series

Generic series carry `frequency`, `measure_code` and `unit_code`, with `unit_basis` and `unit_note` explaining how the unit was established. `dim_unit` describes every unit code with its base unit and multiplier. `series_id` is derived from the section, export table label and normalized English row label, so it stays stable when CBA inserts or reorders other rows; `table_index` and `row_index` keep the source position, and `table_key` names the source table, so series that share a label (for example in the NACE 1.1 and NACE 2 tables of section 307) remain distinguishable. `observation.value_status` flags zeros at series edges, and `observation.scale_factor` corrects documented periods published at another scale: `value * scale_factor` is expressed in the series unit. Sections whose export is byte-identical to another section's are normalized once and linked through `dim_dataset.duplicate_of`.

## Workbook series

Exchange rates (section 227), interest rates (221), GDP by production and expenditure (28 and 297), historical GDP compiled under SNA 1993 by production, expenditure and income (307), money transfers of individuals by country (194, 247 and 251), loans to residents by sector (233), household inflation expectations (103), loans by region of use (114), bank loan portfolio and term deposit volumes and rates (116, 117), payment cards in circulation (237), card transactions (235), investment companies (72, 73), mandatory pension funds (75, 213), total money transfers of individuals with their breakdowns by currency and region (303, 42, 253), international reserves (102), the IMF template of international reserves and foreign currency liquidity (223 and 36), SME loans (110), the number of borrowers (215), factoring (111), leasing by banks and credit organizations (294, 296), the bank lending survey (105), financial soundness indicators (134), payment infrastructure (137), the survey of financial system participants (255), insurance claims (279), guaranteed deposits (301), capital adequacy and liquidity ratios (306) and the external debt service schedule (44) have no complete JSON export. The tables declared in `workbook_series.py` are read from `raw_xlsx_cell` and stored in the same `dim_series` and `observation` tables with `source_kind = 'workbook'` and `source_file_id` pointing to the English workbook. Each declaration fixes the table layout, frequency, measure and unit, and the unit is checked against the sheet title. Armenian labels come from the Armenian workbook, whose series are matched by equal values. `observation_source.source_section` holds `sheet!cell` for both language versions, and `meta_workbook_table` records the outcome of every table.

## REPO operations

The REPO workbook of section 288 lists operations by day, currency, security type, counterparty pair and term rather than time series, so it is stored as `repo_operation`, one row per source row, with Armenian labels matched by date, amounts, deals and term and Russian labels of the categories. Amounts are AMD equivalents: the workbook states no unit, and USD, EUR and RUB operations have the magnitude of AMD operations. Rates are kept in percent; the workbook stores them as Excel fractions formatted as percentages. `v_repo_daily` derives daily totals by currency with turnover-weighted rates and terms.

## Money and securities market operations

The workbooks of the secondary government-bond market (section 286), the interbank credit market (290) and FX swaps (292) also list operations, so `markets.py` stores them in `market_operation`, one row per source row, with `market` = `government_bonds`, `interbank_loans` or `fx_swaps`. Bond rows give both counterparty types, the ISIN, maturity date, nominal value in the bond currency, turnover in AMD (`amount_amd`), deals and yields; interbank rows give the loan amount in its currency, term, deals and rates; swap rows give the counterparty group (Interbank or Other), maturity in days, the spot-leg notional in the underlying currency and in AMD, deals and the weighted average rate. Rates are kept in percent. The interbank and swap workbooks repeat the same rows in both languages, so the English rows make the table and the Armenian ones are matched to them. The Armenian bond workbook starts in January 2025 and the English one in January 2026, so the Armenian rows make the bond table and English counterparty names come from a declared category dictionary; in 2026 the English workbook merges some rows and orders some counterparty pairs the other way round, but the daily totals by currency agree, which `meta_market_table.daily_differences` and the `market_operations` check verify. `v_market_daily` gives daily totals by market and currency.

## Statistical overview

The monthly Statistical overview (section 261) is the statistics part of the CBA bulletin and is published only in Armenian. Every edition repeats the same tables for December of the previous year and the months of the current year. The 21 collected editions run from January 2025 to September 2026: those from August 2025 are workbooks, and the January–July 2025 editions, published only as PDF, are read from the PDF (see Statistical overview editions). Together they cover December 2024 to September 2026; the January 2025 edition publishes the seasonally adjusted monetary aggregates from January 2019, and three tables give daily exchange rates. `bulletin.py` normalizes the 34 tables that have no other machine-readable source (seasonally adjusted aggregates, credit organizations, net foreign assets of depository corporations, interest rates on loans by marz, non-performing assets of banks by sector, CBA operations, the foreign exchange market, interbank loans, financial organizations, insurance, investment services, pawnshops, exchange offices and payment systems) into `dim_series` and `observation` with `source_kind = 'bulletin'`. Tables that repeat another section (balance of payments, investment position, external debt, monetary aggregates, analytical accounts, loans and deposits by sector) are not normalized again. Month columns are headed by a single Armenian letter, which is ambiguous (Հ is January, June, July or October), so months are counted on from the first column and checked against the letters. Table 5.7 (weighted average interest rates of the loans that banks and credit organizations provided in a month, by marz, currency, lender and maturity) gives one month per edition, with the marzes down and two parts of columns, AMD and foreign currency; its title names the month, but the period is taken from the edition, because the June 2026 workbook still names May while its values differ from the May edition and equal the June PDF, which names June. A dash is a cell without loans. Editions are merged per series and period: the latest edition holds the value, because a later edition revises the earlier ones even where several of them agree (the January 2026 edition revised the monetary aggregates of 2024 that twelve editions of 2025 had published alike). An earlier value that equals it within the rounding of the less precise of the two is the same value and is kept at its higher precision: the PDF editions print rounded values, and most workbook editions store tables 8.2, 8.4 and 8.6 in whole units, the May and July 2026 editions with decimals. Every edition stays in `observation_source`, whose `value_difference` is its revision against the chosen value. An edition of a table is rejected when a heading row holds values (values shifted against the labels), its parts cover different periods, its date headings are out of order or it repeats the previous edition under month headings moved one month on, or, in table 5.7, when every value equals the previous month's. English and Russian labels are reviewed translations of the Armenian labels.

## Series hierarchy

CBA tables list aggregates and their components as flat rows: in the international investment position and external debt an aggregate precedes its components, in loans by region it follows them, and the balance of payments interleaves net, credit and debit rows. `hierarchy.py` infers the tree from the values. Within one table, frequency and additive unit (amounts and counts), a row is the parent of a contiguous group of rows directly above or below it when it equals their sum in at least 80% of the checked periods; deeper groups are found first, so every group consists of complete subtrees. Net, credit and debit entries, financial assets and liabilities, and the kinds of change in the investment position form separate trees. A further group equal to the same total is stored as an alternative breakdown (`hierarchy_breakdown` 2 and higher, such as transport by type and by mode); a net row equal to the difference of two adjacent rows takes them with `hierarchy_sign` +1 and −1 (exports and imports, assets and liabilities); and a least-squares fit finds components separated by rows of an incomplete breakdown. All-zero rows cannot be placed by their values and follow their labels. `dim_series` stores `parent_series_id`, `hierarchy_breakdown`, `hierarchy_sign`, `hierarchy_level` and `is_aggregate`; `series_breakdown` records for every breakdown the checked and matching periods and the largest difference; and `v_series_hierarchy` adds label paths in three languages, such as Assets > Direct investment.

## Unified views and specialist schemas

`v_observation` unions generic observations with the specialist price and property tables and exposes `table_key` with trilingual table names, `frequency`, `comparison_code`, `unit_code`, the published `value`, `value_in_unit` and `value_status` for all three sources. The `price` and `property` schemas preserve all base tables from their source projects, so specialist dimensions, comparison bases, units and quality tables remain available. `v_latest_observation` and `v_observation_lineage` provide cross-project analysis and provenance.

## Raw content

Raw workbook cells are stored by file, sheet, row and column, with text, numeric, Boolean and formula fields. PDF pages retain complete extracted text and embedded links. Significant Armenian PDF blocks additionally appear in `pdf_text_unit`. Ordered text from legacy DOC and modern DOCX files is preserved in `raw_document_text`; trilingual joins are available through `v_document_text` and `v_workbook_text`.

## Data dictionary

See the generated [data dictionary](../data_dictionary.md) for every main-schema column and catalog comment. Imported table columns are also listed there; their complete documentation remains in the corresponding `vendor/` project.
""",
        "data_quality.md": """# Data quality and interpretation

`qc_summary` is regenerated on every build. `ERROR` prevents replacement of the working database. `WARN` identifies a source or translation issue that must be visible rather than silently discarded. Run `make qc` for the current results.

File checksums and sizes are verified before every build. Generic English and Armenian JSON and workbook values are linked at observation level and differences above `1e-9` of the value (floating-point noise excluded) are reported. Integrated source databases must have no `ERROR` rows in their own `qc_summary` before import.

## Comparing series

Do not compare values solely because they share a date. Filter by `frequency`, `comparison_code` and `unit_code` before comparing or plotting series. Do not sum indices or mix monthly, quarterly and annual periodicities. A missing observation is not zero.

## Zeros at series edges

CBA exports write 0 both for true zeros and for periods before or after an indicator was compiled, such as BPM6 balance-of-payments items before 2013. `observation.value_status` flags zero runs at the start (`leading_zero`) or end (`trailing_zero`) of a series and series that are entirely zero (`all_zero_series`). Treat them as missing for growth rates, averages and charts unless a true zero is known. Zeros inside a series keep the status `reported` unless the series cannot be zero (see Implausible values). Raw workbook zeros remain source values.

## Implausible values

Some published values cannot be right. A zero exchange rate or index level, which CBA writes for a month without deals (the buying and selling rates of section 56 and the euro interbank rates of the Statistical overview), is flagged `implausible_zero`. A rate, share, exchange rate or index value is flagged `implausible_spike` when it lies more than three interquartile ranges beyond the quartiles of its series and departs from the mean of both neighbouring periods by more than 30% of that mean, by ten times the median step of the series and by five times the difference between the neighbours; maxima, minima and standard deviations of individual deals and growth indices are not checked. Amounts and counts swing by nature and are checked only for the signature of a shifted decimal point: a value 9 to 11 times larger or smaller than both neighbouring periods, which agree within 10% and are at least 100, is flagged `implausible_spike` too, unless the same jump recurs in the same calendar month in two other years. This flags, for example, the liabilities of insurance companies of August 2025 and the charter capital of January 2026 in the Statistical overview and two months of 2020 in the loans of other sectors in Lori (section 113). This flags, for example, the October 2023 column of the term deposit workbook (section 117), whose rates of 26–93% appear in both language versions, and single extreme euro deposit rates of thin markets in section 221. The published value is kept, the `implausible_values` check counts the flags, and analyses should treat these values as missing, like edge zeros. The rule finds isolated errors only, so a value without a flag is not thereby confirmed. Operation tables have no status column: the `implausible_operation_rates` check counts market and REPO operations with a negative rate, a rate above 50% or a weighted average outside the minimum and maximum, such as two euro trades of bond AMGN36294269 at −13.5%.

## Differences between language versions

CBA publishes most tables in English and Armenian, and the build keeps both versions: the English one is canonical unless only the Armenian one covers a period, and every value of the other version stays in `observation_source` with `value_difference` = other value − canonical value. `v_language_difference` lists the values on which the two versions disagree, and the `cross_language_value_mismatch` check counts them by section. These are differences between the published workbooks, not parsing errors. Neither version is known to be right unless another section publishes the same indicator: where it confirms the Armenian value, the build takes it (see Errors of the source). In the current snapshot:

- card transactions (235): in the second and third quarters of 2025 the Armenian sheets give other non-cash transactions of Armenian cards at ATMs abroad 40–60 times larger than the English sheets and move amounts between payments for goods and services and other non-cash transactions; in the fourth quarter the versions disagree on virtual POS transactions abroad;
- investment companies (72): in February 2017, December 2019, May 2022 and May 2023 the Armenian sheet gives other balance-sheet values (assets, liabilities, capital, repo agreements or retained profit), up to 90% apart;
- SME loans (110): in July 2025 the Armenian sheets give other loan volumes by maturity, currency, sector and size, up to 64% apart for one sector; sections 146–150 confirm the Armenian values, which the build takes;
- bank loan portfolio (116): the interest rates of May 2026 differ by up to 1.6 percentage points;
- financial market rates (221): five rates of December 2013, November 2014 and June 2024 differ by up to 3%;
- financial soundness indicators (134): seven ratios of January 2016, July 2018 and November 2019 differ, the returns on assets and on equity of November 2019 by about 8% and the others by less than 1%;
- bank prudential ratios (306): the capital adequacy, liquidity coverage and net stable funding ratios of September 2026 differ by up to 0.3%; section 134 confirms the Armenian values, which the build takes;
- insurance claims by class (279): the claims on accident insurance of December 2024 are 40,268 thousand AMD in English and 14,238 thousand AMD in Armenian;
- money transfers by country (194): the Armenian annual sheet assigns 5.25 million AMD differently between Lebanon and other countries in 2014;
- reserve template (223): in November 2007 the English sheet repeats the October currency composition;
- pension system (213): the net asset value per share of April 2025 differs by 0.4%.

Values without an Armenian counterpart cannot be checked this way; the `workbook_values_without_armenian` check counts them by section. Most are months of the reserve template (223): all of 2008 and 2011 and single months between 2006 and 2023 have no Armenian sheet that can be paired with the English rows. The latest month of the money-transfer systems workbook (251) is so far published only in English, and the Armenian claims sheet of section 279 leaves eight classes of June 2026 (ship, aircraft, railway, credit, financial loss and litigation insurance) empty.

## Errors of the source

Some values are wrong in the CBA publications themselves. `data/metadata/source_errors.csv` documents them with evidence, and the `source_error` table lists every value concerned. A wrong value is flagged `source_error` in `observation.value_status` and kept as published: treat it as missing. Where only the English version is wrong and another section confirms the Armenian one (`wrong_in_english`), the build takes the Armenian value instead; it stays `reported`, and the English value remains in `observation_source`. A rule of the kind `repeats_previous_period` flags only values that still equal the previous period, and a rule that changes nothing fails the build, so a correction by CBA is noticed. The documented errors are:

- monetary aggregates of the analytical accounts of depository corporations (49 and 101): from January to November 2003 the row of time deposits in drams also holds the deposits in foreign currency, so dram broad money equals M2X and broad money counts the foreign-currency deposits twice (262.8 billion AMD in January 2003, while section 50 gives M2X of 185.2 billion);
- columns copied from the previous period: currency in circulation of section 50 in March 2022; the external liabilities of the CBA (52) from June to September 2007 and in April 2015; net domestic assets and claims on banks of the analytical accounts of the CBA (100 and 198) in January 2010; the households' perceptions of past price changes in the inflation expectations survey (103) in the second quarter of 2012; the volumes of the foreign-currency loan portfolio (116) in June 2026; the numbers of borrowers (215) in June 2025; the minimum, maximum and standard deviation of deposit and lending rates (221) in May 2018; and, in the English sheet only, the currency composition of reserves (223) in November 2007;
- single values copied from the previous period: the SDR holdings of the international reserves (51) in July 2015, which also enter that month's gross reserves; the net asset value of the pension funds (213) in October 2025; and the ratio of liquid assets to short-term liabilities (306) in March 2016;
- English sheets contradicted by the Armenian sheets and by another section, whose Armenian values are taken: SME loans (110) in July 2025, up to 55% apart for loans to professional, scientific and technical activities (sections 146–150 agree with the Armenian sheets), and the capital adequacy, liquidity coverage and net stable funding ratios (306) in September 2026, which repeat August in English (section 134 agrees with the Armenian sheet).

The `repeated_periods` check looks for such copies. `repeated_period` lists every table column in which at least three series, and at least half of the compared ones, repeat their previous value exactly. Compared are non-zero values that are not round multiples of ten, of monthly, quarterly and annual series that change in at least 80% of their periods; the check warns about columns that are not documented. A single copied value, such as the currency in circulation of March 2022, shows up only against another section.

Many indicators are published by two sections. `series_match` pairs the series of two sections that agree in at least 90% of at least 12 common periods, within one unit of the last decimal place of the less precise value or a millionth of the value; the Statistical overview is not compared, and series that disagree more often, such as the capital adequacy ratios of sections 134 and 306, are not paired. `v_cross_section_difference` lists the periods in which a pair disagrees, and the `cross_section_value_mismatch` check counts them by pair of sections. Apart from the documented errors, most differences are revisions published in one section only, and neither section is known to be right. In the current snapshot:

- SME loans (110 against 146–150): volumes and rates of several months from July 2023 to December 2025 differ by up to 5%, most often in April and June 2024;
- financial soundness and prudential ratios (134 and 306): the liquid-asset ratios of January 2012 and of several months of 2014 and 2022 differ by up to 1.7%, the liquidity coverage ratio of October 2026 is 197.07% in section 134 and 197.37% in section 306, and the net stable funding ratio of August 2026 is 134.00% and 134.22%;
- international reserves (102 and 51): the reserves of September 2026 differ by 6.6 million USD;
- external debt (35) and the international investment position (187 and 47): December 1998 differs in seven liabilities, for example intercompany lending of 109.7 against 31.2 million USD;
- insurance companies (64 and 66): total capital and technical reserves of June 2013 differ by 15% and 6%;
- monetary aggregates (49 and 101 against 50): December 2023 differs by up to 0.06%;
- balance of payments (273) against the changes of the investment position (47) and personal remittances (39): the financial account of 2013, the first quarters of 2023 and 2024 and the direct investment liabilities of December 2023 differ, and so do personal transfers of 2018.

## Annual and quarterly tables

Where CBA publishes a flow both annually and quarterly, the annual value is the sum of the four quarters, as in the current and capital accounts (273), GDP by production (28) and remittances (39); annual stocks of the international investment position (187) and external debt (35) equal the fourth quarter. GDP by expenditure (297) is the exception: for 2022–2025 its annual table gives other household final consumption expenditure, exports and imports than the sum of the quarters, and for 2024 also other changes in inventories. Each table adds up on its own, and both give the same GDP, government consumption and gross fixed capital formation, because the differences offset each other: in 2024 household consumption is 186.9 billion AMD (2.6%) lower in the annual table than the sum of the quarters, imports 192.6 billion lower, exports 13.3 billion higher and changes in inventories 19.0 billion lower, so net exports are 205.9 billion higher. The two tables are different estimates of these components. Take annual values from the annual table and do not derive them from the quarters.

## Year-to-date values and corrected labels

The insurance export of section 65 gives premiums, reinsurance premiums and claims as sums since the start of the year: the value of the second quarter holds the first two quarters. These series carry `dim_series.accumulation = 'year_to_date'` (also in `v_observation`), and `v_year_to_date_period` derives the values of the quarters themselves, which equal the quarterly premiums of section 68 and claims of section 279. The Statistical overview gives the income, expenses, provisions and profits of banks, credit organizations, investment service companies and payment organizations and the premiums and claims of insurance companies (tables 8.2, 8.4, 8.6, 8.8 and 8.12) as monthly sums since January in the same way: the January 2025 edition of table 8.6 gives the year 2024 for December 2024 and writes X for the change to January. The same rules set `dim_series.flow_sign` (also in `v_year_to_date_period`): `signed` for profits, losses, net provisions and net income, whose monthly values are negative where a profit turns into a loss, provisions are released or retained profit is distributed, and `non_negative` for income, expenses, premiums and claims. The `year_to_date_series` check warns only about negative period values of non-negative flows, which point to a misprint or a revision: the January and February 2025 editions of table 8.6 swap the January values of gross claims and of the reinsurers' share of claims (408 and 3456 million AMD, against claims of 6814 for January–February), so the reinsurers' share derived for February is negative; the non-interest income of credit organizations (table 8.4) falls in March, June and August 2026 in every edition; and section 65 gives reinsurance premiums of 2079257 thousand AMD for 2007, less than the 2091118 for January–September. Do not sum year-to-date values over a year or plot them as quarterly or monthly flows. The rules and their evidence are in `data/metadata/accumulation.csv`.

Where CBA labels a row wrongly in its own sources, the labels are corrected and `dim_series.label_note` says why, while the published labels stay in `source_text` and `observation_source` (`data/metadata/label_corrections.csv`). The first row of the insurance amount export (section 70) is labelled non-life insurance claims in English and Armenian but holds the total insured amount. Known misspellings in official English labels and titles, such as "Exteranl debt" and "Goods and sevices", are corrected in display labels only (`series_meta.ENGLISH_TYPOS`); series identifiers keep the published text.

## Units

Units are taken from the English or Armenian row label when it states both scale and unit. For sections whose labels state only a currency, `data/metadata/unit_rules.csv` assigns the scale with written evidence: `cross_check` means equality with a labelled series of another section, `inferred` means magnitude evidence. A `correction` rule replaces a unit that the label states wrongly: the number of active insurance contracts of section 65 is labelled in thousands, but its values are contracts and match the count of section 71. Check `dim_series.unit_basis` and `unit_note` before relying on an inferred scale. The quality checks report series without a unit, unknown unit codes, byte-identical exports normalized twice and duplicate keys in `v_observation`.

## Scale breaks and identical labels

CBA occasionally changes the scale of a series without changing its label. Sections 55 and 337 publish their thousand-AMD volume rows in million AMD before January 2017 and January 2012 respectively, which appears as a thousandfold jump. `data/metadata/scale_breaks.csv` documents such periods with evidence, `observation.scale_factor` records the correction and `v_observation.value_in_unit` applies it; `value` stays as published. The `unexplained_scale_breaks` check reports any other stable thousandfold level shift. Some source tables repeat a row label, and some sections publish the same label in several tables; `table_key` separates the tables, and `series_label_collisions` counts the remaining identical labels within one table, which only `series_id` and `row_index` tell apart.

## Statistical overview editions

The Statistical overview window is short: most series cover December 2024 to September 2026, and the tables of main indicators give only the previous and the current month of each edition, so their series start in December 2024. Seven table editions are rejected: three because their values are shifted against the labels or a part is headed with the wrong year (table 8.2 in August 2026, 8.6 in November 2025 and 5.16 in January 2026), two because they repeat the values of the previous edition under month headings moved one month on (table 8.3 in June and August 2025), one because a date heading is out of order (table 8.3 in March 2026, whose March column is headed 31.01.2026) and one because a PDF line leaves a cell blank (table 5.7 in May 2025, see below); `meta_workbook_table.error` names them. From January 2026 the income and expense rows of table 8.4 (credit organizations) are filled in thousand AMD although the unit row reads million AMD; a declared scale rule sets `observation.scale_factor` for them, and the `bulletin_scale_conflicts` check reports any other thousandfold difference between editions. `bulletin_revisions` counts observations revised between editions, such as the number of paper payment orders, which was redefined from the October 2025 edition. Table 6.5 (shares of non-performing assets of banks by sector) is read from the workbooks only, because the PDF editions print no dates above its values; the September 2026 edition omits July and heads September 31.09.2026, and since a date heading gives only its month, July comes from the August edition.

The January–July 2025 editions exist only as PDF. `bulletin_pdf.py` reads their tables from the pypdf layout text against the same sheet of the nearest workbook edition: the workbook supplies the row labels, header rows and value columns, the PDF the periods and the values. Every value row of the workbook must match the next PDF line, whose label text must be the workbook label or its beginning or end (a label printed on two lines) and which must hold one number, dash or X (not applicable) per value column. A line that does not fit, numbers between the label and the values other than the footnote marks of the label, a minus sign printed apart from its number or a missing row rejects the table of that edition, and `meta_workbook_table.error` names it; a number printed several times over itself ("----1355713557" in table 4.5) is read once. Read the same way, the eleven editions that have both a workbook and a PDF with text give 24,621 values equal to the workbook and eight readings of four values that CBA printed differently in the PDF, for example 34 instead of 31 reporting issuers for August 2025. The PDF prints rounded values: a PDF value within half a unit of its last printed digit equals a workbook value, `observation_source.source_value_text` keeps the printed text, and `bulletin_revisions` does not count such differences. Some PDF values are misprints that the column of changes repeats, such as total assets of insurance companies of 1,071,033 instead of 107,103 million AMD and credit investments of credit organizations of 51,736 instead of 517,365 million AMD for June 2025, and the February 2025 edition swaps two rows of insurance claims; the next edition prints the correct value, which the merge keeps, and the misprint stays in `observation_source` as an earlier edition counted by `bulletin_revisions`. The PDF editions add December 2024 – June 2025 to the tables of main indicators of banks, credit organizations, insurance companies and payment organizations (8.2–8.6 and 8.12) and January 2019 – December 2023 to the seasonally adjusted monetary aggregates (4.2); for the other tables they add earlier editions of months that later workbooks repeat. The daily exchange rates of tables 5.17–5.19 are read from the PDFs without a template: each PDF prints the year line, the month letters and one rate or dash per month and day, and their 2,133 values equal those of the August 2025 workbook, which repeats every day. Table 5.7 is read from the PDFs against the workbook as well; its title names the month, so the month of the workbook title is replaced with the edition month before the title is looked up in the PDF, and the PDF must name its own month. The layout text omits the rotated maturity headers, whose order in the raw page text is that of the workbook. Six of the seven PDF-only editions are read; in the May 2025 edition the foreign-currency line of Vayots Dzor prints eight values for nine columns, a blank cell that cannot be placed, so May 2025 is missing. Read the same way, the seven editions that have both a workbook and a PDF whose table can be read give 1,250 values of table 5.7, of which 1,246 equal the workbook and four, all of September 2025, differ by up to 0.1 percentage point (17.8 in the PDF for 17.73 in the workbook).

## Hierarchy and sums

The inferred hierarchy is only as complete as the source arithmetic. A breakdown is accepted when the aggregate equals the sum of its components in at least 80% of the checked periods; `series_breakdown` shows how many periods match, and the `series_hierarchy` check counts breakdowns that do not add up in every period, such as the analytical accounts of the CBA, whose monetary base exceeds the sum of its liabilities in most months since November 2024. A component is subtracted where the periods in which it is not zero show it: the securities issued by the CBA, published as positive amounts, are subtracted from its net domestic assets. Rows of an incomplete breakdown (two of several insurance services), memorandum and supplementary items stay without a parent, and non-additive measures (rates, indices, shares) have no hierarchy. Sum only the components of one breakdown, respect `hierarchy_sign`, and exclude aggregates before summing the rows of a table.

## Workbook series

Workbook series are produced only for declared tables and fail visibly: `meta_workbook_table` and the `workbook_tables` check report a missing file, a sheet whose title no longer confirms the declared unit, or a period that cannot be parsed. Values from the English and Armenian workbooks are compared cell by cell in `cross_language_value_mismatch`; see Differences between language versions. The monthly blocks of `14_Deposit_and_lending_rates` give new loan and deposit volumes in thousands of the row currency and the minimum, weighted average and maximum rate and its standard deviation by sector, currency and maturity. Rate statistics of a month without volume are not stored, and series are keyed by their position in the block because one Armenian block stores its labels in legacy ArmSCII-8 encoding. In the money-transfer workbooks, the 'annual in AMD' sheet of section 194 is labelled thousand USD but holds million AMD, so its unit is declared with `unit_basis = 'cross_check'`; Armenian month names with typos are matched approximately; and the Armenian annual sheet assigns 5.25 million AMD differently between Lebanon and other countries in one year. The loans-by-sector workbook of section 233 changed its data source in July 2023, as its own footnote states. Section 299 (GDP by income approach) links the production-approach workbook, so the income approach exists only in the historical SNA 1993 workbooks of section 307 (2003–2013), where each year heads a group of income components. Section 307 tables are separate series from the current SNA 2008 tables of sections 28 and 297; do not splice them without checking the methodology. The loans-by-region workbook of section 114 gives year-end values for 2019–2022 and monthly values from January 2023; its English sheet writes the region names one per row instead of one per pair of rows, so regions are assigned by the order of their codes (01 Yerevan to 11 Tavush). The loan portfolio (116) and term deposit (117) workbooks pair a rate and a volume column per month; the rates are Excel fractions, so their observations carry `scale_factor = 100` and `value_in_unit` is in percent. Card transactions (235) are published as one sheet per quarter with three blocks (Armenian cards in Armenia, Armenian cards abroad, foreign cards in Armenia); their series are keyed by row and column labels, and in the second and third quarters of 2025 the Armenian version moves some amounts between payments for goods and services and other non-cash transactions, which `cross_language_value_mismatch` reports. In the payment-cards workbook (237) the source numbers both "of which ARCA-MIR" and "Magnetic stripe cards" 1.1; labels carry their brand, and the brand totals repeated under "Total" are not stored again. The investment-company workbook (72) gives year-end values for 2003–2008 above monthly values from January 2009, stored as separate annual and monthly tables. The pension-system workbook (213) keeps June 2015 – June 2024 on a second sheet whose series continue those of the first; two month ends typed as impossible dates ("6/31/2026", "11/31/2025") are read month first. The pension-fund workbook (75) covers only the last month: its tables by fund, age and gender are stored as observations of that month, and its Table 5 of share issuance and redemption names months without years, which are counted back from the month of Table 4 and checked against the years that the Armenian table writes next to December and January. The English Table 5 starts in January 2019, so August 2014 – December 2018 are read from the Armenian Table 5 (`observation_source.lang = 'hy'`); in every month its fund columns add up to the totals and the net change equals issuance less redemption. The Armenian age groups of Tables 2 and 3 read 1952–1973 and 1974–1985 where the English ones read 1952–1974 and 1975–1985. International reserves (102) run monthly from December 2011 in million USD and billion AMD; quarter-end months include the CBA closing entries, and the latest month is preliminary. The IMF template of international reserves and foreign currency liquidity (223) is read from one workbook per year with one sheet per month from September 2003 and stored as monthly series in million USD. Its series are keyed by the IMF numbering of their rows and by the innermost maturity column, because template revisions reword labels and move footnote marks; a numbered row must keep the first two words of its label. Armenian rows are paired by order with the English rows of the same month and compared value by value. The English 2013 workbook holds only January 2014, so the months of 2013 come from the Armenian archive; ten Armenian sheets of 2006, 2009 and 2010 use another layout and are not compared. Section 36 repeats the current year of the archive and is stored as a second source of the same cells. At quarter ends the official reserve assets of the template differ from section 102, which includes the closing entries, and in November 2007 the English sheet repeats the October currency composition. Sections 105, 111, 294, 296 and 301 publish only Armenian workbooks: their series are read from the Armenian workbook (`observation_source.lang = 'hy'`), and their English and Russian labels are reviewed translations in `data/translations/overrides.csv`. SME loans (110) are monthly from December 2020, with year-end values for 2020 and 2021, and their interest rates are Excel fractions with `scale_factor = 100`. In the factoring workbook (111) each month heads a pair of columns, non-financial corporations and households, and the second column of later months repeats a wrong date, so only the first column of each pair dates it. Leasing (294, 296) is quarterly from March 2024 and splits into the main portfolio data, its structure by client, currency, economic sector and region, and overdue obligations; numbers of contracts and lessors are in units, amounts in million AMD. The bank lending survey (105) covers three quarters of 2025 for business, mortgage and consumer lending: the shares of banks reporting tightening, no change or easing and the net balance in percent, and the changes of the net balance from the previous quarter and year in percentage points. The survey of financial system participants (255) is published as one row per survey quarter, indicator and forecast horizon with the mean, standard deviation, quartiles and extremes of the answers; its series follow an indicator at a fixed number of quarters ahead of the survey quarter, and the English sheet 1d repeats the 2025 horizons for the 2026 survey, so horizons count from the first row of each survey. Capital adequacy and liquidity ratios (306) restart in June 2023 with N1 in place of N1(2) and are stored as two tables named from the legend under the sheet; the typed date 31/01/20010 is read as January 2010, and the liquidity coverage and net stable funding ratios from January 2025 are headed in the December 2024 row. In the payment infrastructure (137) an unlabelled row splits the ATMs of the total row by Yerevan and the regions, and the total written in the first ATM column is not stored again; its English labels type "РА" and "АТМ" in Cyrillic letters, which the build gives as "RA" and "ATM" in English labels, as it gives the Cyrillic "Т" of "Тransportations" in the GDP workbooks as a Latin T; series identifiers keep the published text. The external debt service schedule (44) holds one quarter, the end of June 2026 in the current edition. `v_file_coverage` and the `unnormalized_workbooks` check list the workbooks that are still kept only as raw cells.

## Translations

The Russian labels of all generic series and the Russian names of sections and workbook tables are reviewed and stored in `data/translations/overrides.csv`; balance-of-payments, investment-position and external-debt labels are composed from the Russian terms of the IMF Balance of Payments Manual, sixth edition (BPM6). Other machine translations, such as page and file titles, notes and prose, are not human-reviewed. Official English source text takes precedence over generated English. The Armenian original remains the authoritative field for translation review.
""",
        "translations.md": """# Translation pipeline

The only machine-translation backend is the locally installed `translategemma-12b-it` in LM Studio. The client calls `http://127.0.0.1:1234/v1/chat/completions` with temperature zero. No public translation endpoint or external translation API is used.

`source_text` stores significant Armenian page titles, notes, file titles, series/table labels, workbook text and PDF narrative with official English context when a paired source exists. `v_translation_required` limits mandatory English/Russian coverage to analytical labels, notes and methodology (CBA sections 171, 330, 225, 138 and 231). Full PDF/workbook prose remains available in Armenian and is optional rather than falsely reported as incomplete. `translation` stores final English and Russian labels, method, model, prompt version and review status. Official English is identified as `official_cba_en`; model outputs as `translategemma_en`, `translategemma_ru` or a documented fallback route.

Short strings are translated in numbered batches of at most ten items and 700 source characters; long texts use individually chunked requests. Batch numbering, language and completeness are validated, with automatic fallback to individual requests. Configurable local workers share the same LM Studio model at temperature zero, and memory is saved every 25 completed outputs. The CLI default is four; `--workers` controls parallelism. Short letter-number codes use a separately marked deterministic transliteration fallback when the model cannot produce a valid target-language code.

`data/translations/labels.csv` is the persistent memory. Existing translations from the two specialist projects are imported and reused. `overrides.csv` can contain `hy,en,ru` rows for reviewed terminology; overrides take precedence. `prose.csv` caches documentation translation while protecting code fences and Markdown link targets.
""",
        "maintenance.md": """# Maintenance and reproducibility

Use `make catalog` to discover new nested pages while reusing archived HTML, then `make fetch` to download only missing or previously failed files. Use the CLI with `catalog --refresh` for a fresh web snapshot. The downloader validates XLSX/ZIP structure, JSON/XML syntax, PDF signatures and legacy OLE XLS signatures before replacing a cached file. Install `antiword` and keep it on `PATH` to extract the two legacy DOC publications; DOCX extraction needs no additional system package.

Run `make integrate` after intentionally updating either sibling specialist project. Integration copies source code and data into `vendor/`, verifies its database quality checks and records the database checksum. The main build imports base tables into `price` and `property` and never modifies the source databases.

The normal update sequence is `make all`. For an offline rebuild use `make integrate build docs notebook snapshot qc`. If a vendored working DuckDB is absent, integration restores it from the project's ZStandard snapshot or verified Parquet base tables. Translation and documentation memories make repeated builds deterministic apart from source/manifests timestamps and database internals.

When changing parsing, add quality checks to `sql/qc.sql`, inspect `meta_extraction`, run `make lint` and `make test` (add a test under `tests/` for each new parsing rule), rebuild and execute all notebooks. Do not delete failed source records: retain their URL and error so source changes can be diagnosed.

When CBA corrects a value documented in `data/metadata/source_errors.csv`, the build fails until the rule is removed. When the `repeated_periods` check reports a new table column that repeats the previous period, compare it with the cells of both language versions and with other sections before documenting it there.

To publish a release, commit all changes, run `make snapshot` after the last build and then `make release` (`make release TAG=...` chooses the tag; the default is `data-` and the catalogue date). It stops when the working tree has uncommitted changes, when `data/parquet/manifest.json` does not describe the current database or when a quality check fails. Otherwise it writes the compressed database, the Parquet and raw-source ZIP archives, `release.json`, `SHA256SUMS` and `RELEASE_NOTES.md` to `data/release/`; the archives have a fixed timestamp and member order, so equal inputs give equal files. Then tag the commit named in `release.json`, push it and create the GitHub release from the files listed in `SHA256SUMS` and `SHA256SUMS` itself, with `RELEASE_NOTES.md` as its description; `make release` prints the command.
""",
    }


def dictionary(connection) -> str:
    objects = connection.execute("""
        SELECT schema_name, table_name, 'BASE TABLE' AS object_type, comment FROM duckdb_tables() WHERE NOT internal
        UNION ALL
        SELECT schema_name, view_name, 'VIEW', comment FROM duckdb_views() WHERE NOT internal
        ORDER BY schema_name, object_type, table_name
    """).fetchall()
    sections = ["# Data dictionary\n", "Generated from the DuckDB catalog after the final build. Imported specialist objects retain their source-project column names; see their vendored documentation for full semantics.\n"]
    for schema, name, object_type, comment in objects:
        columns = connection.execute("""
            SELECT column_name, data_type, is_nullable, comment FROM duckdb_columns()
            WHERE schema_name = ? AND table_name = ? ORDER BY column_index
        """, [schema, name]).fetchall()
        sections.append(f"## `{schema}.{name}`\n\nType: `{object_type}`. {comment or ''}\n")
        sections.append(markdown_table(("Column", "Type", "Nullable", "Description"), columns) + "\n")
    return "\n".join(sections)


def generate() -> None:
    connection = duckdb.connect(str(config.DUCKDB_PATH), read_only=True)
    c = counts(connection)
    english_dir = config.DOCS_DIR / "en"
    english_dir.mkdir(parents=True, exist_ok=True)
    (config.ROOT / "README.md").write_text(readme(c), encoding="utf-8")
    for name, content in static_docs(c).items():
        (english_dir / name).write_text(content, encoding="utf-8")
    dataset_rows = connection.execute("""
        SELECT d.dataset_id, d.section_id, d.title_en, d.title_hy, d.title_ru,
               count(o.observation_id), min(o.observation_date), max(o.observation_date)
        FROM dim_dataset d LEFT JOIN v_observation o ON o.dataset_id = d.dataset_id
        GROUP BY ALL ORDER BY d.section_id
    """).fetchall()
    file_rows = connection.execute("""
        SELECT file_id, lang, file_kind, format, status, size_bytes, left(sha256, 12), url, requested_url
        FROM meta_file ORDER BY file_kind, file_id
    """).fetchall()
    checks = connection.execute("SELECT check_name, status, details FROM qc_summary ORDER BY check_name").fetchall()
    shared_dictionary = dictionary(connection)
    connection.close()
    (config.DOCS_DIR / "data_dictionary.md").write_text(shared_dictionary, encoding="utf-8")
    translator = ProseTranslator()
    localized_headers = {
        lang: [translator.translate(text, lang) for text in
               ("Dataset ID", "Section", "English title", "Armenian title", "Russian title", "Observations", "First", "Last")]
        for lang in ("hy", "ru")
    }
    file_headers = {
        lang: [translator.translate(text, lang) for text in
               ("File ID", "Language", "Kind", "Format", "Status", "Bytes", "SHA-256 prefix", "URL", "Requested URL")]
        for lang in ("hy", "ru")
    }
    for lang in ("en", "hy", "ru"):
        target_dir = config.DOCS_DIR / lang
        target_dir.mkdir(parents=True, exist_ok=True)
        dataset_header = ("Dataset ID", "Section", "English title", "Armenian title", "Russian title", "Observations", "First", "Last") if lang == "en" else localized_headers[lang]
        files_header = (("File ID", "Language", "Kind", "Format", "Status", "Bytes", "SHA-256 prefix", "URL", "Requested URL")
                        if lang == "en" else file_headers[lang])
        inventory = f"# Source and data inventory\n\n## Datasets\n\n{markdown_table(dataset_header, dataset_rows)}\n\n## Files\n\n{markdown_table(files_header, file_rows)}\n\n## Quality checks\n\n{markdown_table(('Check', 'Status', 'Details'), checks)}\n"
        (target_dir / "inventory.md").write_text(inventory, encoding="utf-8")
        (target_dir / "data_dictionary.md").write_text(
            "# Data dictionary\n\nThe complete generated technical dictionary is in [../data_dictionary.md](../data_dictionary.md). Table names, column names and types are language-independent.\n",
            encoding="utf-8",
        )
        if lang != "en":
            root_readme = config.ROOT / f"README.{lang}.md"
            root_readme.write_text(translator.markdown((config.ROOT / "README.md").read_text(encoding="utf-8"), lang), encoding="utf-8")
            for source in sorted(english_dir.glob("*.md")):
                if source.name == "inventory.md":
                    continue
                target = target_dir / source.name
                target.write_text(translator.markdown(source.read_text(encoding="utf-8"), lang), encoding="utf-8")
                log.info("Localized %s", target.relative_to(config.ROOT))
