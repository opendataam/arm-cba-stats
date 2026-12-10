# Maintenance and reproducibility

## Environment

Python 3.10+ is required. Runtime dependencies are DuckDB, lxml and requests. Notebook extras install JupyterLab, pandas, matplotlib, nbclient, nbformat and ipykernel; development extras install Ruff. Versions are resolved by pip and recorded in the local environment, not assumed from the host.

```bash
make install
```

Equivalent standard Python setup:

```bash
python -m venv .venv
.venv/bin/python -m pip install -e '.[dev,notebook]'       # Linux/macOS
.venv/Scripts/python.exe -m pip install -e '.[dev,notebook]'  # Windows
```

## Full refresh

Ensure LM Studio is serving TranslationGemma, then run:

```bash
make all
```

The sequence is `collect → build → translate → build → docs → notebook → snapshot`. The initial build discovers source texts; the final build fills Russian dimensions and verifies translation coverage.

Without `make`, use the module interface. From Windows Git Bash:

```bash
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon collect
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon build
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon translate
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon build
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon docs
.venv/Scripts/python.exe scripts/run_notebook.py
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon snapshot
```

Use `collect --force` to bypass checksum-based caching. Routine local rebuilds need only `build`, `docs`, `notebook` and `snapshot`; they do not access CBA or LM Studio.

## Notebooks

`scripts/generate_notebooks.py` is the shared source for all language versions. Regenerate only after intentionally changing templates:

```bash
.venv/Scripts/python.exe scripts/generate_notebooks.py
.venv/Scripts/python.exe scripts/run_notebook.py
```

Generation clears old outputs; execution runs every cell and saves tables/charts in the notebooks. Open one interactively with `make lab LANG=en`, `hy` or `ru`.

## Quality and lint

```bash
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon qc
.venv/Scripts/python.exe -m ruff check src scripts
```

Review every `WARN` and do not publish while an `ERROR` exists. A pre-translation build intentionally warns about missing translations; the final build must not.

## Raw snapshot and checksums

Treat `data/raw/`, `data/catalog/` and `data/translations/` as versioned source inputs. Do not rename raw files without updating their catalog records. The build independently verifies sizes and SHA-256 before parsing.

The uncompressed working DuckDB is ignored by git because it is reproducible. `data/parquet/` contains portable exports and `manifest.json` with object names, row counts, sizes, hashes and the source database hash. Each Parquet object is verified by a two-way `EXCEPT ALL` comparison against DuckDB.

## Extending the parser

A new CBA indicator causes an explicit unknown-label error. To support it:

1. inspect all six source representations and verify language/date alignment;
2. add a stable code and exact English label to `INDICATORS` in `src/arm_cba_pricemon/parser.py`;
3. assign its family/COICOP code and check supported comparisons;
4. update localized documentation and notebook examples where appropriate;
5. rebuild, translate new source texts, rerun QC and execute all notebooks.

Do not bypass unknown labels or convert unmapped non-zero cells to zero. Missing observations remain missing; technical XLSX zeros remain placeholders.

## Cleanup

`make clean` removes only generated uncompressed DuckDB working files. It preserves raw sources, translation memory and Parquet snapshots. Temporary `.building.duckdb` and `parquet.building/` artifacts are safe to remove after an interrupted run; a successful build/export replaces them atomically.
