VENV ?= .venv
PY ?= $(if $(wildcard $(VENV)/Scripts/python.exe),$(VENV)/Scripts/python.exe,$(if $(wildcard $(VENV)/bin/python),$(VENV)/bin/python,python3))
UV := $(shell command -v uv 2>/dev/null)
RUN = PYTHONPATH=src $(PY) -m arm_cba_stats

.PHONY: help install all catalog fetch integrate build translate docs notebook notebooks-generate lab snapshot release qc lint test clean

help:
	@echo "make install   create $(VENV) and install the project"
	@echo "make all       catalog -> fetch -> integrate -> build -> translate -> build -> docs -> notebooks -> snapshot"
	@echo "make catalog   recursively catalogue CBA statistics pages and files"
	@echo "make fetch     download and validate every catalogued file"
	@echo "make integrate import the existing pricemon and propmon projects"
	@echo "make build     rebuild data/arm_cba_stats.duckdb from local sources"
	@echo "make translate complete missing translations with local TranslateGemma"
	@echo "make docs      generate localized documentation and data dictionary"
	@echo "make notebook  execute all three language notebooks"
	@echo "make snapshot  export verified Parquet files and the compressed database"
	@echo "make release   stage release files and checksums in data/release/ (TAG=data-YYYY-MM-DD)"
	@echo "make qc        show database quality checks"
	@echo "make test      run unit tests (and database checks when data/arm_cba_stats.duckdb exists)"

install:
ifdef UV
	$(UV) venv --allow-existing --python 3.12 $(VENV)
	$(UV) pip install --python $(PY) -e '.[dev,notebook,snapshot]'
else
	python3 -m venv $(VENV)
	$(PY) -m pip install -e '.[dev,notebook,snapshot]'
endif

all: catalog fetch integrate build translate build docs notebook snapshot

catalog:
	$(RUN) catalog

fetch:
	$(RUN) fetch

integrate:
	$(RUN) integrate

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
	$(PY) -m jupyter lab docs/$(NOTEBOOK_LANG)/examples.ipynb

snapshot:
	$(RUN) snapshot

release:
	$(RUN) release $(if $(TAG),--tag $(TAG))

qc:
	$(RUN) qc

lint:
	$(PY) -m ruff check src scripts tests

test:
	$(PY) -m pytest

clean:
	rm -f data/arm_cba_stats.duckdb data/*.building.duckdb data/*.duckdb.wal
