# Сопровождение и воспроизводимость

## Окружение

Нужен Python 3.10+. Runtime-зависимости — DuckDB, lxml, requests. Для тетрадок устанавливаются JupyterLab, pandas, matplotlib, nbclient, nbformat, ipykernel; для разработки — Ruff.

```bash
make install
```

Без `make`:

```bash
python -m venv .venv
.venv/bin/python -m pip install -e '.[dev,notebook]'          # Linux/macOS
.venv/Scripts/python.exe -m pip install -e '.[dev,notebook]'  # Windows
```

## Полное обновление

Запустите LM Studio с TranslationGemma и выполните:

```bash
make all
```

Последовательность: `collect → build → translate → build → docs → notebook → snapshot`. Первая база обнаруживает тексты, окончательная заполняет русские справочники и проверяет покрытие.

В Windows Git Bash без `make`:

```bash
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon collect
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon build
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon translate
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon build
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon docs
.venv/Scripts/python.exe scripts/run_notebook.py
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon snapshot
```

`collect --force` игнорирует кеш. Для локальной пересборки достаточно `build`, `docs`, `notebook`, `snapshot`; сеть и LM Studio не нужны.

## Тетрадки

Общий источник шаблонов — `scripts/generate_notebooks.py`. Пересоздавайте файлы только при намеренном изменении шаблонов:

```bash
.venv/Scripts/python.exe scripts/generate_notebooks.py
.venv/Scripts/python.exe scripts/run_notebook.py
```

Генерация очищает старые результаты; выполнение запускает все ячейки и сохраняет таблицы/графики в тетрадках. Интерактивно: `make lab LANG=ru`, также `en` и `hy`.

## QC и линтер

```bash
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon qc
.venv/Scripts/python.exe -m ruff check src scripts
```

Проверяйте каждый `WARN` и не публикуйте базу с `ERROR`. Предупреждение о переводах допустимо только в первичной сборке.

## Снимки и Parquet

Версионируйте `data/raw/`, `data/catalog/`, `data/translations/`. Не переименовывайте сырые файлы без обновления каталога. Сборка независимо проверяет размеры и SHA-256.

Рабочий несжатый DuckDB игнорируется git, поскольку воспроизводится. `data/parquet/` и `manifest.json` содержат переносимые объекты, строки, размеры, хеши и хеш базы. Каждый Parquet проверяется двусторонним `EXCEPT ALL` против DuckDB.

## Новые показатели ЦБ

Неизвестный ярлык вызывает ошибку. Для поддержки:

1. изучить все шесть представлений и языковые даты;
2. добавить стабильный код и точный английский ярлык в `INDICATORS` в `src/arm_cba_pricemon/parser.py`;
3. назначить семейство/COICOP и проверить сравнения;
4. обновить локализованную документацию и при необходимости тетрадки;
5. пересобрать, перевести новые строки, выполнить QC и все тетрадки.

Нельзя пропускать неизвестные ярлыки или превращать неучтённые ненулевые значения в ноль. Отсутствующие наблюдения остаются отсутствующими, технические нули — заполнителями.

## Очистка

`make clean` удаляет только генерируемые несжатые рабочие файлы DuckDB, сохраняя источники, переводы и Parquet. После прерванного процесса можно удалить `.building.duckdb` и `parquet.building/`; успешная сборка и экспорт заменяют результаты атомарно.
