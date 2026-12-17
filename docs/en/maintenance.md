# Maintenance and reproducibility

Use `make catalog` to discover new nested pages while reusing archived HTML, then `make fetch` to download only missing or previously failed files. Use the CLI with `catalog --refresh` for a fresh web snapshot. The downloader validates XLSX/ZIP structure, JSON/XML syntax, PDF signatures and legacy OLE XLS signatures before replacing a cached file. Install `antiword` and keep it on `PATH` to extract the two legacy DOC publications; DOCX extraction needs no additional system package.

Run `make integrate` after intentionally updating either sibling specialist project. Integration copies source code and data into `vendor/`, verifies its database quality checks and records the database checksum. The main build imports base tables into `price` and `property` and never modifies the source databases.

The normal update sequence is `make all`. For an offline rebuild use `make integrate build docs notebook snapshot qc`. If a vendored working DuckDB is absent, integration restores it from the project's ZStandard snapshot or verified Parquet base tables. Translation and documentation memories make repeated builds deterministic apart from source/manifests timestamps and database internals.

When changing parsing, add quality checks to `sql/qc.sql`, inspect `meta_extraction`, run `make lint` and `make test` (add a test under `tests/` for each new parsing rule), rebuild and execute all notebooks. Do not delete failed source records: retain their URL and error so source changes can be diagnosed.

When CBA corrects a value documented in `data/metadata/source_errors.csv`, the build fails until the rule is removed. When the `repeated_periods` check reports a new table column that repeats the previous period, compare it with the cells of both language versions and with other sections before documenting it there.
