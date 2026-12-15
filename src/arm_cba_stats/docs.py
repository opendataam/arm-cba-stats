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
rows = con.execute(\"\"\"
    SELECT dataset_en, series_en, observation_date, value
    FROM v_observation
    WHERE origin = 'pricemon'
      AND series_id = 'cpi'
      AND comparison_code = 'same_period_previous_year'
    ORDER BY observation_date DESC
    LIMIT 12
\"\"\").fetchall()
con.close()
```

Use stable identifiers (`dataset_id`, `series_id`, `comparison_code`, `observation_id`) for joins. Trilingual labels are presentation fields. `v_latest_observation` returns the latest period per series and comparison basis; `v_observation_lineage` traces values to source URLs, files and checksums.

## Main objects

{markdown_table(("Object", "Contents"), [
    ("v_observation", "Unified generic, price and property long-format observations"),
    ("observation / dim_series / dim_dataset", "Normalized generic CBA exports and trilingual dimensions"),
    ("price.*", "Complete specialist price-statistics tables imported from arm-cba-pricemon"),
    ("property.*", "Complete specialist residential-property tables imported from arm-cba-propmon"),
    ("meta_page / meta_file / meta_extraction", "Source inventory, checksums and explicit parser outcomes"),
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

- Generic analytical observations come from complete JSON exports. Values retain their published units and are never implicitly rescaled. The generic schema does not infer a common unit or comparison basis from heterogeneous labels.
- Linked XLS/XLSX publications have heterogeneous layouts. Every non-empty cell is preserved in `raw_xlsx_cell`; they are not falsely coerced into one time-series model. Complete JSON exports supply the normalized generic series.
- `period_date` uses the first day of the published year, month, quarter or exact date as a sorting key. The original `period_label` is always retained. Unparsed period labels remain available with a null date.
- Price indices around 100 are not percentage changes; specialist price views provide derived changes. Property calculation modes and units must not be mixed.
- Only documents linked from the recursively discovered statistics portal at collection time are included. Broken links and parser failures remain visible in `meta_file` and `meta_extraction`.
- Official English labels are preserved in `en_official`. Other English and Russian outputs are machine-generated locally, marked unreviewed and cached. Required coverage is limited to analytical labels, notes and methodology; full PDF/workbook prose remains available in Armenian. Manual terminology belongs in `data/translations/overrides.csv`.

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

`v_observation` unions generic observations with the specialist price and property tables. The `price` and `property` schemas preserve all base tables from their source projects, so specialist dimensions, comparison bases, units and quality tables remain available. `v_latest_observation` and `v_observation_lineage` provide cross-project analysis and provenance.

Raw workbook cells are stored by file, sheet, row and column, with text, numeric, Boolean and formula fields. PDF pages retain complete extracted text and embedded links. Significant Armenian PDF blocks additionally appear in `pdf_text_unit`. Ordered text from legacy DOC and modern DOCX files is preserved in `raw_document_text`; trilingual joins are available through `v_document_text` and `v_workbook_text`.

See the generated [data dictionary](../data_dictionary.md) for every main-schema column and catalog comment. Imported table columns are also listed there; their complete documentation remains in the corresponding `vendor/` project.
""",
        "data_quality.md": """# Data quality and interpretation

`qc_summary` is regenerated on every build. `ERROR` prevents replacement of the working database. `WARN` identifies a source or translation issue that must be visible rather than silently discarded. Run `make qc` for the current results.

File checksums and sizes are verified before every build. Generic English and Armenian JSON values are linked at observation level and differences above `1e-8` are reported. Integrated source databases must have no `ERROR` rows in their own `qc_summary` before import.

Do not compare values solely because they share a date. Inspect dataset, series label, specialist comparison basis and unit. Do not sum indices or mix monthly, quarterly and annual periodicities. A missing observation is not zero. Raw workbook zeros remain source values and are not generally treated as missing in the generic layer.

Machine translations are not human-reviewed. Official English source text takes precedence over generated English. The Armenian original remains the authoritative field for translation review.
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

When changing parsing, add quality checks to `sql/qc.sql`, inspect `meta_extraction`, run `make lint`, rebuild and execute all notebooks. Do not delete failed source records: retain their URL and error so source changes can be diagnosed.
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
