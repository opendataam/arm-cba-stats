# Maintenance

## Routine refresh

Run `make all` when the CBA publishes a new quarter. The catalogue step archives current pages and discovers linked files. Downloads are content-validated and checksummed. Static PDF files with a recorded checksum are retained. Complete exports are refreshed because their URLs remain constant when new quarters are added; catalogue history in version control preserves the previous checksums.

The observation-count and file-count checks in `sql/qc.sql` describe the current snapshot. When a new legitimate quarter or report appears, update those expectations deliberately and document the new coverage in the English README. Do not weaken a check merely to make a failed build pass.

## Offline rebuild

After collection and translation, run `make build` to reconstruct the database entirely from local raw files and translation memories. `make docs` regenerates inventories and localized documents; cached prose translations avoid further model calls. `make notebook` executes all notebooks against the rebuilt database.

## LM Studio

Start the local service and load the model before translating new text:

```bash
lms server start
lms load translategemma-12b-it --ttl 7200
```

The translator uses the official TranslateGemma prompt template with explicit source and target language codes. If the local endpoint stops, it invokes `lms server start` and reloads the model before retrying. It checkpoints `labels.csv` every five strings and `prose.csv` after each document block. An interrupted run can be repeated safely; completed strings are reused. Invalid target scripts and prompt-echo artifacts are rejected or cleaned before the final build. If a direct Armenian-to-Russian translation repeatedly fails but an English translation is available, the pipeline uses the same model through English and records `translategemma_en_ru` as the method. Documentation translation can similarly use an English–Russian–Armenian or English–Armenian–Russian route; its `route` is recorded in `prose.csv`.

To update only the manifest without contacting LM Studio, run `PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_propmon translate --offline` on Windows or the equivalent `.venv/bin/python` path on Unix.

## Terminology review

Edit `data/translations/overrides.csv` for a reviewed Armenian–English–Russian label. Overrides take precedence over machine output and are marked `manual_override` and reviewed. Keep source Armenian text exact, including punctuation. Rebuild after changing overrides.

Documentation and notebook narratives have a separate source-language-aware cache in `prose.csv`. Edit the English source before regenerating translations; do not maintain three divergent narrative versions independently.

## Parser changes

The XLSX parser assumes the five-sheet order and shared cell coordinates in the two language editions. A new workbook layout must be inspected before changing `CALC_BY_SHEET_INDEX`. Cross-language checks detect value misalignment, but maintainers should also verify headers and sheet names.

The PDF significant-text filter is intentionally conservative. Changes should be reviewed against all current reports and the methodology to ensure that narrative is not discarded and long chart-axis sequences are not sent for translation.

## Validation and release

Run `make lint`, `make qc` and `make notebook` before publishing. `make snapshot` exports every table and view as Parquet, verifies exact two-way `EXCEPT ALL` equality and writes a checksummed manifest. It also compresses DuckDB with ZStandard level 19.

The working uncompressed DuckDB and virtual environment are ignored by git. Raw sources, catalogues, translations, documentation and portable snapshots are intended for long-term maintenance.
