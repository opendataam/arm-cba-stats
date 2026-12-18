# AGENTS.md - arm-cba-stats

Rules for AI coding agents (Claude Code, Codex, Kimi, MiniMax, ZCode and others) working in this repository.
The repository is used both on Windows (`C:\workspace\opendataam\arm-cba-stats`) and in WSL2 Ubuntu (`~/workspace/opendataam/arm-cba-stats`); the two working copies are synchronised with git (remote `win` in WSL).

## Environment
- Python 3.12 managed by **uv**. Create or update the environment only with `make install`.
  Do not create other virtual environments, do not use other Python installations, do not `pip install` into a global interpreter.
- The environment is `.venv/` (`.venv/Scripts/python.exe` on Windows, `.venv/bin/python` on Linux). Never commit it and never copy it between Windows and WSL.
- Run project tasks with `make` from the repository root (works in PowerShell, cmd, Git Bash and WSL). Package code is in `src/arm_cba_stats`; without make use `PYTHONPATH=src <venv python> -m arm_cba_stats <command>`.
- Translation uses only the local LM Studio server at `http://127.0.0.1:1234` (model `translategemma-12b-it`). Never send data to external translation or LLM APIs.

## Commands
```
make install   create .venv and install the project
make all       catalog -> fetch -> integrate -> build -> translate -> build -> docs -> notebooks -> snapshot
make catalog   recursively catalogue CBA statistics pages and files
make fetch     download and validate every catalogued file
make integrate import the existing pricemon and propmon projects
make build     rebuild data/arm_cba_stats.duckdb from local sources
make translate complete missing translations with local TranslateGemma
make docs      generate localized documentation and data dictionary
make notebook  execute all three language notebooks
make snapshot  export verified Parquet files and the compressed database
make release   stage release files and checksums in data/release/ (clean tree, TAG=data-YYYY-MM-DD)
make qc        show database quality checks
make test      run unit tests (and database checks when the database is built)
```
Also: `make lint` (ruff), `make qc` (quality checks), `make lab LANG=ru|en|hy` (JupyterLab).

## Rules
- Keep the Makefile working on both Windows and Linux (`ifeq ($(OS),Windows_NT)` for path differences).
- Logs and scratch files go to `data/logs/` or the system temp directory, never to the repository root.
- Do not commit `.venv/`, caches, logs or the working database `data/*.duckdb` (see `.gitignore`).
- Do not delete or rewrite `data/raw/` (source snapshot) or `data/translations/` (translation memory) unless the task is explicitly about them: they are expensive to recreate.
- Before finishing: `make lint test`; if parsing or build code changed, also `make build qc` and `make test` on the rebuilt database.
- Tests live in `tests/` and use synthetic grids and series; add one for every new parsing or hierarchy rule.
- Make small, logically separate commits with clear messages. Never rewrite history or force-push.
- Line endings are LF (enforced by `.gitattributes`).