import textwrap
from pathlib import Path

import nbformat

ROOT = Path(__file__).resolve().parents[1]

NARRATIVE = {
    "en": {
        "title": """# Armenia price statistics: SQL and visualization examples

This executable notebook uses `data/arm_cba_pricemon.duckdb` in read-only mode. It covers all 18 indicators, all four comparison bases, trilingual labels, six source representations, data-quality checks and value-level lineage. Saved tables and charts make it readable without execution; **Run → Run All Cells** reproduces every result.

See [sources](sources.md), [database](database.md), [data quality](data_quality.md) and the [data dictionary](../data_dictionary.md).""",
        "model": """## 1. Connection and data model

`price_observation` stores published index values around 100, not percentage changes. Analytical views add `change_pct = value - 100`; neither table rescales the source. Use `v_price_observation` for the complete series and `v_latest_observation` for the latest month of each indicator/comparison pair.""",
        "sources": """## 2. Complete source inventory

The collection contains English and Armenian HTML pages plus complete XLSX, JSON and XML exports. JSON supplies canonical full-precision values. `observation_source` links every canonical value to all six exports; `raw_xlsx_cell` preserves every non-empty workbook cell.""",
        "indicators": """## 3. Indicators and historical coverage

The 18 indicators comprise the headline CPI, two core-inflation measures, 12 COICOP consumer-basket divisions and food/non-food/services aggregates. Core inflation is available only for previous-period and year-ago comparisons; the COICOP divisions begin in 2017. The chart uses previous-period data to show these coverage differences.""",
        "latest": """## 4. Latest headline CPI under four comparison bases

The four bars answer different questions: change from the previous month, from the same month last year, from last December and cumulative average comparison with the corresponding period last year. They must not be summed or treated as interchangeable. Latest months can differ when a series has not yet been published.""",
        "history": """## 5. Long-run year-over-year CPI

The year-ago comparison starts in January 1994. Values are converted from index to percentage change only through the derived `change_pct` field. The early high-inflation years dominate the scale and explain why later examples focus on more recent periods.""",
        "annual": """## 6. December-over-December inflation

`v_annual_december` selects December year-over-year observations. This is a convenient annual inflation measure, but it is not the annual average. Missing future Decembers are absent rather than filled with zero.""",
        "seasonality": """## 7. Monthly seasonality heat map

Each cell is the headline CPI change from the previous month for 2017–2025. Positive values indicate monthly price growth; negative values indicate decline. The heat map reveals recurring calendar patterns without averaging away individual months.""",
        "core": """## 8. Headline and core inflation

The first chart compares headline CPI with both core measures since 2017. The second isolates the difference between the Exclusion and Adjustment and Exclusion methods. Small differences are preserved at source precision; no method is declared preferable by this database.""",
        "coicop": """## 9. COICOP consumer-basket divisions

The latest year-over-year bar chart compares all 12 divisions. The time-series chart then follows food, housing, health and transport. These groups start in 2017 and do not replace the longer food/non-food/services aggregates.""",
        "broad": """## 10. Food, non-food goods and services

The three broad aggregates provide a longer history back to 1993/1994. The example uses year-over-year values since 2010 to compare goods and services on a common base.""",
        "cumulative": """## 11. Previous December and cumulative year-ago indices

Previous-December indices compound monthly changes within the calendar year. The cumulative year-ago measure compares average prices for the elapsed year with the corresponding period of the previous year. January values coincide by construction; later months describe different concepts.""",
        "distribution": """## 12. Distribution and extreme monthly changes

The histogram covers monthly headline changes from 1995 onward, excluding the extraordinary 1993–1994 hyperinflation to keep the display informative. The second chart shows both the largest increases and decreases; the underlying table retains exact dates and values.""",
        "rolling": """## 13. Recompute year-over-year CPI from monthly indices

Twelve consecutive previous-month indices are multiplied as `100 × exp(sum(ln(value / 100)))` and compared with the published year-ago index. This is an independent arithmetic check, not a replacement for the official series. Differences can arise from precision, rounding and source calculation methods.""",
        "translations": """## 14. Trilingual translation memory

`translation.en` and `translation.ru` are outputs of the locally installed `translategemma-12b-it` in LM Studio. `en_official` preserves the English published by CBA and is preferred for `indicator_en`/`comparison_en`. Machine translations are explicitly marked as not human-reviewed; terminology overrides can be curated separately.""",
        "quality": """## 15. Quality checks and XLSX zero placeholders

XLSX fills unavailable cells with zero, while JSON/XML omit them. Those zeros are retained in `raw_xlsx_cell` and `qc_xlsx_placeholder_zero` but excluded from analytical observations. `qc_summary` checks six-way lineage, language equality, cross-format precision, month-end dates, worksheet accounting and translation coverage.""",
        "lineage": """## 16. Trace a value to all source files

This example takes the latest previous-period headline CPI observation and lists its JSON, XML and XLSX representations in both languages. XLSX rows include sheet names, cell coordinates, URLs, local paths and checksums, so a value can be verified directly in the original workbook.""",
        "custom": """## 17. Adapt the queries

The final parameterized example searches indicators in the notebook language. Change the search text, indicator code, comparison base or date range for your own analysis. Always inspect units and comparison bases, and use the lineage view before interpreting unusual values.

Run `make notebook` to execute all language versions or `make lab LANG=en` to open this notebook interactively.""",
    },
    "ru": {
        "title": """# Ценовая статистика Армении: SQL и визуализация

Эта выполняемая тетрадка использует `data/arm_cba_pricemon.duckdb` в режиме только чтения. Рассмотрены все 18 показателей, четыре базы сравнения, трёхъязычные названия, шесть представлений источников, проверки качества и происхождение значений. Сохранённые таблицы и графики доступны без запуска; **Run → Run All Cells** воспроизводит все результаты.

См. [источники](sources.md), [описание базы](database.md), [качество данных](data_quality.md) и [словарь данных](../data_dictionary.md).""",
        "model": """## 1. Подключение и модель данных

В `price_observation` хранятся опубликованные значения индексов около 100, а не процентные изменения. Представления добавляют `change_pct = value - 100`; исходное значение нигде не масштабируется. Используйте `v_price_observation` для полного ряда и `v_latest_observation` для последнего месяца каждой пары показатель/база сравнения.""",
        "sources": """## 2. Полный перечень источников

Коллекция включает английскую и армянскую HTML-страницы и полные выгрузки XLSX, JSON и XML. Канонические значения полной точности берутся из JSON. Таблица `observation_source` связывает каждое значение со всеми шестью выгрузками, а `raw_xlsx_cell` сохраняет каждую непустую ячейку книг.""",
        "indicators": """## 3. Показатели и временной охват

Восемнадцать показателей включают общий ИПЦ, два показателя базовой инфляции, 12 групп COICOP и укрупнённые категории продовольствия, непродовольственных товаров и услуг. Базовая инфляция доступна только для сравнений с предыдущим периодом и тем же периодом прошлого года; группы COICOP начинаются с 2017 года. График показывает охват по данным к предыдущему периоду.""",
        "latest": """## 4. Последний общий ИПЦ на четырёх базах сравнения

Четыре столбца отвечают на разные вопросы: изменение к прошлому месяцу, к тому же месяцу прошлого года, к прошлому декабрю и накопленное сравнение среднего уровня с соответствующим периодом прошлого года. Их нельзя складывать или считать взаимозаменяемыми. Последние месяцы могут различаться из-за календаря публикации.""",
        "history": """## 5. Длинный ряд годовой инфляции ИПЦ

Сравнение с тем же месяцем прошлого года начинается с января 1994 года. Преобразование индекса в процентное изменение выполняется только производным полем `change_pct`. Ранняя высокая инфляция определяет масштаб графика, поэтому последующие примеры чаще используют недавние периоды.""",
        "annual": """## 6. Инфляция декабрь к декабрю

Представление `v_annual_december` выбирает декабрьские значения годового сравнения. Это удобный показатель годовой инфляции, но не среднегодовая инфляция. Отсутствующие будущие декабрьские значения не заменяются нулями.""",
        "seasonality": """## 7. Тепловая карта месячной сезонности

Каждая ячейка — изменение общего ИПЦ к предыдущему месяцу за 2017–2025 годы. Положительные значения означают рост цен за месяц, отрицательные — снижение. Карта выявляет повторяющиеся календарные закономерности, не усредняя отдельные месяцы.""",
        "core": """## 8. Общая и базовая инфляция

Первый график сравнивает общий ИПЦ и оба показателя базовой инфляции с 2017 года. Второй показывает разницу между методами исключения и корректировки и только исключения. Небольшие различия сохраняются с точностью источника; база не объявляет один метод предпочтительным.""",
        "coicop": """## 9. Группы потребительской корзины COICOP

Столбцовая диаграмма сравнивает последние годовые изменения всех 12 групп. Затем график рядов показывает продовольствие, жилищные расходы, здравоохранение и транспорт. Эти группы доступны с 2017 года и не заменяют более длинные укрупнённые категории.""",
        "broad": """## 10. Продовольствие, непродовольственные товары и услуги

Три укрупнённые категории имеют длинную историю с 1993/1994 года. В примере используются годовые изменения с 2010 года для сопоставления товаров и услуг на единой базе.""",
        "cumulative": """## 11. Индексы к прошлому декабрю и нарастающие годовые индексы

Индексы к декабрю объединяют месячные изменения внутри календарного года. Нарастающий годовой показатель сравнивает средний уровень цен за истекшую часть года с тем же периодом прошлого года. В январе значения совпадают по построению, затем они описывают разные понятия.""",
        "distribution": """## 12. Распределение и экстремальные месячные изменения

Гистограмма охватывает месячные изменения общего ИПЦ с 1995 года; исключительная гиперинфляция 1993–1994 годов исключена, чтобы график оставался информативным. Второй график показывает самые сильные росты и снижения, а таблица сохраняет точные даты и значения.""",
        "rolling": """## 13. Пересчёт годового ИПЦ из месячных индексов

Двенадцать последовательных индексов к предыдущему месяцу перемножаются как `100 × exp(sum(ln(value / 100)))` и сравниваются с опубликованным годовым индексом. Это независимая арифметическая проверка, а не замена официального ряда. Расхождения возможны из-за точности, округления и методов расчёта источника.""",
        "translations": """## 14. Трёхъязычная память переводов

Поля `translation.en` и `translation.ru` получены локальной моделью `translategemma-12b-it` в LM Studio. Поле `en_official` сохраняет английский текст ЦБ и используется для `indicator_en` и `comparison_en`. Машинные переводы явно отмечены как не проверенные человеком; терминологические переопределения можно вести отдельно.""",
        "quality": """## 15. Проверки качества и нули-заполнители XLSX

В XLSX недоступные значения заполнены нулями, а JSON/XML их опускают. Такие нули сохранены в `raw_xlsx_cell` и `qc_xlsx_placeholder_zero`, но исключены из аналитических наблюдений. `qc_summary` проверяет шесть источников каждого значения, языковое равенство, точность форматов, концы месяцев, полноту листов и переводов.""",
        "lineage": """## 16. Прослеживание значения до исходных файлов

Пример берёт последнее наблюдение общего ИПЦ к предыдущему периоду и перечисляет его представления JSON, XML и XLSX на двух языках. Для XLSX указаны листы, координаты ячеек, URL, локальные пути и контрольные суммы, поэтому значение можно проверить непосредственно в исходной книге.""",
        "custom": """## 17. Как изменить запросы

Последний параметризованный пример ищет показатели на языке тетрадки. Измените поисковый текст, код показателя, базу сравнения или диапазон дат. Всегда проверяйте единицы и базы сравнения и используйте представление происхождения перед интерпретацией необычных значений.

Команда `make notebook` выполняет все языковые версии, а `make lab LANG=ru` открывает эту тетрадку интерактивно.""",
    },
    "hy": {
        "title": """# Հայաստանի գների վիճակագրություն․ SQL և պատկերացուցում

Այս կատարվող նոթբուքը օգտագործում է `data/arm_cba_pricemon.duckdb`-ը միայն ընթերցման ռեժիմով։ Այն ներառում է բոլոր 18 ցուցանիշները, համեմատության չորս հիմքերը, եռալեզու անվանումները, աղբյուրների վեց ներկայացումները, որակի ստուգումներն ու արժեքների ծագումը։ Պահված աղյուսակներն ու գծապատկերները հասանելի են առանց գործարկման, իսկ **Run → Run All Cells**-ը վերարտադրում է արդյունքները։

Տես՝ [աղբյուրներ](sources.md), [տվյալների բազա](database.md), [տվյալների որակ](data_quality.md) և [տվյալների բառարան](../data_dictionary.md)։""",
        "model": """## 1. Միացում և տվյալների մոդել

`price_observation`-ում պահվում են հրապարակված՝ 100-ի մոտ գտնվող ինդեքսները, ոչ թե տոկոսային փոփոխությունները։ Տեսքերն ավելացնում են `change_pct = value - 100` դաշտը, իսկ սկզբնական արժեքը չի մասշտաբվում։ Ամբողջ շարքի համար օգտագործեք `v_price_observation`, իսկ յուրաքանչյուր ցուցանիշի և համեմատության վերջին ամսվա համար՝ `v_latest_observation`։""",
        "sources": """## 2. Աղբյուրների ամբողջական ցանկ

Հավաքածուն ներառում է անգլերեն և հայերեն HTML էջեր ու ամբողջական XLSX, JSON և XML արտահանումներ։ Հիմնական լրիվ ճշգրտության արժեքները վերցվում են JSON-ից։ `observation_source`-ը կապում է յուրաքանչյուր արժեք բոլոր վեց արտահանումների հետ, իսկ `raw_xlsx_cell`-ը պահում է աշխատանքային գրքերի յուրաքանչյուր ոչ դատարկ բջիջ։""",
        "indicators": """## 3. Ցուցանիշներ և ժամանակային ընդգրկում

18 ցուցանիշները ներառում են ընդհանուր ՍԳԻ, բնականոն գնաճի երկու չափում, COICOP-ի 12 բաժիններ և պարենային/ոչ պարենային ապրանքների ու ծառայությունների ընդհանրացված խմբեր։ Բնականոն գնաճը հասանելի է միայն նախորդ ժամանակաշրջանի և նախորդ տարվա նույն ժամանակաշրջանի համեմատությամբ, իսկ COICOP բաժինները սկսվում են 2017 թվականից։ Գծապատկերը ցույց է տալիս ընդգրկումը նախորդ ժամանակաշրջանի տվյալներով։""",
        "latest": """## 4. Ընդհանուր ՍԳԻ-ի վերջին արժեքները չորս համեմատության հիմքերով

Չորս սյուները պատասխանում են տարբեր հարցերի՝ փոփոխություն նախորդ ամսվա, նախորդ տարվա նույն ամսվա, նախորդ դեկտեմբերի և նախորդ տարվա համապատասխան ժամանակաշրջանի հետ աճողական միջինի համեմատությամբ։ Դրանք չի կարելի գումարել կամ փոխարինող համարել։ Հրապարակման ժամանակացույցի պատճառով վերջին ամիսները կարող են տարբերվել։""",
        "history": """## 5. ՍԳԻ-ի տարեկան փոփոխության երկար շարք

Նախորդ տարվա նույն ամսվա համեմատությունը սկսվում է 1994 թվականի հունվարից։ Ինդեքսը տոկոսային փոփոխության վերածվում է միայն `change_pct` ածանցյալ դաշտով։ Վաղ բարձր գնաճը որոշում է գծապատկերի մասշտաբը, ուստի հաջորդ օրինակները հաճախ կենտրոնանում են վերջին ժամանակաշրջանների վրա։""",
        "annual": """## 6. Դեկտեմբեր-դեկտեմբեր գնաճ

`v_annual_december` տեսքը ընտրում է դեկտեմբերի տարեկան համեմատության արժեքները։ Սա հարմար տարեկան գնաճի չափում է, բայց ոչ միջին տարեկան գնաճ։ Բացակայող ապագա դեկտեմբերները զրոներով չեն լրացվում։""",
        "seasonality": """## 7. Ամսական սեզոնայնության ջերմային քարտեզ

Յուրաքանչյուր վանդակ 2017–2025 թվականների ընդհանուր ՍԳԻ-ի փոփոխությունն է նախորդ ամսվա նկատմամբ։ Դրական արժեքները գների ամսական աճ են, բացասականները՝ նվազում։ Քարտեզը բացահայտում է կրկնվող օրացուցային օրինաչափությունները՝ առանց առանձին ամիսները միջինացնելու։""",
        "core": """## 8. Ընդհանուր և բնականոն գնաճ

Առաջին գծապատկերը 2017 թվականից համեմատում է ընդհանուր ՍԳԻ-ն բնականոն գնաճի երկու չափումների հետ։ Երկրորդը ցույց է տալիս արտաքսման և ճշգրտման ու միայն արտաքսման եղանակների տարբերությունը։ Փոքր տարբերությունները պահվում են աղբյուրի ճշգրտությամբ, և բազան որևէ եղանակ նախընտրելի չի հայտարարում։""",
        "coicop": """## 9. COICOP սպառողական զամբյուղի բաժիններ

Վերջին տարեկան փոփոխությունների գծապատկերը համեմատում է բոլոր 12 բաժինները։ Ժամանակային շարքերի գծապատկերը հետևում է սննդամթերքի, բնակարանային ծառայությունների, առողջապահության և տրանսպորտի ցուցանիշներին։ Այս խմբերը սկսվում են 2017 թվականից և չեն փոխարինում ավելի երկար ընդհանրացված խմբերին։""",
        "broad": """## 10. Պարենային և ոչ պարենային ապրանքներ ու ծառայություններ

Ընդհանրացված երեք խմբերը երկար պատմություն ունեն՝ սկսած 1993/1994 թվականից։ Օրինակում 2010 թվականից օգտագործվում են տարեկան փոփոխությունները՝ ապրանքներն ու ծառայությունները ընդհանուր հիմքի վրա համեմատելու համար։""",
        "cumulative": """## 11. Նախորդ դեկտեմբերի և աճողական տարեկան ինդեքսներ

Նախորդ դեկտեմբերի ինդեքսները միավորում են օրացուցային տարվա ամսական փոփոխությունները։ Աճողական տարեկան չափումը համեմատում է տարվա անցած մասի միջին գները նախորդ տարվա համապատասխան ժամանակաշրջանի հետ։ Հունվարին արժեքները համընկնում են կառուցվածքով, իսկ հետագայում նկարագրում են տարբեր հասկացություններ։""",
        "distribution": """## 12. Ամսական փոփոխությունների բաշխում և ծայրահեղ արժեքներ

Հիստոգրամը ներառում է ընդհանուր ՍԳԻ-ի ամսական փոփոխությունները 1995 թվականից։ 1993–1994 թվականների արտառոց հիպերգնաճը բացառված է՝ պատկերը տեղեկատվական պահելու համար։ Երկրորդ գծապատկերը ցույց է տալիս խոշորագույն աճերն ու նվազումները, իսկ աղյուսակը պահում է ճշգրիտ ամսաթվերն ու արժեքները։""",
        "rolling": """## 13. Տարեկան ՍԳԻ-ի վերահաշվարկ ամսական ինդեքսներից

Նախորդ ամսվա տասներկու հաջորդական ինդեքսներ բազմապատկվում են `100 × exp(sum(ln(value / 100)))` բանաձևով և համեմատվում հրապարակված տարեկան ինդեքսի հետ։ Սա անկախ թվաբանական ստուգում է, ոչ պաշտոնական շարքի փոխարինում։ Տարբերությունները կարող են պայմանավորված լինել ճշգրտությամբ, կլորացմամբ և աղբյուրի հաշվարկման եղանակներով։""",
        "translations": """## 14. Եռալեզու թարգմանական հիշողություն

`translation.en` և `translation.ru` դաշտերը ստացված են LM Studio-ում տեղակայված `translategemma-12b-it` մոդելով։ `en_official`-ը պահում է ԿԲ-ի հրապարակած անգլերեն տեքստը և օգտագործվում է `indicator_en` ու `comparison_en` դաշտերի համար։ Մեքենական թարգմանությունները նշված են որպես մարդու կողմից չստուգված, իսկ տերմինների փոփոխությունները կարող են պահվել առանձին։""",
        "quality": """## 15. Որակի ստուգումներ և XLSX-ի զրոյական լրացումներ

XLSX-ը անհասանելի բջիջները լրացնում է զրոներով, մինչդեռ JSON/XML-ը դրանք բաց են թողնում։ Այս զրոները պահվում են `raw_xlsx_cell` և `qc_xlsx_placeholder_zero` աղյուսակներում, բայց բացառված են վերլուծական դիտարկումներից։ `qc_summary`-ը ստուգում է վեց աղբյուրների կապը, լեզվային հավասարությունը, ձևաչափերի ճշգրտությունը, ամսվա վերջի ամսաթվերը, թերթերի հաշվառումն ու թարգմանությունների ընդգրկումը։""",
        "lineage": """## 16. Արժեքի հետագծում դեպի սկզբնական ֆայլեր

Օրինակը վերցնում է ընդհանուր ՍԳԻ-ի նախորդ ժամանակաշրջանի վերջին դիտարկումը և թվարկում դրա JSON, XML և XLSX ներկայացումները երկու լեզուներով։ XLSX-ի տողերը ներառում են թերթերի անուններ, բջիջների կոորդինատներ, URL-ներ, տեղային ուղիներ և ստուգիչ գումարներ, ուստի արժեքը կարելի է ստուգել բնօրինակ գրքում։""",
        "custom": """## 17. Հարցումների փոփոխություն

Վերջին պարամետրավորված օրինակը փնտրում է ցուցանիշներ նոթբուքի լեզվով։ Փոխեք փնտրվող տեքստը, ցուցանիշի կոդը, համեմատության հիմքը կամ ամսաթվերի միջակայքը։ Միշտ ստուգեք միավորներն ու համեմատության հիմքերը և անսովոր արժեքները մեկնաբանելուց առաջ օգտագործեք ծագման տեսքը։

Բոլոր լեզվային տարբերակները կատարելու համար գործարկեք `make notebook`, իսկ այս նոթբուքը ինտերակտիվ բացելու համար՝ `make lab LANG=hy`։""",
    },
}

PLOT = {
    "en": {"coverage": "Indicator coverage: previous-period comparison", "latest": "Latest headline CPI under four bases",
           "history": "Headline CPI, same month previous year", "annual": "December-over-December headline CPI",
           "seasonal": "Monthly headline CPI changes, 2017–2025", "core": "Headline and core inflation since 2017",
           "core_diff": "Core-method difference", "coicop": "Latest COICOP year-over-year changes",
           "coicop_history": "Selected COICOP divisions since 2017", "broad": "Food, non-food goods and services",
           "cumulative": "Previous December vs cumulative year-ago CPI", "histogram": "Monthly CPI changes since 1995",
           "extremes": "Largest monthly CPI increases and decreases since 1995", "rolling": "Recomputed minus published year-over-year CPI",
           "placeholders": "XLSX zero placeholders by indicator", "date": "Date", "year": "Year", "month": "Month",
           "change": "Change, %", "difference": "Percentage points", "frequency": "Months", "observations": "Placeholder cells",
           "cpi": "Headline CPI", "core_adjusted": "Core: exclusion and adjustment", "core_exclusion": "Core: exclusion",
           "food": "Food", "nonfood": "Non-food goods", "services": "Services", "housing": "Housing and utilities",
           "health": "Health", "transport": "Transport", "previous_december": "Previous December", "cumulative_label": "Cumulative year-ago",
           "search": "food"},
    "ru": {"coverage": "Охват показателей: сравнение с предыдущим периодом", "latest": "Последний общий ИПЦ на четырёх базах",
           "history": "Общий ИПЦ к тому же месяцу прошлого года", "annual": "Общий ИПЦ декабрь к декабрю",
           "seasonal": "Месячные изменения общего ИПЦ, 2017–2025", "core": "Общая и базовая инфляция с 2017 года",
           "core_diff": "Разница методов базовой инфляции", "coicop": "Последние годовые изменения по группам COICOP",
           "coicop_history": "Отдельные группы COICOP с 2017 года", "broad": "Продовольствие, непродовольственные товары и услуги",
           "cumulative": "ИПЦ к прошлому декабрю и нарастающий годовой", "histogram": "Месячные изменения ИПЦ с 1995 года",
           "extremes": "Крупнейшие месячные росты и снижения ИПЦ с 1995 года", "rolling": "Пересчитанный минус опубликованный годовой ИПЦ",
           "placeholders": "Нули-заполнители XLSX по показателям", "date": "Дата", "year": "Год", "month": "Месяц",
           "change": "Изменение, %", "difference": "Процентные пункты", "frequency": "Месяцы", "observations": "Ячейки-заполнители",
           "cpi": "Общий ИПЦ", "core_adjusted": "Базовая: исключение и корректировка", "core_exclusion": "Базовая: исключение",
           "food": "Продовольствие", "nonfood": "Непродовольственные товары", "services": "Услуги", "housing": "Жильё и коммунальные услуги",
           "health": "Здравоохранение", "transport": "Транспорт", "previous_december": "К прошлому декабрю", "cumulative_label": "Нарастающий годовой",
           "search": "продукт"},
    "hy": {"coverage": "Ցուցանիշների ընդգրկում՝ նախորդ ժամանակաշրջանի համեմատ", "latest": "Ընդհանուր ՍԳԻ-ի վերջին արժեքները չորս հիմքերով",
           "history": "Ընդհանուր ՍԳԻ՝ նախորդ տարվա նույն ամսվա նկատմամբ", "annual": "Ընդհանուր ՍԳԻ՝ դեկտեմբեր-դեկտեմբեր",
           "seasonal": "Ընդհանուր ՍԳԻ-ի ամսական փոփոխություններ, 2017–2025", "core": "Ընդհանուր և բնականոն գնաճ 2017 թվականից",
           "core_diff": "Բնականոն գնաճի եղանակների տարբերություն", "coicop": "COICOP բաժինների վերջին տարեկան փոփոխություններ",
           "coicop_history": "COICOP-ի ընտրված բաժիններ 2017 թվականից", "broad": "Պարենային, ոչ պարենային ապրանքներ և ծառայություններ",
           "cumulative": "ՍԳԻ նախորդ դեկտեմբերի և աճողական տարեկան հիմքերով", "histogram": "ՍԳԻ-ի ամսական փոփոխություններ 1995 թվականից",
           "extremes": "ՍԳԻ-ի խոշորագույն ամսական աճեր և նվազումներ 1995 թվականից", "rolling": "Վերահաշվարկված և հրապարակված տարեկան ՍԳԻ-ի տարբերություն",
           "placeholders": "XLSX-ի զրոյական լրացումներ ըստ ցուցանիշի", "date": "Ամսաթիվ", "year": "Տարի", "month": "Ամիս",
           "change": "Փոփոխություն, %", "difference": "Տոկոսային կետ", "frequency": "Ամիսներ", "observations": "Լրացնող բջիջներ",
           "cpi": "Ընդհանուր ՍԳԻ", "core_adjusted": "Բնականոն՝ արտաքսում և ճշգրտում", "core_exclusion": "Բնականոն՝ արտաքսում",
           "food": "Պարենային ապրանքներ", "nonfood": "Ոչ պարենային ապրանքներ", "services": "Ծառայություններ", "housing": "Բնակարան և կոմունալ ծառայություններ",
           "health": "Առողջապահություն", "transport": "Տրանսպորտ", "previous_december": "Նախորդ դեկտեմբեր", "cumulative_label": "Աճողական տարեկան",
           "search": "սննդ"},
}


def code(value: str) -> str:
    return textwrap.dedent(value).strip()


def build_notebook(lang: str):
    text = NARRATIVE[lang]
    notebook = nbformat.v4.new_notebook()
    notebook.metadata.update({"kernelspec": {"name": "python3", "display_name": "Python 3 (ipykernel)", "language": "python"},
                              "language_info": {"name": "python"}})
    cells = notebook.cells

    def markdown(key):
        cells.append(nbformat.v4.new_markdown_cell(text[key]))

    def add(source):
        cells.append(nbformat.v4.new_code_cell(code(source)))

    markdown("title")
    markdown("model")
    add(f"""
        from pathlib import Path
        import textwrap

        import duckdb
        import matplotlib.pyplot as plt
        import pandas as pd

        ROOT = next((path for path in (Path.cwd(), *Path.cwd().parents) if (path / "pyproject.toml").exists()), None)
        if ROOT is None:
            raise RuntimeError("Repository root was not found")
        DB_PATH = ROOT / "data" / "arm_cba_pricemon.duckdb"
        if not DB_PATH.exists():
            raise FileNotFoundError("Run the build command from the repository root first")
        con = duckdb.connect(str(DB_PATH), read_only=True)

        def query(sql, params=None):
            return con.execute(sql, params or []).df()

        PLOT = {PLOT[lang]!r}
        plt.rcParams.update({{"figure.figsize": (11, 5), "axes.grid": True, "grid.alpha": 0.25,
                             "font.family": "DejaVu Sans"}})
        pd.set_option("display.max_colwidth", 120)
    """)

    markdown("sources")
    add("""
        sources = query('''
            SELECT file_id, lang, ext, size_bytes, n_sheets, n_cells, url
            FROM v_sources ORDER BY lang, ext
        ''')
        objects = query('''
            SELECT 'price_observation' AS object, count(*) AS rows FROM price_observation
            UNION ALL SELECT 'observation_source', count(*) FROM observation_source
            UNION ALL SELECT 'raw_xlsx_cell', count(*) FROM raw_xlsx_cell
            UNION ALL SELECT 'translation', count(*) FROM translation
            UNION ALL SELECT 'qc_xlsx_placeholder_zero', count(*) FROM qc_xlsx_placeholder_zero
        ''')
        display(sources)
        display(objects)
    """)

    markdown("indicators")
    add(f"""
        indicators = query('''
            SELECT indicator_code, family, coicop_code, label_hy AS indicator_hy,
                   label_en AS indicator_en, label_ru AS indicator_ru
            FROM dim_indicator ORDER BY source_order
        ''')
        coverage = query('''
            SELECT indicator_code, indicator_{lang} AS indicator, min(observation_date) AS first_month,
                   max(observation_date) AS last_month, count(*) AS months
            FROM v_price_observation
            WHERE comparison_code = 'previous_period'
            GROUP BY indicator_code, indicator_{lang}
            ORDER BY min(observation_date), indicator_code
        ''')
        display(indicators)
        display(coverage)
        chart = coverage.iloc[::-1].reset_index(drop=True)
        fig, ax = plt.subplots(figsize=(13, 11))
        for index, row in chart.iterrows():
            ax.hlines(index, row["first_month"], row["last_month"], linewidth=4)
        ax.set_yticks(range(len(chart)), [textwrap.fill(value, 42) for value in chart["indicator"]])
        ax.set_title(PLOT["coverage"])
        ax.set_xlabel(PLOT["date"])
        fig.tight_layout()
        plt.show()
    """)

    markdown("latest")
    add(f"""
        latest = query('''
            SELECT comparison_code, comparison_{lang} AS comparison, observation_date, value, change_pct, unit_{lang} AS unit
            FROM v_latest_observation
            WHERE indicator_code = 'cpi'
            ORDER BY calc_type_id
        ''')
        display(latest)
        fig, ax = plt.subplots()
        labels = [textwrap.fill(value, 28) for value in latest["comparison"]]
        ax.bar(labels, latest["change_pct"], color=["#315c8c", "#4d8abc", "#78a6c8", "#a4bfd4"])
        ax.axhline(0, color="black", linewidth=0.8)
        ax.set_title(PLOT["latest"])
        ax.set_ylabel(PLOT["change"])
        ax.tick_params(axis="x", labelsize=8)
        fig.tight_layout()
        plt.show()
    """)

    markdown("history")
    add("""
        history = query('''
            SELECT observation_date, value, change_pct
            FROM v_price_observation
            WHERE indicator_code = 'cpi' AND comparison_code = 'same_period_previous_year'
            ORDER BY observation_date
        ''')
        display(history.tail(12))
        fig, ax = plt.subplots()
        ax.plot(history["observation_date"], history["change_pct"], color="#315c8c", linewidth=1.2)
        ax.axhline(0, color="black", linewidth=0.8)
        ax.set_title(PLOT["history"])
        ax.set_xlabel(PLOT["date"])
        ax.set_ylabel(PLOT["change"])
        fig.tight_layout()
        plt.show()
    """)

    markdown("annual")
    add("""
        annual = query('''
            SELECT period_year, observation_date, value, change_pct
            FROM v_annual_december WHERE indicator_code = 'cpi' ORDER BY period_year
        ''')
        display(annual.tail(15))
        fig, ax = plt.subplots(figsize=(12, 5))
        colors = ["#b24b4b" if value < 0 else "#315c8c" for value in annual["change_pct"]]
        ax.bar(annual["period_year"], annual["change_pct"], color=colors)
        ax.axhline(0, color="black", linewidth=0.8)
        ax.set_title(PLOT["annual"])
        ax.set_xlabel(PLOT["year"])
        ax.set_ylabel(PLOT["change"])
        ax.tick_params(axis="x", rotation=60)
        fig.tight_layout()
        plt.show()
    """)

    markdown("seasonality")
    add("""
        monthly = query('''
            SELECT period_year, period_month, change_pct
            FROM v_price_observation
            WHERE indicator_code = 'cpi' AND comparison_code = 'previous_period'
              AND period_year BETWEEN 2017 AND 2025
            ORDER BY period_year, period_month
        ''')
        seasonal = monthly.pivot(index="period_year", columns="period_month", values="change_pct")
        display(seasonal.round(2))
        limit = max(abs(seasonal.min().min()), abs(seasonal.max().max()))
        fig, ax = plt.subplots(figsize=(12, 6))
        image = ax.imshow(seasonal, aspect="auto", cmap="RdYlGn_r", vmin=-limit, vmax=limit)
        ax.set_xticks(range(12), range(1, 13))
        ax.set_yticks(range(len(seasonal.index)), seasonal.index)
        ax.set_title(PLOT["seasonal"])
        ax.set_xlabel(PLOT["month"])
        ax.set_ylabel(PLOT["year"])
        fig.colorbar(image, ax=ax, label=PLOT["change"])
        fig.tight_layout()
        plt.show()
    """)

    markdown("core")
    add("""
        core = query('''
            SELECT observation_date, indicator_code, change_pct
            FROM v_price_observation
            WHERE indicator_code IN ('cpi', 'core_adjusted', 'core_exclusion')
              AND comparison_code = 'same_period_previous_year'
              AND observation_date >= DATE '2017-01-01'
            ORDER BY observation_date, indicator_code
        ''')
        core_wide = core.pivot(index="observation_date", columns="indicator_code", values="change_pct")
        display(core_wide.tail(12).round(3))
        fig, ax = plt.subplots()
        for column in ("cpi", "core_adjusted", "core_exclusion"):
            ax.plot(core_wide.index, core_wide[column], label=PLOT[column], linewidth=1.3)
        ax.axhline(0, color="black", linewidth=0.8)
        ax.set_title(PLOT["core"])
        ax.set_xlabel(PLOT["date"])
        ax.set_ylabel(PLOT["change"])
        ax.legend()
        fig.tight_layout()
        plt.show()
        core_difference = core_wide[["core_adjusted", "core_exclusion"]].copy()
        core_difference["difference"] = core_difference["core_adjusted"] - core_difference["core_exclusion"]
        display(core_difference.tail(12).round(4))
        fig, ax = plt.subplots()
        ax.plot(core_difference.index, core_difference["difference"], color="#76528b")
        ax.axhline(0, color="black", linewidth=0.8)
        ax.set_title(PLOT["core_diff"])
        ax.set_xlabel(PLOT["date"])
        ax.set_ylabel(PLOT["difference"])
        fig.tight_layout()
        plt.show()
    """)

    markdown("coicop")
    add(f"""
        coicop_latest = query('''
            SELECT coicop_code, indicator_{lang} AS indicator, observation_date, value, change_pct
            FROM v_latest_observation
            WHERE family = 'coicop' AND comparison_code = 'same_period_previous_year'
            ORDER BY coicop_code
        ''')
        display(coicop_latest)
        chart = coicop_latest.sort_values("change_pct")
        fig, ax = plt.subplots(figsize=(13, 9))
        ax.barh([textwrap.fill(value, 42) for value in chart["indicator"]], chart["change_pct"], color="#4d8abc")
        ax.axvline(0, color="black", linewidth=0.8)
        ax.set_title(PLOT["coicop"])
        ax.set_xlabel(PLOT["change"])
        fig.tight_layout()
        plt.show()
        selected = query('''
            SELECT observation_date, indicator_code, change_pct
            FROM v_price_observation
            WHERE indicator_code IN ('coicop_01', 'coicop_04', 'coicop_06', 'coicop_07')
              AND comparison_code = 'same_period_previous_year'
            ORDER BY observation_date
        ''')
        selected_wide = selected.pivot(index="observation_date", columns="indicator_code", values="change_pct")
        fig, ax = plt.subplots()
        for column, name in (("coicop_01", "food"), ("coicop_04", "housing"),
                             ("coicop_06", "health"), ("coicop_07", "transport")):
            ax.plot(selected_wide.index, selected_wide[column], label=PLOT[name], linewidth=1.2)
        ax.axhline(0, color="black", linewidth=0.8)
        ax.set_title(PLOT["coicop_history"])
        ax.set_xlabel(PLOT["date"])
        ax.set_ylabel(PLOT["change"])
        ax.legend()
        fig.tight_layout()
        plt.show()
    """)

    markdown("broad")
    add("""
        broad = query('''
            SELECT observation_date, indicator_code, change_pct
            FROM v_price_observation
            WHERE indicator_code IN ('food_goods', 'non_food_goods', 'services')
              AND comparison_code = 'same_period_previous_year'
              AND observation_date >= DATE '2010-01-01'
            ORDER BY observation_date
        ''')
        broad_wide = broad.pivot(index="observation_date", columns="indicator_code", values="change_pct")
        display(broad_wide.tail(12).round(2))
        fig, ax = plt.subplots()
        for column, name in (("food_goods", "food"), ("non_food_goods", "nonfood"), ("services", "services")):
            ax.plot(broad_wide.index, broad_wide[column], label=PLOT[name], linewidth=1.2)
        ax.axhline(0, color="black", linewidth=0.8)
        ax.set_title(PLOT["broad"])
        ax.set_xlabel(PLOT["date"])
        ax.set_ylabel(PLOT["change"])
        ax.legend()
        fig.tight_layout()
        plt.show()
    """)

    markdown("cumulative")
    add("""
        cumulative = query('''
            SELECT observation_date, comparison_code, value, change_pct
            FROM v_price_observation
            WHERE indicator_code = 'cpi'
              AND comparison_code IN ('december_previous_year', 'same_period_previous_year_cumulative')
              AND period_year = (SELECT max(period_year) FROM price_observation
                                 WHERE indicator_code = 'cpi' AND comparison_code = 'december_previous_year')
            ORDER BY observation_date, comparison_code
        ''')
        display(cumulative)
        cumulative_wide = cumulative.pivot(index="observation_date", columns="comparison_code", values="change_pct")
        fig, ax = plt.subplots()
        ax.plot(cumulative_wide.index, cumulative_wide["december_previous_year"], marker="o", label=PLOT["previous_december"])
        ax.plot(cumulative_wide.index, cumulative_wide["same_period_previous_year_cumulative"], marker="o", label=PLOT["cumulative_label"])
        ax.axhline(0, color="black", linewidth=0.8)
        ax.set_title(PLOT["cumulative"])
        ax.set_xlabel(PLOT["date"])
        ax.set_ylabel(PLOT["change"])
        ax.legend()
        fig.tight_layout()
        plt.show()
    """)

    markdown("distribution")
    add("""
        distribution = query('''
            SELECT observation_date, change_pct
            FROM v_price_observation
            WHERE indicator_code = 'cpi' AND comparison_code = 'previous_period'
              AND period_year >= 1995
            ORDER BY observation_date
        ''')
        display(distribution["change_pct"].describe().to_frame())
        fig, ax = plt.subplots()
        ax.hist(distribution["change_pct"], bins=45, color="#4d8abc", edgecolor="white")
        ax.set_title(PLOT["histogram"])
        ax.set_xlabel(PLOT["change"])
        ax.set_ylabel(PLOT["frequency"])
        fig.tight_layout()
        plt.show()
        extremes = query('''
            WITH ranked AS (
                SELECT observation_date, change_pct,
                       row_number() OVER (ORDER BY change_pct DESC) AS highest,
                       row_number() OVER (ORDER BY change_pct) AS lowest
                FROM v_price_observation
                WHERE indicator_code = 'cpi' AND comparison_code = 'previous_period' AND period_year >= 1995
            )
            SELECT observation_date, change_pct FROM ranked WHERE highest <= 6 OR lowest <= 6
            ORDER BY change_pct DESC
        ''')
        display(extremes)
        chart = extremes.sort_values("change_pct")
        labels = chart["observation_date"].astype(str)
        colors = ["#b24b4b" if value < 0 else "#315c8c" for value in chart["change_pct"]]
        fig, ax = plt.subplots(figsize=(10, 7))
        ax.barh(labels, chart["change_pct"], color=colors)
        ax.axvline(0, color="black", linewidth=0.8)
        ax.set_title(PLOT["extremes"])
        ax.set_xlabel(PLOT["change"])
        fig.tight_layout()
        plt.show()
    """)

    markdown("rolling")
    add("""
        rolling = query('''
            WITH monthly AS (
                SELECT observation_date, value FROM price_observation
                WHERE indicator_code = 'cpi' AND comparison_code = 'previous_period'
            ), compounded AS (
                SELECT observation_date,
                       100 * exp(sum(ln(value / 100)) OVER (
                           ORDER BY observation_date ROWS BETWEEN 11 PRECEDING AND CURRENT ROW
                       )) AS calculated
                FROM monthly
            )
            SELECT c.observation_date, y.value AS published_index, c.calculated AS calculated_index,
                   c.calculated - y.value AS difference
            FROM compounded c
            JOIN price_observation y ON y.observation_date = c.observation_date
              AND y.indicator_code = 'cpi' AND y.comparison_code = 'same_period_previous_year'
            WHERE c.observation_date >= DATE '1995-01-01'
            ORDER BY c.observation_date
        ''')
        rolling_display = rolling.tail(12).copy()
        numeric_columns = ["published_index", "calculated_index", "difference"]
        rolling_display[numeric_columns] = rolling_display[numeric_columns].round(6)
        display(rolling_display)
        fig, ax = plt.subplots()
        ax.plot(rolling["observation_date"], rolling["difference"], linewidth=1, color="#76528b")
        ax.axhline(0, color="black", linewidth=0.8)
        ax.set_title(PLOT["rolling"])
        ax.set_xlabel(PLOT["date"])
        ax.set_ylabel(PLOT["difference"])
        fig.tight_layout()
        plt.show()
    """)

    markdown("translations")
    add("""
        translations = query('''
            SELECT s.text_type, s.source_key, t.hy, t.en_official, t.en AS translategemma_en,
                   t.ru AS translategemma_ru, t.model, t.reviewed
            FROM source_text s JOIN translation t USING (text_id)
            WHERE s.text_type IN ('indicator', 'comparison')
            ORDER BY s.text_type, s.source_key
        ''')
        translations
    """)

    markdown("quality")
    add(f"""
        quality = query("SELECT * FROM qc_summary ORDER BY check_name")
        display(quality)
        placeholders = query('''
            SELECT p.indicator_code, i.label_{lang} AS indicator, count(*) AS cells
            FROM qc_xlsx_placeholder_zero p
            JOIN dim_indicator i USING (indicator_code)
            GROUP BY p.indicator_code, i.label_{lang}
            ORDER BY cells
        ''')
        display(placeholders)
        fig, ax = plt.subplots(figsize=(13, 11))
        ax.barh([textwrap.fill(value, 42) for value in placeholders["indicator"]], placeholders["cells"], color="#a4bfd4")
        ax.set_title(PLOT["placeholders"])
        ax.set_xlabel(PLOT["observations"])
        fig.tight_layout()
        plt.show()
        precision = query('''
            SELECT lang, ext, count(*) AS values, max(abs(value_difference)) AS max_abs_difference
            FROM observation_source GROUP BY lang, ext ORDER BY lang, ext
        ''')
        precision
    """)

    markdown("lineage")
    add("""
        sample = query('''
            SELECT observation_id, observation_date, value, change_pct
            FROM v_latest_observation
            WHERE indicator_code = 'cpi' AND comparison_code = 'previous_period'
        ''')
        observation_id = sample.iloc[0]["observation_id"]
        display(sample)
        lineage = query('''
            SELECT lang, ext, file_id, source_value, value_difference, sheet_index,
                   cell_ref, url, local_path, sha256
            FROM v_observation_lineage WHERE observation_id = ? ORDER BY lang, ext
        ''', [observation_id])
        display(lineage)
        raw_cells = query('''
            SELECT l.lang, l.file_id, l.source_section, l.cell_ref,
                   c.value_number, c.value_text, l.url
            FROM v_observation_lineage l
            JOIN raw_xlsx_cell c ON c.file_id = l.file_id AND c.sheet_index = l.sheet_index
              AND c.row_num = l.row_num AND c.col_num = l.col_num
            WHERE l.observation_id = ? AND l.ext = 'xlsx'
            ORDER BY l.lang
        ''', [observation_id])
        raw_cells
    """)

    markdown("custom")
    add(f"""
        search_term = PLOT["search"]
        search_results = query('''
            SELECT indicator_code, family, indicator_{lang} AS indicator, comparison_code,
                   observation_date, value, change_pct, unit_{lang} AS unit
            FROM v_latest_observation
            WHERE lower(indicator_{lang}) LIKE '%' || lower(?) || '%'
            ORDER BY indicator_code, comparison_code
        ''', [search_term])
        display(search_results)
        con.close()
        print("Connection closed.")
    """)
    return notebook


def main() -> None:
    for lang in ("en", "hy", "ru"):
        path = ROOT / "docs" / lang / "examples.ipynb"
        path.parent.mkdir(parents=True, exist_ok=True)
        nbformat.write(build_notebook(lang), path)
        print(path)


if __name__ == "__main__":
    main()
