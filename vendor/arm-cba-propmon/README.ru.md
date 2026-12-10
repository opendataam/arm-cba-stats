# Рынок жилой недвижимости в Армении: данные CBA в DuckDB

**English** | [Հայերեն](README.hy.md) | [Русский](README.ru.md)

Это воспроизводимый набор данных, включающий базу данных [DuckDB](https://duckdb.org/) и исполняемые документы, содержащие данные Индекса цен на жилую недвижимость Центрального банка Армении ([CBA](https://www.cba.am/en/statistics/residential-property-price-index/277)). Проект разработан по аналогии с проектом `arm-tax-stats`, и включает в себя метаданные исходных файлов, коэффициенты преобразования, необработанные данные, агрегированные показатели, постоянную память для переводов и исполняемые блокноты.

Данные, собранные **9 декабря 2026 года**, содержат **18 исходных файлов**, **28 показателей**, **1940 квартальных наблюдений**, **3880 ссылок на ячейки с текстом на английском/армянском языках**, **108 переведенных блоков текста из армянских PDF-файлов** и **10 методологических коэффициентов**. Данные охватывают период **с первого квартала 2018 года по третий квартал 2026 года**. В настоящее время ссылки в отчетах охватывают период **с третьего квартала 2025 года по третий квартал 2026 года**.

> Изначальный URL-адрес, указанный для этого проекта, заканчивался на `/2777`, и при сборе данных возвращал HTTP 404 ошибку. Действующий раздел Центрального банка Армении имеет URL `/277`. Оба адреса зафиксированы в `meta_page`.

## Результаты работ

- `data/arm_cba_propmon.duckdb` — многоязычная аналитическая база данных с полной информацией об источнике данных;
- `data/raw/` — четыре HTML-страницы и все исходные файлы в форматах XLSX, JSON, XML и PDF;
- `data/catalog/` — ссылки, периоды отчетности, размеры файлов, временные метки и контрольные суммы SHA-256;
- `data/translations/` — базы данных переводов для меток и текстовых фрагментов, а также ручные корректировки;
- `data/parquet/` и `data/arm_cba_propmon.duckdb.zst` — переносимые резервные копии;
- `docs/en/`, `docs/hy/`, `docs/ru/` — локализованная документация и исполняемые блокноты Jupyter.

## Установка и сборка

Рекомендуется использовать Python 3.10+ и [uv](https://docs.astral.sh/uv/). Для перевода требуется LM Studio с моделью `translategemma-12b-it`; внешние сервисы перевода не используются.

```bash
make install
lms server start
lms load translategemma-12b-it --ttl 7200
make all
```

`make all` выполняет обнаружение каталогов, загрузку файлов, первоначальную сборку, поиск отсутствующих переводов, финальную сборку, локализацию документации, выполнение блокнотов и экспорт снимков. Полная пересборка из собранных исходников без изменения переводов выполняется следующим образом:

```bash
make build docs notebook qc
```

Полезные команды:

```bash
make qc                 # stored quality checks
make notebook           # execute all three notebooks and save outputs
make lab LANG=ru        # open Russian examples; also en or hy
make lint               # static checks
make snapshot           # verified Parquet and ZStandard snapshots
```

В операционной системе Windows, выполните следующие команды в Git Bash, если у вас установлена утилита `make`. Файл Makefile автоматически выбирает исполняемый файл `.venv/Scripts/python.exe`. Полный процесс без использования `make` выглядит следующим образом:

```bash
uv venv --allow-existing --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -e '.[dev,notebook,snapshot]'
export PYTHONPATH=src
PY=.venv/Scripts/python.exe
$PY -m arm_cba_propmon catalog
$PY -m arm_cba_propmon fetch
$PY -m arm_cba_propmon build
$PY -m arm_cba_propmon translate
$PY -m arm_cba_propmon build
$PY -m arm_cba_propmon docs
$PY scripts/generate_notebooks.py
$PY scripts/run_notebook.py
$PY -m arm_cba_propmon snapshot
$PY -m arm_cba_propmon qc
```

На системах Unix замените `PY` на `.venv/bin/python`. Отдельные команды интерфейса командной строки принимают аргументы `catalog`, `fetch`, `build`, `translate`, `docs`, `snapshot` и `qc`.

## Запрос

```sql
SELECT period_date, label_en, value
FROM v_observation
WHERE series_id = 'index_residential_am'
  AND calc_type_code = 'yoy'
ORDER BY period_date;
```

Используйте таблицу `v_observation` для анализа и таблицу `v_observation_lineage` для отслеживания каждого значения до соответствующих ячеек XLSX, специфичных для языка. Поля `series_id`, `calc_type_code`, `unit_code` и `period_date` являются стабильными аналитическими ключами; переведенные метки предназначены только для отображения, а не для объединения данных.

## Основные объекты

| Объект | Содержимое |
|---|---|
| `v_observation` | 1940 квартальных значений с многоязычными метками и единицами измерения |
| `observation_source`, `v_observation_lineage` | Информация об источнике данных и цепочке происхождения для каждого значения |
| `dim_series`, `dim_calc_type`, `dim_unit` | Многоязычные аналитические параметры |
| `meta_page`, `meta_file`, `meta_sheet` | Инвентаризация источников, контрольные суммы и статус обработки |
| `raw_xlsx_cell` | Ячейки без потерь данных из полных рабочих файлов Excel |
| `raw_pdf_page`, `pdf_link` | Полный извлеченный текст PDF-документов и встроенные ссылки |
| `pdf_text_unit` | Важные фрагменты текста на армянском языке, подписи и таблицы, переведенные на английский и русский языки |
| `methodology_weight` | Веса агрегирования за 2025 год из рисунка 2 методологии |
| `translation` | Информация об источнике перевода, используемой модели и статусе проверки |
| `qc_summary` | Результаты проверок качества, выполненных во время сборки данных |

## Блокноты Jupyter

- [English examples](docs/en/examples.ipynb)
- [Հայերեն օրինակներ](docs/hy/examples.ipynb)
- [Русские примеры](docs/ru/examples.ipynb)

Каждый блокнот содержит 18 практических разделов и 12 графиков, охватывающих такие темы, как исходные данные, многоязычный поиск, базовые индексы, годовые и квартальные изменения, совокупные изменения, географическое распределение, количество и стоимость транзакций, средняя стоимость транзакции (рассчитанная), веса методологии, поиск по PDF-файлам, проверки качества и происхождение данных. Результаты сохраняются для удобного просмотра.

## Структура репозитория

```text
├── Makefile                     reproducible pipeline
├── pyproject.toml               package and dependencies
├── src/arm_cba_propmon/
│   ├── catalog.py, fetch.py     discovery, downloads and validation
│   ├── xlsx.py, pdf.py          source-specific parsers
│   ├── translations.py, prose.py local Translategemma and persistent caches
│   ├── build.py                 atomic DuckDB rebuild
│   ├── docs.py                  inventory, dictionary and localization
│   └── snapshot.py              verified Parquet and ZStandard export
├── sql/                         schema, analytical views and quality checks
├── scripts/                     notebook generation, execution and JupyterLab settings
├── data/
│   ├── raw/                     immutable collected sources
│   ├── catalog/                 source manifests
│   ├── translations/            translation memories and overrides
│   └── parquet/                 portable table/view snapshots
└── docs/en, docs/hy, docs/ru    localized documentation and notebooks
```

## Важные примечания

- Источник экспортирует столбцы с информацией о ценовых индексах, добавляя символ `(%)`, даже в режиме базового индекса. База данных трактует тип расчета `22` как уровень индекса со значением **2018 = 100**, а не как процентное изменение.
- `yoy`, `qoq` и `ytd_yoy` – это различные показатели. Не следует смешивать их в одной временной последовательности.
- Значения транзакций хранятся в **миллиардах AMD**, а количество транзакций указывается численно. Средние значения транзакций, отображаемые в блокнотах, рассчитываются как `value / count × 1000`, что дает миллионы AMD; это не средние цены на недвижимость или цены за квадратный метр.
- Значения в файлах XLSX на английском и армянском языках сопоставляются по координатам листа и ячейки и должны совпадать точно. Ни одно значение не усредняется или корректируется автоматически.
- Значения на графиках в формате PDF, которые дублируют ряды данных из файлов XLSX, не оцифровываются. Полный текст, извлеченный из PDF-файлов, сохраняется; значительные блоки текста на армянском языке машинным способом переводятся и помечены как требующие проверки.
- Включаются только документы, ссылки на которые есть на актуальных страницах CBA на момент сбора данных. На данный момент страница не содержит ссылок на квартальные отчеты, предшествующие 2025Q3.
- Ручная терминология должна быть размещена в файле `data/translations/overrides.csv`; машинный вывод не представлен как проверенный человеком.

## Документация

[Источники](docs/en/sources.md) · [База данных](docs/en/database.md) · [Качество данных](docs/en/data_quality.md) · [Обслуживание](docs/en/maintenance.md) · [Инвентаризация](docs/en/inventory.md) · [Словарь данных](docs/en/data_dictionary.md)

Источник данных: Центральный банк Армении, <https://www.cba.am>. Авторские права на исходные данные принадлежат издателю. Лицензия для кода репозитория не выбрана.
