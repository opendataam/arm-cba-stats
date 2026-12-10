# Устройство базы данных

Рабочий файл — `data/arm_cba_pricemon.duckdb`. Сборка атомарна: схема, разбор и QC выполняются в `arm_cba_pricemon.building.duckdb`, а статус `ERROR` запрещает замену существующей базы.

## Наблюдения

`price_observation` содержит одну строку на сочетание `indicator_code`, `comparison_code`, `observation_date`. Хеш-ключ `observation_id` детерминирован этими естественными полями. `value` — индекс полной точности из английского JSON; `period_year`, `period_month` предназначены для фильтров.

| сравнение | строк | первый месяц |
|---|---:|---|
| `previous_period` | 3 652 | 1993-01 |
| `same_period_previous_year` | 3 580 | 1994-01 |
| `december_previous_year` | 3 020 | 1993-01 |
| `same_period_previous_year_cumulative` | 3 007 | 1994-01 |

`v_price_observation` добавляет трёхъязычные названия и `change_pct = value - 100`. Значение `value` не масштабируется. `v_latest_observation` выбирает последнюю дату отдельно для показателя и базы сравнения. `v_annual_december` фильтрует декабрьские годовые значения и не вычисляет среднегодовую инфляцию.

## Справочники

- `dim_indicator` — 18 стабильных кодов, порядок источника, семейство, COICOP, армянское, официальное английское и русское TranslationGemma-название;
- `dim_comparison` — четыре кода, ID расчёта ЦБ, порядок раздела, месячный период, признак нарастания и названия;
- `dim_unit` — единица `percent_index`: опубликованный индекс около 100, а не сохранённое процентное изменение;
- `meta_language` — армянский, английский и русский; русский является языком сводной базы, но не страницы ЦБ в этом разделе.

Официальный английский не заменяется модельным вариантом. Оба модельных перевода остаются в `translation`.

## Происхождение и сырые ячейки

`observation_source` содержит шесть строк на наблюдение — по одной на язык и формат. Хранятся исходное число, отличие от JSON, раздел и ярлык; для XLSX также лист, строка, столбец и `cell_ref`.

`v_observation_lineage` соединяет их с естественными ключами и `meta_file`, добавляя URL, локальный путь и SHA-256:

```sql
SELECT indicator_code, comparison_code, observation_date,
       lang, ext, source_value, cell_ref, url
FROM v_observation_lineage
WHERE observation_id = (
    SELECT observation_id FROM v_latest_observation
    WHERE indicator_code = 'cpi' AND comparison_code = 'previous_period'
)
ORDER BY lang, ext;
```

`raw_xlsx_cell` без потерь хранит непустые ячейки, типы, числа, текст, формулы и координаты. `meta_sheet` содержит статистику восьми листов: строки, ячейки, числа, наблюдения и нули-заполнители. `meta_page`, `meta_file` и `v_sources` образуют слой провенанса.

## Тексты и переводы

- `source_text` — стабильный ID, тип, ключ, армянский оригинал и официальный английский;
- `translation` — английский/русский ответы TranslationGemma, официальный контекст, метод, модель, версия шаблона и признак проверки;
- `source_note` — трёхъязычная атрибуция и URL ЦБ.

## QC

`qc_summary` — результаты проверок каждой сборки. `qc_value_mismatch` — отличия форматов свыше `1e-8`. `qc_xlsx_placeholder_zero` — технические нули, исключённые из наблюдений. Проверки определены в `sql/qc.sql`.

## Примеры

```sql
SELECT coicop_code, indicator_ru, observation_date, change_pct
FROM v_latest_observation
WHERE family = 'coicop' AND comparison_code = 'same_period_previous_year'
ORDER BY coicop_code;
```

```sql
SELECT observation_date, value, change_pct
FROM v_price_observation
WHERE indicator_code = 'cpi' AND comparison_code = 'previous_period'
ORDER BY observation_date;
```

```sql
SELECT indicator_code, family, coicop_code, label_hy, label_en, label_ru
FROM dim_indicator ORDER BY source_order;
```

Все типы, число строк и комментарии каталога приведены в [словаре данных](../data_dictionary.md).
