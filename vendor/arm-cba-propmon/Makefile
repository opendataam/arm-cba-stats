VENV ?= .venv
PY ?= $(if $(wildcard $(VENV)/Scripts/python.exe),$(VENV)/Scripts/python.exe,$(if $(wildcard $(VENV)/bin/python),$(VENV)/bin/python,python3))
UV ?= $(shell command -v uv 2>/dev/null || echo "$(HOME)/.local/bin/uv")
RUN = PYTHONPATH=src $(PY) -m arm_cba_propmon

.PHONY: help install all catalog fetch build translate docs notebooks-generate notebook lab snapshot qc lint clean

help:
	@echo "make install   create the virtual environment and install dependencies"
	@echo "make all       catalog -> fetch -> build -> translate -> build -> docs -> notebooks -> snapshot"
	@echo "make catalog   discover CBA pages, exports and PDF documents"
	@echo "make fetch     download all catalogued source files"
	@echo "make build     rebuild DuckDB from the local source snapshot"
	@echo "make translate fill missing translations through local LM Studio Translategemma"
	@echo "make docs      generate trilingual documentation and data dictionary"
	@echo "make notebook  execute and save docs/{en,hy,ru}/examples.ipynb"
	@echo "make snapshot  export Parquet and compressed DuckDB snapshots"
	@echo "make qc        show stored database quality checks"
	@echo "make lint      run ruff"

install:
	$(UV) venv --allow-existing --python 3.12 $(VENV)
	$(UV) pip install --python $(PY) -e '.[dev,notebook,snapshot]'

all: catalog fetch build translate build docs notebook snapshot

catalog:
	$(RUN) catalog

fetch:
	$(RUN) fetch

build:
	$(RUN) build

translate:
	$(RUN) translate

docs:
	$(RUN) docs

notebooks-generate:
	PYTHONPATH=src $(PY) scripts/generate_notebooks.py

notebook:
	$(PY) scripts/run_notebook.py

NOTEBOOK_LANG := $(if $(filter en hy ru,$(LANG)),$(LANG),en)
lab:
	$(PY) -m jupyter trust docs/$(NOTEBOOK_LANG)/examples.ipynb
	$(PY) -m jupyter lab --config scripts/jupyter_lab_config.py docs/$(NOTEBOOK_LANG)/examples.ipynb

snapshot:
	$(RUN) snapshot

qc:
	$(RUN) qc

lint:
	$(PY) -m ruff check src scripts

clean:
	rm -f data/arm_cba_propmon.duckdb data/*.building.duckdb data/*.duckdb.wal
