# Central Bank of Armenia statistics in DuckDB

**English** | [Հայերեն](README.hy.md) | [Русский](README.ru.md)

A reproducible collector and trilingual DuckDB database for the Central Bank of Armenia [statistics portal](https://www.cba.am/en/statistics). The project integrates the existing `arm-cba-pricemon` and `arm-cba-propmon` datasets and follows the source-lineage design of `arm-tax-stats`.

## Build

Python 3.10+ is required. `uv` is used when available. Translation uses only the locally installed `translategemma-12b-it` model through LM Studio at `http://127.0.0.1:1234`.

```bash
make install
lms server start
lms load translategemma-12b-it --ttl 7200
make all
```

To rebuild from collected sources without network access, run `make integrate build docs notebook snapshot`. On Windows, run these commands in Git Bash; the Makefile automatically selects `.venv/Scripts/python.exe`.

See `docs/en/`, `docs/hy/` and `docs/ru/` for documentation and executable Jupyter notebooks. Source-data rights remain with the Central Bank of Armenia and the original publishers. No repository-code licence has been selected.
