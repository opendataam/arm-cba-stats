# Սպասարկում և վերարտադրելիություն

## Միջավայր

Պահանջվում է Python 3.10+։ Հիմնական կախվածություններն են DuckDB, lxml, requests։ Նոթբուքերի համար տեղադրվում են JupyterLab, pandas, matplotlib, nbclient, nbformat, ipykernel, մշակման համար՝ Ruff։

```bash
make install
```

Առանց `make`-ի՝

```bash
python -m venv .venv
.venv/bin/python -m pip install -e '.[dev,notebook]'          # Linux/macOS
.venv/Scripts/python.exe -m pip install -e '.[dev,notebook]'  # Windows
```

## Ամբողջական թարմացում

Գործարկեք TranslationGemma-ն LM Studio-ում և կատարեք՝

```bash
make all
```

Հերթականությունը՝ `collect → build → translate → build → docs → notebook → snapshot`։ Առաջին բազան հայտնաբերում է տեքստերը, վերջնականը լրացնում ռուսերեն տեղեկատուները և ստուգում թարգմանությունների ընդգրկումը։

Windows Git Bash-ում առանց `make`-ի՝

```bash
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon collect
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon build
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon translate
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon build
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon docs
.venv/Scripts/python.exe scripts/run_notebook.py
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon snapshot
```

`collect --force`-ը անտեսում է քեշը։ Տեղային վերակառուցման համար բավական են `build`, `docs`, `notebook`, `snapshot`, ցանց և LM Studio չեն պահանջվում։

## Նոթբուքեր

Շաբլոնների ընդհանուր աղբյուրը `scripts/generate_notebooks.py`-ն է։ Ֆայլերը վերաստեղծեք միայն շաբլոնները մտադիր փոխելիս՝

```bash
.venv/Scripts/python.exe scripts/generate_notebooks.py
.venv/Scripts/python.exe scripts/run_notebook.py
```

Գեներացումը մաքրում է հին արդյունքները, կատարումը գործարկում է բոլոր բջիջները և պահում աղյուսակներն ու գծապատկերները նոթբուքերում։ Ինտերակտիվ բացում՝ `make lab LANG=hy`, նաև `en`, `ru`։

## Որակ և լինտեր

```bash
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon qc
.venv/Scripts/python.exe -m ruff check src scripts
```

Ստուգեք ամեն `WARN` և մի հրապարակեք `ERROR` առկա բազա։ Թարգմանությունների նախագծային նախնական կառուցման նախազգուշացումը թույլատրելի է միայն առաջին փուլում։

## Պահոցներ և Parquet

Տարբերակեք `data/raw/`, `data/catalog/`, `data/translations/` պանակները։ Մի վերանվանեք բնօրինակ ֆայլեր առանց կատալոգը թարմացնելու։ Կառուցումը անկախ ստուգում է չափերն ու SHA-256-ը։

Աշխատանքային չսեղմված DuckDB-ն անտեսվում է git-ի կողմից, քանի որ վերարտադրելի է։ `data/parquet/`-ը և `manifest.json`-ը պարունակում են տեղափոխելի օբյեկտներ, տողեր, չափեր, գումարներ և բազայի գումար։ Յուրաքանչյուր Parquet ստուգվում է DuckDB-ի հետ երկկողմանի `EXCEPT ALL` համեմատությամբ։

## ԿԲ նոր ցուցանիշներ

Անծանոթ պիտակը սխալ է առաջացնում։ Աջակցելու համար՝

1. ուսումնասիրեք բոլոր վեց ներկայացումներն ու լեզվային ամսաթվերը,
2. ավելացրեք կայուն կոդ և ճշգրիտ անգլերեն պիտակ `INDICATORS`-ում՝ `src/arm_cba_pricemon/parser.py`,
3. նշեք ընտանիքը/COICOP-ն և ստուգեք համեմատությունները,
4. թարմացրեք եռալեզու փաստաթղթերն ու անհրաժեշտ նոթբուքերը,
5. վերակառուցեք, թարգմանեք նոր տողերը, կատարեք QC և բոլոր նոթբուքերը։

Չի կարելի բաց թողնել անծանոթ պիտակներ կամ չհաշվառված ոչ զրոյական արժեքները զրո դարձնել։ Բացակայող դիտարկումները մնում են բացակայող, տեխնիկական զրոները՝ լրացումներ։

## Մաքրում

`make clean`-ը ջնջում է միայն գեներացված չսեղմված DuckDB աշխատանքային ֆայլերը՝ պահելով աղբյուրները, թարգմանությունները և Parquet-ը։ Ընդհատված գործողությունից հետո կարելի է ջնջել `.building.duckdb` և `parquet.building/` ժամանակավոր օբյեկտները, հաջող կառուցումն ու արտահանումը փոխարինում են արդյունքները ատոմար։
