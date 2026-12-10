VENV ?= .venv
PYTHON ?= python
ifeq ($(OS),Windows_NT)
PY = $(VENV)/Scripts/python.exe
else
PY = $(VENV)/bin/python
endif
RUN = PYTHONPATH=src $(PY) -m arm_cba_pricemon

.PHONY: help install all collect build translate docs notebook notebooks-generate lab snapshot qc lint clean

help:
	@echo "make install   create $(VENV) and install the package"
	@echo "make all       collect -> build -> translate -> build -> docs -> notebooks -> snapshot"
	@echo "make collect   download CBA pages and all complete exports"
	@echo "make build     atomically rebuild data/arm_cba_pricemon.duckdb"
	@echo "make translate update TranslationGemma hy/en/ru translation memory"
	@echo "make docs      generate source inventories and the data dictionary"
	@echo "make notebook  execute docs/{en,hy,ru}/examples.ipynb and save outputs"
	@echo "make lab       open a notebook in Jupyter Lab (LANG=en, hy or ru; default: en)"
	@echo "make snapshot  export and verify every table/view as Parquet"
	@echo "make qc        print database quality checks"
	@echo "make lint      run ruff"

install:
	$(PYTHON) -m venv $(VENV)
	$(PY) -m pip install -e '.[dev,notebook]'

all: collect build translate build docs notebook snapshot

collect:
	$(RUN) collect

build:
	$(RUN) build

translate:
	$(RUN) translate

docs:
	$(RUN) docs

notebooks-generate:
	$(PY) scripts/generate_notebooks.py

notebook:
	$(PY) scripts/run_notebook.py

NOTEBOOK_LANG := $(if $(filter en hy ru,$(LANG)),$(LANG),en)
lab:
	$(PY) -m jupyterlab --config scripts/jupyter_lab_config.py --LabApp.default_url=/lab/tree/docs/$(NOTEBOOK_LANG)/examples.ipynb

snapshot:
	$(RUN) snapshot

qc:
	$(RUN) qc

lint:
	$(PY) -m ruff check src scripts

clean:
	rm -f data/arm_cba_pricemon.duckdb data/*.building.duckdb data/*.duckdb.wal
