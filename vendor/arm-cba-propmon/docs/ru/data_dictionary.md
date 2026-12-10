# Словарь данных

Создан на основе комментариев в каталоге DuckDB после финальной сборки.

## `dim_calc_type`

Тип: `BASE TABLE`. Режимы расчета показателей CBA: значение, квартальный рост, годовой рост, кумулятивный годовой рост и базовый индекс.

| Колонка | Тип | Может быть пустым | Описание |
|---|---|---|---|
| calc_type_id | INTEGER | Нет |  |
| code | VARCHAR | Нет |  |
| name_hy | VARCHAR | Нет |  |
| name_en | VARCHAR | Нет |  |
| name_ru | VARCHAR | Да |  |
| unit_code | VARCHAR | Да |  |

## `dim_series`

Тип: `BASE TABLE`. Двадцать восемь логических показателей рынка недвижимости. Английские метки являются официальными метками CBA; армянские метки взяты из соответствующего столбца в экспорте на армянском языке.

| Столбец | Тип | Может быть пустым | Описание |
|---|---|---|---|
| series_id | VARCHAR | Нет |  |
| series_kind | VARCHAR | Нет | price_index \| transaction_count \| transaction_value. |
| property_type | VARCHAR | Нет |  |
| geography_code | VARCHAR | Нет | AM \| YER \| YER_CENTER \| YER_EAST \| YER_NORTH \| YER_SOUTH \| YER_WEST \| OUTSIDE_YEREVAN. |
| unit_code | VARCHAR | Да |  |
| label_hy | VARCHAR | Нет |  |
| label_en | VARCHAR | Нет |  |
| label_ru | VARCHAR | Да |  |
| label_en_source | VARCHAR | Нет |  |
| source_column | INTEGER | Нет |  |

## `dim_unit`

Тип: `BASE TABLE`. Опубликованные единицы измерения; значения не масштабируются автоматически.

| Колонка | Тип | Может быть пустым | Описание |
|---|---|---|---|
| unit_code | VARCHAR | Нет |  |
| name_hy | VARCHAR | Нет |  |
| name_en | VARCHAR | Нет |  |
| name_ru | VARCHAR | Да |  |
| value_kind | VARCHAR | Нет |  |

## `meta_file`

Тип: `BASE TABLE`. Содержит информацию обо всех собранных файлах в форматах XLSX, JSON, XML и PDF, включая метаданные об источнике и контрольную сумму SHA-256.

| Колонка | Тип | Может быть NULL | Описание |
|---|---|---|---|
| file_id | VARCHAR | Нет |  |
| document_key | VARCHAR | Нет |  |
| source_lang | VARCHAR | Нет |  |
| file_kind | VARCHAR | Нет |  |
| format | VARCHAR | Нет |  |
| period_year | INTEGER | Да |  |
| period_quarter | INTEGER | Да |  |
| title | VARCHAR | Да |  |
| title_en | VARCHAR | Да |  |
| title_hy | VARCHAR | Да |  |
| title_ru | VARCHAR | Да |  |
| url | VARCHAR | Нет |  |
| original_filename | VARCHAR | Нет |  |
| size_bytes | BIGINT | Да |  |
| sha256 | VARCHAR | Да |  |
| downloaded_at | TIMESTAMP WITH TIME ZONE | Да |  |
| local_path | VARCHAR | Нет |  |

## `meta_language`

Тип: `BASE TABLE`. Языки, используемые в объединенной базе данных; исходные страницы системы CBA на английском и армянском языках.

| Колонка | Тип | Может быть пустым? | Описание |
|---|---|---|---|
| lang | VARCHAR | Нет |  |
| site_code | VARCHAR | Да |  |
| name_en | VARCHAR | Нет |  |
| name_hy | VARCHAR | Нет |  |
| name_ru | VARCHAR | Нет |  |

## `meta_page`

Тип: `BASE TABLE`. Архив HTML-страниц CBA. Поле `requested_url` сохраняет исходный указанный адрес /2777, который при сборе данных возвращал ошибку 404.

| Колонка | Тип | Может быть NULL | Описание |
|---|---|---|---|
| page_id | VARCHAR | Нет |  |
| lang | VARCHAR | Нет |  |
| page_kind | VARCHAR | Нет |  |
| section_id | INTEGER | Нет |  |
| url | VARCHAR | Нет |  |
| requested_url | VARCHAR | Нет |  |
| title | VARCHAR | Да |  |
| title_en | VARCHAR | Да |  |
| title_hy | VARCHAR | Да |  |
| title_ru | VARCHAR | Да |  |
| fetched_at | TIMESTAMP WITH TIME ZONE | Нет |  |
| sha256 | VARCHAR | Нет |  |
| local_path | VARCHAR | Нет |  |

## `meta_sheet`

Тип: `BASE TABLE`. Инвентаризация листов и результаты их обработки для каждого языкового варианта экспорта в формат XLSX.

| Колонка | Тип | Может быть NULL | Описание |
|---|---|---|---|
| file_id | VARCHAR | Нет |  |
| sheet_index | INTEGER | Нет |  |
| sheet_name | VARCHAR | Нет |  |
| calc_type_id | INTEGER | Да |  |
| source_rows | INTEGER | Нет |  |
| source_columns | INTEGER | Нет |  |
| n_cells | INTEGER | Нет |  |
| numeric_cells | INTEGER | Нет |  |
| parsed_observations | INTEGER | Нет |  |
| parse_status | VARCHAR | Нет |  |

## `methodology_weight`

Тип: `BASE TABLE`. Веса агрегирования RPPI на 2025 год, указанные в разделе 2 методического документа (PDF); дробные значения хранятся в диапазоне от 0 до 1.

| Колонка | Тип | Может быть NULL | Описание |
|---|---|---|---|
| file_id | VARCHAR | Нет |  |
| weight_year | INTEGER | Нет |  |
| series_id | VARCHAR | Нет |  |
| weight_fraction | DOUBLE | Нет |  |
| source_page | INTEGER | Нет |  |

## `observation`

Тип: `BASE TABLE`. Основная таблица, содержащая квартальные данные, полученные из полного файла Excel на английском языке. Данные дедуплицированы между различными языковыми версиями.

| Колонка | Тип | Может быть NULL | Описание |
|---|---|---|---|
| observation_id | VARCHAR | Нет |  |
| series_id | VARCHAR | Нет |  |
| calc_type_id | INTEGER | Нет |  |
| period_date | DATE | Нет |  |
| period_year | INTEGER | Нет |  |
| period_quarter | INTEGER | Нет |  |
| value | DOUBLE | Нет |  |

## `observation_source`

Тип: `BASE TABLE`. Обеспечивает двустороннюю связь между каждым основным наблюдением и соответствующими ячейками в файлах XLSX на английском и армянском языках.

| Колонка | Тип | Может быть NULL | Описание |
|---|---|---|---|
| observation_id | VARCHAR | Нет |  |
| file_id | VARCHAR | Нет |  |
| sheet_index | INTEGER | Нет |  |
| row_num | INTEGER | Нет |  |
| col_num | INTEGER | Нет |  |
| cell_ref | VARCHAR | Нет |  |
| source_value | DOUBLE | Нет |  |

## `pdf_link`

Тип: `BASE TABLE`. Внешние гиперссылки, встроенные в страницы исходного PDF-документа.

| Колонка | Тип | Может быть NULL | Описание |
|---|---|---|---|
| file_id | VARCHAR | Нет |  |
| page_number | INTEGER | Нет |  |
| link_index | INTEGER | Нет |  |
| url | VARCHAR | Нет |  |
| rectangle | VARCHAR | Да |  |

## `pdf_text_unit`

Тип: `BASE TABLE`. Содержит важные армянские заголовки, текст, подписи и блоки таблиц, извлеченные из файлов PDF и переведенные с помощью локального компонента Translategemma. Необработанный, нефильтрованный текст хранится в таблице `raw_pdf_page`.

| Колонка | Тип | Может быть NULL | Описание |
|---|---|---|---|
| text_id | VARCHAR | Нет |  |
| file_id | VARCHAR | Нет |  |
| page_number | INTEGER | Нет |  |
| unit_index | INTEGER | Нет |  |
| unit_kind | VARCHAR | Нет |  |
| text_hy | VARCHAR | Нет |  |
| text_en | VARCHAR | Да |  |
| text_ru | VARCHAR | Да |  |
| translation_status | VARCHAR | Нет |  |

## `qc_summary`

Тип: `BASE TABLE`. Проверки качества, выполняемые во время сборки, охватывающие различные аспекты, включая полноту данных, совместимость между языками, качество перевода и арифметические операции.

| Колонка | Тип | Может быть NULL | Описание |
|---|---|---|---|
| check_name | VARCHAR | Нет |  |
| status | VARCHAR | Нет |  |
| details | VARCHAR | Да |  |

## `raw_pdf_page`

Тип: `BASE TABLE`. Содержит полный извлеченный текст для каждой страницы PDF-документа на английском и армянском языках, включая подписи к диаграммам и текст таблиц.

| Колонка | Тип | Может быть пустым? | Описание |
|---|---|---|---|
| file_id | VARCHAR | Нет |  |
| page_number | INTEGER | Нет |  |
| raw_text | VARCHAR | Нет |  |
| n_chars | INTEGER | Нет |  |
| n_links | INTEGER | Нет |  |

## `raw_xlsx_cell`

Тип: `BASE TABLE`. Содержит непустые исходные значения ячеек и формулы из полных экспортов файлов XLSX.

| Колонка | Тип | Может быть NULL | Описание |
|---|---|---|---|
| file_id | VARCHAR | False |  |
| sheet_index | INTEGER | False |  |
| row_num | INTEGER | False |  |
| col_num | INTEGER | False |  |
| cell_ref | VARCHAR | False |  |
| cell_type | VARCHAR | True |  |
| value_text | VARCHAR | True |  |
| value_number | DOUBLE | True |  |
| value_bool | BOOLEAN | True |  |
| formula | VARCHAR | True |  |

## `translation`

Тип: `BASE TABLE`. Постоянная база данных для хранения переводов. Машинные переводы используют локальную модель Translategemma из LM Studio; официальные английские метки CBA определяются в методе.

| Колонка | Тип | Может быть пустым | Описание |
|---|---|---|---|
| text_id | VARCHAR | Нет |  |
| hy | VARCHAR | Нет |  |
| en | VARCHAR | Да |  |
| ru | VARCHAR | Да |  |
| method | VARCHAR | Да |  |
| model | VARCHAR | Да |  |
| reviewed | BOOLEAN | Нет |  |

## `v_observation`

Тип: `VIEW`. Содержит все стандартные квартальные данные с многоязычными метками и описаниями.

| Колонка | Тип | Может быть NULL | Описание |
|---|---|---|---|
| observation_id | VARCHAR | Да |  |
| period_date | DATE | Да |  |
| period_year | INTEGER | Да |  |
| period_quarter | INTEGER | Да |  |
| calc_type_id | INTEGER | Да |  |
| calc_type_code | VARCHAR | Да |  |
| calc_type_hy | VARCHAR | Да |  |
| calc_type_en | VARCHAR | Да |  |
| calc_type_ru | VARCHAR | Да |  |
| series_id | VARCHAR | Да |  |
| series_kind | VARCHAR | Да |  |
| property_type | VARCHAR | Да |  |
| geography_code | VARCHAR | Да |  |
| label_hy | VARCHAR | Да |  |
| label_en | VARCHAR | Да |  |
| label_ru | VARCHAR | Да |  |
| unit_code | VARCHAR | Да |  |
| value | DOUBLE | Да |  |

## `v_observation_lineage`

Тип: `VIEW`. Аналитические наблюдения, расширенные до одной строки для каждой ячейки исходного файла на английском или армянском языке.

| Колонка | Тип | Может быть NULL | Описание |
|---|---|---|---|
| observation_id | VARCHAR | Да |  |
| period_date | DATE | Да |  |
| period_year | INTEGER | Да |  |
| period_quarter | INTEGER | Да |  |
| calc_type_id | INTEGER | Да |  |
| calc_type_code | VARCHAR | Да |  |
| calc_type_hy | VARCHAR | Да |  |
| calc_type_en | VARCHAR | Да |  |
| calc_type_ru | VARCHAR | Да |  |
| series_id | VARCHAR | Да |  |
| series_kind | VARCHAR | Да |  |
| property_type | VARCHAR | Да |  |
| geography_code | VARCHAR | Да |  |
| label_hy | VARCHAR | Да |  |
| label_en | VARCHAR | Да |  |
| label_ru | VARCHAR | Да |  |
| unit_code | VARCHAR | Да |  |
| value | DOUBLE | Да |  |
| file_id | VARCHAR | Да |  |
| sheet_index | INTEGER | Да |  |
| row_num | INTEGER | Да |  |
| col_num | INTEGER | Да |  |
| cell_ref | VARCHAR | Да |  |
| source_value | DOUBLE | Да |  |
| source_lang | VARCHAR | Да |  |
| source_url | VARCHAR | Да |  |
| source_path | VARCHAR | Да |  |
| source_sha256 | VARCHAR | Да |  |

## `v_series`

Тип: `VIEW`. Триязычный каталог серий с указанием единиц измерения, охвата и количества наблюдений.

| Колонка | Тип | Может быть NULL | Описание |
|---|---|---|---|
| series_id | VARCHAR | Да |  |
| series_kind | VARCHAR | Да |  |
| property_type | VARCHAR | Да |  |
| geography_code | VARCHAR | Да |  |
| unit_code | VARCHAR | Да |  |
| label_hy | VARCHAR | Да |  |
| label_en | VARCHAR | Да |  |
| label_ru | VARCHAR | Да |  |
| label_en_source | VARCHAR | Да |  |
| source_column | INTEGER | Да |  |
| unit_hy | VARCHAR | Да |  |
| unit_en | VARCHAR | Да |  |
| unit_ru | VARCHAR | Да |  |
| first_period | DATE | Да |  |
| last_period | DATE | Да |  |
| observation_count | BIGINT | Да |  |

## `v_sources`

Тип: `VIEW`. Полный список файлов с URL-адресами исходных страниц и количеством извлеченных объектов.

| Колонка | Тип | Может быть NULL | Описание |
|---|---|---|---|
| file_id | VARCHAR | Да |  |
| document_key | VARCHAR | Да |  |
| source_lang | VARCHAR | Да |  |
| file_kind | VARCHAR | Да |  |
| format | VARCHAR | Да |  |
| period_year | INTEGER | Да |  |
| period_quarter | INTEGER | Да |  |
| title | VARCHAR | Да |  |
| title_en | VARCHAR | Да |  |
| title_hy | VARCHAR | Да |  |
| title_ru | VARCHAR | Да |  |
| url | VARCHAR | Да |  |
| original_filename | VARCHAR | Да |  |
| size_bytes | BIGINT | Да |  |
| sha256 | VARCHAR | Да |  |
| downloaded_at | TIMESTAMP WITH TIME ZONE | Да |  |
| local_path | VARCHAR | Да |  |
| page_url | VARCHAR | Да |  |
| pdf_pages | BIGINT | Да |  |
| workbook_sheets | BIGINT | Да |  |
