# Տվյալների բառարան

Ստեղծվել է DuckDB կատալոգի մեկնաբանություններից, վերջնական տարբերակի ստեղծումից հետո։

## `dim_calc_type`

Տեսակ: `BASE TABLE`. CBA հաշվարկի ռեժիմներ. արժեք, եռամսյա համեմատում, տարեկան համեմատում, կուмуляտիվ տարեկան համեմատում և հիմնական ցուցիչ:

| Աջակողմ | Տեսակ | Nullable | Նկարագիր |
|---|---|---|---|
| calc_type_id | INTEGER | False |  |
| code | VARCHAR | False |  |
| name_hy | VARCHAR | False |  |
| name_en | VARCHAR | False |  |
| name_ru | VARCHAR | True |  |
| unit_code | VARCHAR | True |  |

## `dim_series`

Տեսակ: `BASE TABLE`. Երկուտասնութ լոգիկական ցուցիչներ, որոնք արդյունաբերության շուկաները ներկայացնում են։ Անգլերեն պիտակները CBA-ի պաշտոնական պիտակներն են, իսկ հայերեն պիտակները վերցված են հայերեն արտահանումում գտնվող համապատասխան սյունից։

| Սյան | Տեսակ | Nullable | Ամփոփություն |
|---|---|---|---|
| series_id | VARCHAR | False |  |
| series_kind | VARCHAR | False | price_index \| transaction_count \| transaction_value. |
| property_type | VARCHAR | False |  |
| geography_code | VARCHAR | False | AM \| YER \| YER_CENTER \| YER_EAST \| YER_NORTH \| YER_SOUTH \| YER_WEST \| OUTSIDE_YEREVAN. |
| unit_code | VARCHAR | True |  |
| label_hy | VARCHAR | False |  |
| label_en | VARCHAR | False |  |
| label_ru | VARCHAR | True |  |
| label_en_source | VARCHAR | False |  |
| source_column | INTEGER | False |  |

## `dim_unit`

Տեսակ: `BASE TABLE`. Բարձրացված միավորներ; արժեքները ավտոմատ կերպով չեն փոխվում.

| Աջամբ | Տեսակ | Nullable | Նկարագիր |
|---|---|---|---|
| unit_code | VARCHAR | False |  |
| name_hy | VARCHAR | False |  |
| name_en | VARCHAR | False |  |
| name_ru | VARCHAR | True |  |
| value_kind | VARCHAR | False |  |

## `meta_file`

Տեսակ: `BASE TABLE`. Ամեն մի հավաքված XLSX, JSON, XML և PDF ֆայլ, որը պարունակում է ծագման տեղեկություններ և SHA-256 ստուգչափ։

| Սյունակ | Տեսակ | Nullable | Նկարագրություն |
|---|---|---|---|
| file_id | VARCHAR | Անհամաձայն |  |
| document_key | VARCHAR | Անհամաձայն |  |
| source_lang | VARCHAR | Անհամաձայն |  |
| file_kind | VARCHAR | Անհամաձայն |  |
| format | VARCHAR | Անհամաձայն |  |
| period_year | INTEGER | Համաձայն |  |
| period_quarter | INTEGER | Համաձայն |  |
| title | VARCHAR | Համաձայն |  |
| title_en | VARCHAR | Համաձայն |  |
| title_hy | VARCHAR | Համաձայն |  |
| title_ru | VARCHAR | Համաձայն |  |
| url | VARCHAR | Անհամաձայն |  |
| original_filename | VARCHAR | Անհամաձայն |  |
| size_bytes | BIGINT | Համաձայն |  |
| sha256 | VARCHAR | Համաձայն |  |
| downloaded_at | TIMESTAMP WITH TIME ZONE | Համաձայն |  |
| local_path | VARCHAR | Անհամաձայն |  |

## `meta_language`

Տեսակ: `BASE TABLE`. Համախմբված տվագույքի լեզուները։ CBA-ի աղբյուրային էջերը անգլերեն և հայերեն են։

| Ամսաշար | Տեսակ | Nullable | Նկարագրություն |
|---|---|---|---|
| lang | VARCHAR | False |  |
| site_code | VARCHAR | True |  |
| name_en | VARCHAR | False |  |
| name_hy | VARCHAR | False |  |
| name_ru | VARCHAR | False |  |

## `meta_page`

Տեսակ: `BASE TABLE`. Արխիվացված CBA HTML էջեր։ `requested_url` դաշտը պահպանում է սկզբնականում տրված /2777 հասցեն, որը ժամանակ առ ժամանակ վերաբերվել է 404-ին արխիվացման պահին։

| Աջակողմ | Տեսակ | Nullable | Նկարագիր |
|---|---|---|---|
| `page_id` | VARCHAR | False |  |
| `lang` | VARCHAR | False |  |
| `page_kind` | VARCHAR | False |  |
| `section_id` | INTEGER | False |  |
| `url` | VARCHAR | False |  |
| `requested_url` | VARCHAR | False |  |
| `title` | VARCHAR | True |  |
| `title_en` | VARCHAR | True |  |
| `title_hy` | VARCHAR | True |  |
| `title_ru` | VARCHAR | True |  |
| `fetched_at` | TIMESTAMP WITH TIME ZONE | False |  |
| `sha256` | VARCHAR | False |  |
| `local_path` | VARCHAR | False |  |

## `meta_sheet`

Տեսակ: `BASE TABLE`. Ամփոփագիր, որը պարունակում է տվյալների ցանկը և վերլուծության արդյունքները ամեն մեկ լեզվի համար առանձին ստեղծված XLSX ֆայլերի համար:

| Աջամբ | Տեսակ | Nullable | Նկարագիր |
|---|---|---|---|
| file_id | VARCHAR | False |  |
| sheet_index | INTEGER | False |  |
| sheet_name | VARCHAR | False |  |
| calc_type_id | INTEGER | True |  |
| source_rows | INTEGER | False |  |
| source_columns | INTEGER | False |  |
| n_cells | INTEGER | False |  |
| numeric_cells | INTEGER | False |  |
| parsed_observations | INTEGER | False |  |
| parse_status | VARCHAR | False |  |

## `methodology_weight`

Տեսակ: `BASE TABLE`. 2025 թվականի RPPI-ի համախմբման քաշերը, որոնք տեղադրված են մեթոդաբանության PDF-ում պատկերված աղյուսակի 2-րդ էջում; Անբաժակ թվերը պահպանվում են 0-1 միջակայքում։

| Սյան | Տեսակ | Nullable | Նկարագիր |
|---|---|---|---|
| file_id | VARCHAR | Թույլատրված չէ |  |
| weight_year | INTEGER | Թույլատրված չէ |  |
| series_id | VARCHAR | Թույլատրված չէ |  |
| weight_fraction | DOUBLE | Թույլատրված չէ |  |
| source_page | INTEGER | Թույլատրված չէ |  |

## `observation`

Տեսակ. `BASE TABLE`. Բազային տախտակ, որն περιέχει ամենամսական դիտարկումներ՝ ստացված ամբողջական անգլերեն XLSX-ից, և որոնք հեռացվել են բազմալեզու տարբերակներում կրկնվող տվյալները:

| Տող | Տեսակ | Nullable | Անվանագիր |
|---|---|---|---|
| observation_id | VARCHAR | False |  |
| series_id | VARCHAR | False |  |
| calc_type_id | INTEGER | False |  |
| period_date | DATE | False |  |
| period_year | INTEGER | False |  |
| period_quarter | INTEGER | False |  |
| value | DOUBLE | False |  |

## `observation_source`

Տեսակ: `BASE TABLE`. Յուրաքանչյուր կանոնավոր դիտարկման համար երկու ուղղությամբ հղումներ՝ դեպի նրա անգլերեն և հայերեն XLSX-ֆայլերի բջջերը։

| Ամսաշար | Տեսակ | Nullable | Նկարագիր |
|---|---|---|---|
| observation_id | VARCHAR | Թույլատրված չէ |  |
| file_id | VARCHAR | Թույլատրված չէ |  |
| sheet_index | INTEGER | Թույլատրված չէ |  |
| row_num | INTEGER | Թույլատրված չէ |  |
| col_num | INTEGER | Թույլատրված չէ |  |
| cell_ref | VARCHAR | Թույլատրված չէ |  |
| source_value | DOUBLE | Թույլատրված չէ |  |

## `pdf_link`

Տեսակ. `BASE TABLE`. Բացային հղումներ, որոնք ներդրված են սկզբնական PDF էջերում:

| Ամենաշատրվող | Տեսակ | Nullable | Նկարագիր |
|---|---|---|---|
| file_id | VARCHAR | False |  |
| page_number | INTEGER | False |  |
| link_index | INTEGER | False |  |
| url | VARCHAR | False |  |
| rectangle | VARCHAR | True |  |

## `pdf_text_unit`

Տեսակ: `BASE TABLE`. Հայերեն վերագրված կարևոր տիտղթեր, արձանագրություններ, լեգենդներ և աղյուսակների բլոկներ, որոնք հավաքվել են PDF ֆայլերից և թարգմանվել են տեղական Translategemma-ի միջոցով։ Ամբողջական, չֆիլտրված տեքստը պահպանվում է `raw_pdf_page` սյունում։

| Սյուն | Տեսակ | Nullable | Բացատրություն |
|---|---|---|---|
| text_id | VARCHAR | False |  |
| file_id | VARCHAR | False |  |
| page_number | INTEGER | False |  |
| unit_index | INTEGER | False |  |
| unit_kind | VARCHAR | False |  |
| text_hy | VARCHAR | False |  |
| text_en | VARCHAR | True |  |
| text_ru | VARCHAR | True |  |
| translation_status | VARCHAR | False |  |

## `qc_summary`

Տեսակ: `BASE TABLE`. Ուրվագծման, լեզուների միջև փոխազդեցության, թարգմանության և թվային հաշվելիության որակի ստուգումներ կատարելիս օգտագործվող տեսակ։

| Ամսաշեն | Տեսակ | Nullable (կա՞ արժեք) | Նկարագրություն |
|---|---|---|---|
| check_name | VARCHAR | False (պարտադիր է արժեքը) |  |
| status | VARCHAR | False (պարտադիր է արժեքը) |  |
| details | VARCHAR | True (կա՞ արժեք) |  |

## `raw_pdf_page`

Տեսակ: `BASE TABLE`. Ամբողջական տեքստը ամեն էջի համար PDF ֆայլում, ինչպես անգլերեն, այնպես էլ հայերեն, ներառյալ գրաֆիկների լեյբելները և աղյուսակների տեքստը:

| Ամսաշար | Տեսակ | Nullable | Նկարագիր |
|---|---|---|---|
| file_id | VARCHAR | Հետևողական |  |
| page_number | INTEGER | Հետևողական |  |
| raw_text | VARCHAR | Հետևողական |  |
| n_chars | INTEGER | Հետևողական |  |
| n_links | INTEGER | Հետևողական |  |

## `raw_xlsx_cell`

Տեսակ: `BASE TABLE`. Ապահովում է ամբողջական XLSX ֆայլերից արտահանված բոլոր բջիջների անփոփոխ տվյալները և բանաձևերը, որոնք չեն պարունակում դատարկ բջիջներ։

| Ամսաշառայական | Տեսակ | Հնարավրություն է ստեղծել դատարկ արժեքներ | Բացատրություն |
|---|---|---|---|
| file_id | VARCHAR | Ոչ |  |
| sheet_index | INTEGER | Ոչ |  |
| row_num | INTEGER | Ոչ |  |
| col_num | INTEGER | Ոչ |  |
| cell_ref | VARCHAR | Ոչ |  |
| cell_type | VARCHAR | Այո |  |
| value_text | VARCHAR | Այո |  |
| value_number | DOUBLE | Այո |  |
| value_bool | BOOLEAN | Այո |  |
| formula | VARCHAR | Այո |  |

## `translation`

Տեսակ: `BASE TABLE`. Պահպանվող թարգմանության հիշողություն։ Մեքենայական թարգմանություններն օգտագործում են տեղական LM Studio Translategemma մոդելը, իսկ CBA-ի պաշտոնական անգլերեն լեյբելները նույնացվում են մեթոդի միջոցով։

| Ամսաշար | Տեսակ | Nullable | Նկարագիր |
|---|---|---|---|
| text_id | VARCHAR | False |  |
| hy | VARCHAR | False |  |
| en | VARCHAR | True |  |
| ru | VARCHAR | True |  |
| method | VARCHAR | True |  |
| model | VARCHAR | True |  |
| reviewed | BOOLEAN | False |  |

## `v_observation`

Տեսակ: `VIEW`. Այս տեսքը պարունակում է բոլոր կարևորագույն եռամսյա դիտարկումները, որոնք ունեն եռաշրջանային ցուցիչներ և հաշվարկման լեյբլներ:

| Ամփոփ | Տեսակ | Nullable | Բացատրություն |
|---|---|---|---|
| observation_id | VARCHAR | True |  |
| period_date | DATE | True |  |
| period_year | INTEGER | True |  |
| period_quarter | INTEGER | True |  |
| calc_type_id | INTEGER | True |  |
| calc_type_code | VARCHAR | True |  |
| calc_type_hy | VARCHAR | True |  |
| calc_type_en | VARCHAR | True |  |
| calc_type_ru | VARCHAR | True |  |
| series_id | VARCHAR | True |  |
| series_kind | VARCHAR | True |  |
| property_type | VARCHAR | True |  |
| geography_code | VARCHAR | True |  |
| label_hy | VARCHAR | True |  |
| label_en | VARCHAR | True |  |
| label_ru | VARCHAR | True |  |
| unit_code | VARCHAR | True |  |
| value | DOUBLE | True |  |

## `v_observation_lineage`

Տեսակ. `VIEW`. Անալիտիկ տվյալները ընդլայնված են մեկ շարքի վրա, յուրաքանչյուր անգլերեն/հայկական աղբյուրի բջջի համար:

| Սյանուն | Տեսակ | Nullable | Անվանում |
|---|---|---|---|
| observation_id | VARCHAR | True |  |
| period_date | DATE | True |  |
| period_year | INTEGER | True |  |
| period_quarter | INTEGER | True |  |
| calc_type_id | INTEGER | True |  |
| calc_type_code | VARCHAR | True |  |
| calc_type_hy | VARCHAR | True |  |
| calc_type_en | VARCHAR | True |  |
| calc_type_ru | VARCHAR | True |  |
| series_id | VARCHAR | True |  |
| series_kind | VARCHAR | True |  |
| property_type | VARCHAR | True |  |
| geography_code | VARCHAR | True |  |
| label_hy | VARCHAR | True |  |
| label_en | VARCHAR | True |  |
| label_ru | VARCHAR | True |  |
| unit_code | VARCHAR | True |  |
| value | DOUBLE | True |  |
| file_id | VARCHAR | True |  |
| sheet_index | INTEGER | True |  |
| row_num | INTEGER | True |  |
| col_num | INTEGER | True |  |
| cell_ref | VARCHAR | True |  |
| source_value | DOUBLE | True |  |
| source_lang | VARCHAR | True |  |
| source_url | VARCHAR | True |  |
| source_path | VARCHAR | True |  |
| source_sha256 | VARCHAR | True |  |

## `v_series`

Տեսակ: `VIEW`. Բազմալեզու շարքերի կատալոգ, որն περιλαμβάνει բնիկ միավորներ, ընդունված տարածաշրջանները և դիտարկումների քանակը։

| Սյունակ | Տեսակ | Nullable | Անվանում |
|---|---|---|---|
| series_id | VARCHAR | True |  |
| series_kind | VARCHAR | True |  |
| property_type | VARCHAR | True |  |
| geography_code | VARCHAR | True |  |
| unit_code | VARCHAR | True |  |
| label_hy | VARCHAR | True |  |
| label_en | VARCHAR | True |  |
| label_ru | VARCHAR | True |  |
| label_en_source | VARCHAR | True |  |
| source_column | INTEGER | True |  |
| unit_hy | VARCHAR | True |  |
| unit_en | VARCHAR | True |  |
| unit_ru | VARCHAR | True |  |
| first_period | DATE | True |  |
| last_period | DATE | True |  |
| observation_count | BIGINT | True |  |

## `v_sources`

Տեսակ: `VIEW`. Ֆայլերի ամբողջական ցանկ, որը պարունակում է սկզբնաղբյուրի էջերի URL-ները և արդյունաբերված օբյեկտների քանակը։

| Ամենաշեմ | Տեսակ | Nullable | Նկարագիր |
|---|---|---|---|
| file_id | VARCHAR | True |  |
| document_key | VARCHAR | True |  |
| source_lang | VARCHAR | True |  |
| file_kind | VARCHAR | True |  |
| format | VARCHAR | True |  |
| period_year | INTEGER | True |  |
| period_quarter | INTEGER | True |  |
| title | VARCHAR | True |  |
| title_en | VARCHAR | True |  |
| title_hy | VARCHAR | True |  |
| title_ru | VARCHAR | True |  |
| url | VARCHAR | True |  |
| original_filename | VARCHAR | True |  |
| size_bytes | BIGINT | True |  |
| sha256 | VARCHAR | True |  |
| downloaded_at | TIMESTAMP WITH TIME ZONE | True |  |
| local_path | VARCHAR | True |  |
| page_url | VARCHAR | True |  |
| pdf_pages | BIGINT | True |  |
| workbook_sheets | BIGINT | True |  |
