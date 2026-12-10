# Տվյալների բազայի կառուցվածք

Աշխատանքային ֆայլը `data/arm_cba_pricemon.duckdb`-ն է։ Կառուցումը ատոմար է՝ սխեման, վերլուծումն ու որակի ստուգումները կատարվում են `arm_cba_pricemon.building.duckdb`-ում, իսկ `ERROR` կարգավիճակը արգելում է առկա բազայի փոխարինումը։

## Դիտարկումներ

`price_observation`-ը պարունակում է մեկ տող `indicator_code`, `comparison_code`, `observation_date` համակցության համար։ `observation_id`-ն այս բնական բանալիներից ստացված դետերմինացված հեշ է։ `value`-ն անգլերեն JSON-ի լրիվ ճշգրտության ինդեքսն է, իսկ `period_year`, `period_month` դաշտերը հարմար են զտիչների համար։

| համեմատություն | տողեր | առաջին ամիս |
|---|---:|---|
| `previous_period` | 3 652 | 1993-01 |
| `same_period_previous_year` | 3 580 | 1994-01 |
| `december_previous_year` | 3 020 | 1993-01 |
| `same_period_previous_year_cumulative` | 3 007 | 1994-01 |

`v_price_observation`-ը ավելացնում է եռալեզու անվանումներ և `change_pct = value - 100`։ `value`-ն չի մասշտաբվում։ `v_latest_observation`-ը վերջին ամսաթիվը ընտրում է առանձին յուրաքանչյուր ցուցանիշի և համեմատության համար։ `v_annual_december`-ը ընտրում է դեկտեմբերի տարեկան արժեքները և չի հաշվարկում միջին տարեկան գնաճ։

## Տեղեկատուներ

- `dim_indicator`՝ 18 կայուն կոդ, աղբյուրի հերթականություն, ընտանիք, COICOP, հայերեն, պաշտոնական անգլերեն և TranslationGemma ռուսերեն անվանումներ,
- `dim_comparison`՝ չորս կոդ, ԿԲ հաշվարկի ID, բաժնի հերթականություն, ամսական ժամանակաշրջան, աճողական դրոշ և անվանումներ,
- `dim_unit`՝ `percent_index` միավոր՝ հրապարակված 100-ի մոտ ինդեքս, ոչ պահված տոկոսային փոփոխություն,
- `meta_language`՝ հայերեն, անգլերեն և ռուսերեն։ Ռուսերենը միացյալ բազայի լեզու է, այս բաժնի ԿԲ էջի լեզու չէ։

Պաշտոնական անգլերենը չի փոխարինվում մոդելային տարբերակով, և երկու մոդելային թարգմանություններն էլ մնում են `translation`-ում։

## Ծագում և բնօրինակ բջիջներ

`observation_source`-ը յուրաքանչյուր դիտարկման համար ունի վեց տող՝ ըստ լեզվի և ձևաչափի։ Այն պահում է բնօրինակ թիվը, JSON-ից տարբերությունը, բաժինն ու պիտակը, իսկ XLSX-ի համար նաև թերթը, տողը, սյունակը և `cell_ref`-ը։

`v_observation_lineage`-ը միացնում է դրանք բնական բանալիներին և `meta_file`-ին՝ ավելացնելով URL, տեղային ուղի և SHA-256։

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

`raw_xlsx_cell`-ը պահում է բոլոր ոչ դատարկ բջիջները, տիպերը, թվերը, տեքստերը, բանաձևերն ու կոորդինատները։ `meta_sheet`-ը ներառում է ութ թերթերի տողերի, բջիջների, թվերի, դիտարկումների և զրոյական լրացումների հաշվառում։ `meta_page`, `meta_file`, `v_sources`-ը կազմում են ծագման շերտը։

## Տեքստեր և թարգմանություններ

- `source_text`՝ կայուն ID, տեսակ, բանալի, հայերեն բնօրինակ և պաշտոնական անգլերեն,
- `translation`՝ TranslationGemma-ի անգլերեն/ռուսերեն արդյունքներ, պաշտոնական համատեքստ, եղանակ, մոդել, շաբլոնի տարբերակ և ստուգման դրոշ,
- `source_note`՝ եռալեզու աղբյուրի նշում և ԿԲ URL։

## Որակի օբյեկտներ

`qc_summary`-ը պարունակում է յուրաքանչյուր կառուցման ստուգումներ։ `qc_value_mismatch`-ը՝ ձևաչափերի `1e-8`-ից մեծ տարբերություններ, իսկ `qc_xlsx_placeholder_zero`-ը՝ դիտարկումներից բացառված տեխնիկական զրոները։ Ստուգումները գրված են `sql/qc.sql`-ում։

## Օրինակներ

```sql
SELECT coicop_code, indicator_hy, observation_date, change_pct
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

Բոլոր սյունակների տիպերը, տողերի քանակը և մեկնաբանությունները գտնվում են [տվյալների բառարանում](../data_dictionary.md)։
