import json
import re
import textwrap
from pathlib import Path

import nbformat

from arm_cba_propmon.prose import ProseTranslator

ROOT = Path(__file__).resolve().parents[1]

NARRATIVE = {
    "title": """# Armenia residential property market: SQL and visualization

This notebook uses `data/arm_cba_propmon.duckdb` in read-only mode. It covers the complete quarterly export, trilingual dimensions, PDF reports and methodology, translation provenance, quality checks and source-cell lineage. Saved outputs make the notebook readable without execution; **Run → Run All Cells** reproduces every table and chart.

See [sources](sources.md), [database design](database.md), [data quality](data_quality.md) and the [data dictionary](data_dictionary.md).""",
    "model": """## 1. Connection and data model

The helper `query()` executes SQL with optional parameters and returns a pandas DataFrame. `v_observation` is the main analytical view. Use stable identifiers such as `series_id` and `calc_type_code` for joins and filters; use translated labels only for presentation.

The following inventory lists all tables and views. Raw objects preserve source material, `dim_` objects are dimensions, and `v_` objects are convenient analytical views.""",
    "sources": """## 2. Source inventory

`meta_file` catalogues every downloaded file with its language, kind, period, URL, size and SHA-256 checksum. The collection includes complete exports in three formats, ten quarterly PDFs and two methodology PDFs. JSON and XML are preserved official alternatives; normalized observations come only from XLSX, avoiding duplicate values across formats.""",
    "series": """## 3. Trilingual indicator catalogue

`v_series` contains official English labels, Armenian source labels, Russian translations, native units and coverage. Twenty-eight indicators represent price indices, transaction counts and transaction values. The chart compares observation counts by kind; price indices have more rows because they are published under four calculation modes.""",
    "base": """## 4. Base price indices

Calculation type `22` is an index level with **2018 = 100**, despite the percent sign in the source header. This example compares the national residential index with apartment and individual-house indices. Values are levels, not percentage changes.""",
    "yoy": """## 5. Year-on-year price changes

Calculation type `7` compares a quarter with the same quarter of the previous year. A value of 15 means 15%, not 0.15. The line chart uses the same three property types as the previous example, making differences in growth rates easy to compare.""",
    "qoq": """## 6. Quarter-on-quarter heatmap

Calculation type `5` measures change from the previous quarter. The heatmap reorganizes the national series into years and quarters. Colour shows the signed percentage change, so acceleration and decline are visible without mixing them with index levels.""",
    "geography_prices": """## 7. Geographic differences in price growth

This query selects all price-index series for the latest available year-on-year period. Armenia and Yerevan aggregates overlap with their component geographies and should not be summed. The purpose is comparison, not decomposition of a total.""",
    "cumulative": """## 8. Cumulative and quarterly year-on-year measures

Calculation type `15` is the cumulative change for the year to date compared with the same period of the previous year. It differs from the single-quarter year-on-year measure `7`. The first quarter is the same in both measures; later quarters can diverge.""",
    "counts": """## 9. Transaction counts

Native-value calculation type `1` contains transaction counts and values rather than price indices. This example compares Armenia-wide residential transactions with the apartment and individual-house components. Counts are published in transactions and are not rescaled.""",
    "values": """## 10. Transaction values

Transaction values are published in **billion AMD**. The chart compares total residential value with apartment and individual-house values. It describes market turnover, not the price of a typical dwelling.""",
    "average": """## 11. Derived average value per transaction

Dividing total transaction value by transaction count and multiplying by 1,000 produces million AMD per transaction. This derived indicator is useful for exploratory analysis, but it is not a quality-adjusted price, median or price per square metre. Changes in market composition can move it independently of the RPPI.""",
    "geography_counts": """## 12. Geographic distribution of transactions

The latest native-value quarter is used to compare apartment transaction counts across available geographies. National and regional aggregates are shown alongside sub-strata for context; these categories overlap and must not be added together.""",
    "weights": """## 13. Methodology aggregation weights

`methodology_weight` normalizes Figure 2 of the methodology. The overall RPPI weight is omitted from the chart to make the component values readable. Apartments and houses sum to one; Yerevan, outside Yerevan and sub-strata represent nested levels rather than additional independent weights.""",
    "pdf": """## 14. Reports, methodology and searchable PDF text

`raw_pdf_page` stores complete extracted text in both source languages. `pdf_text_unit` contains significant Armenian narrative, captions and tables with English and Russian translations. The first query inventories PDFs; the second retrieves short translated excerpts for the latest quarterly report.""",
    "translations": """## 15. Translation provenance

The `translation` table distinguishes official CBA English labels from local Translategemma output. `reviewed = false` is intentional: machine translations are useful for search and analysis but are not represented as human-reviewed. The memory is stored outside DuckDB as CSV as well, so later builds reuse it without new model calls.""",
    "quality": """## 16. Quality checks

`qc_summary` is regenerated on every build. Errors prevent publication of a replacement database. Checks cover expected counts, exact equality between English and Armenian source values, complete numeric-cell mapping, valid quarter ends, methodology weights and translation coverage.""",
    "lineage": """## 17. From an analytical value to both source cells

This example takes the latest national base-index observation and expands `v_observation_lineage`. Each analytical value has an English and an Armenian source row. Joining `raw_xlsx_cell` confirms the stored value, cell reference and original workbook path, providing an auditable route back to the downloaded file.""",
    "custom": """## 18. Adapt the queries

Change `search_term` to search the indicator catalogue in the notebook language. You can also replace the series identifier, calculation code or date range in earlier examples. Keep units and calculation types in filters, and consult `qc_summary` when interpreting unusual results.

Run `make notebook` from the repository root to execute all language versions. Run `make lab` with the appropriate language setting for interactive use.""",
}

UI = {
    "sources_title": "Collected files by kind and language",
    "file_kind": "File kind",
    "file_count": "Number of files",
    "series_title": "Canonical observations by indicator kind",
    "series_kind": "Indicator kind",
    "observation_count": "Observations",
    "base_title": "Residential property price indices (2018 = 100)",
    "index_axis": "Index level",
    "yoy_title": "Price change from the same quarter of the previous year",
    "percent_axis": "Percent",
    "qoq_title": "National RPPI: quarter-on-quarter change",
    "year": "Year",
    "quarter": "Quarter",
    "geography_prices_title": "Latest year-on-year price change by geography",
    "cumulative_title": "National RPPI: cumulative and single-quarter year-on-year change",
    "counts_title": "Residential property sale transactions",
    "counts_axis": "Transactions",
    "values_title": "Value of residential property sale transactions",
    "values_axis": "Billion AMD",
    "average_title": "Derived average value per residential transaction",
    "average_axis": "Million AMD per transaction",
    "geography_counts_title": "Latest apartment transaction counts by geography",
    "weights_title": "RPPI methodology weights for 2025",
    "weights_axis": "Weight, percent",
}

SETUP = """
from pathlib import Path
import duckdb
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

DB_PATH = Path("data/arm_cba_propmon.duckdb")
if not DB_PATH.exists():
    raise FileNotFoundError(f"Build the database first: {{DB_PATH.resolve()}}")
con = duckdb.connect(str(DB_PATH), read_only=True)
LANG = "{lang}"
LABEL = f"label_{{LANG}}"
CALC = f"calc_type_{{LANG}}"

def query(sql, params=None):
    return con.execute(sql, params or []).fetchdf()

def finish_plot():
    plt.tight_layout()
    plt.show()

plt.rcParams.update({{"figure.figsize": (11, 5), "axes.grid": True, "grid.alpha": 0.25}})
TEXT = json.loads(r'''{ui_json}''')
query("SELECT table_name, 'BASE TABLE' AS table_type, comment FROM duckdb_tables() WHERE schema_name = 'main' AND NOT internal UNION ALL SELECT view_name, 'VIEW', comment FROM duckdb_views() WHERE schema_name = 'main' AND NOT internal ORDER BY table_type, table_name")
"""

CELLS = [
    ("model", SETUP),
    ("sources", '''
sources = query("SELECT file_kind, source_lang, count(*) AS files FROM meta_file GROUP BY ALL ORDER BY file_kind, source_lang")
display(sources)
chart = sources.pivot(index="file_kind", columns="source_lang", values="files")
chart.plot(kind="bar")
plt.title(TEXT["sources_title"])
plt.xlabel(TEXT["file_kind"])
plt.ylabel(TEXT["file_count"])
plt.xticks(rotation=0)
finish_plot()
query("SELECT file_id, source_lang, file_kind, format, period_year, period_quarter, size_bytes, left(sha256, 12) AS sha256_prefix FROM meta_file ORDER BY file_id")
'''),
    ("series", '''
series = query(f"SELECT series_id, series_kind, property_type, geography_code, {LABEL} AS label, unit_code, first_period, last_period, observation_count FROM v_series ORDER BY series_kind, series_id")
display(series)
counts = query("SELECT series_kind, count(*) AS observations FROM observation JOIN dim_series USING (series_id) GROUP BY series_kind ORDER BY series_kind")
counts.plot(kind="bar", x="series_kind", y="observations", legend=False)
plt.title(TEXT["series_title"])
plt.xlabel(TEXT["series_kind"])
plt.ylabel(TEXT["observation_count"])
plt.xticks(rotation=0)
finish_plot()
'''),
    ("base", '''
base = query(f"""
    SELECT period_date, {LABEL} AS label, value
    FROM v_observation
    WHERE calc_type_code = 'base_index'
      AND series_id IN ('index_residential_am', 'index_apartment_am', 'index_house_am')
    ORDER BY period_date
""")
display(base.tail(9))
base.pivot(index="period_date", columns="label", values="value").plot()
plt.title(TEXT["base_title"])
plt.ylabel(TEXT["index_axis"])
finish_plot()
'''),
    ("yoy", '''
yoy = query(f"""
    SELECT period_date, {LABEL} AS label, value
    FROM v_observation
    WHERE calc_type_code = 'yoy'
      AND series_id IN ('index_residential_am', 'index_apartment_am', 'index_house_am')
    ORDER BY period_date
""")
display(yoy.tail(9))
yoy.pivot(index="period_date", columns="label", values="value").plot()
plt.title(TEXT["yoy_title"])
plt.ylabel(TEXT["percent_axis"])
finish_plot()
'''),
    ("qoq", '''
qoq = query("""
    SELECT period_year, period_quarter, value FROM v_observation
    WHERE series_id = 'index_residential_am' AND calc_type_code = 'qoq'
""")
heatmap = qoq.pivot(index="period_year", columns="period_quarter", values="value")
image = plt.imshow(heatmap, aspect="auto", cmap="RdYlGn", vmin=-5, vmax=15)
plt.colorbar(image, label=TEXT["percent_axis"])
plt.xticks(range(len(heatmap.columns)), heatmap.columns)
plt.yticks(range(len(heatmap.index)), heatmap.index)
plt.title(TEXT["qoq_title"])
plt.xlabel(TEXT["quarter"])
plt.ylabel(TEXT["year"])
for row in range(len(heatmap.index)):
    for col in range(len(heatmap.columns)):
        value = heatmap.iloc[row, col]
        if pd.notna(value):
            plt.text(col, row, f"{value:.1f}", ha="center", va="center", fontsize=8)
finish_plot()
display(qoq.tail(8))
'''),
    ("geography_prices", '''
geo_prices = query(f"""
    SELECT {LABEL} AS label, geography_code, value, period_date
    FROM v_observation
    WHERE calc_type_code = 'yoy' AND series_kind = 'price_index'
      AND period_date = (SELECT max(period_date) FROM v_observation WHERE calc_type_code = 'yoy')
    ORDER BY value
""")
display(geo_prices)
geo_prices.plot(kind="barh", x="label", y="value", legend=False)
plt.title(TEXT["geography_prices_title"])
plt.xlabel(TEXT["percent_axis"])
finish_plot()
'''),
    ("cumulative", '''
cumulative = query("""
    SELECT period_date, calc_type_code, value FROM v_observation
    WHERE series_id = 'index_residential_am' AND calc_type_code IN ('yoy', 'ytd_yoy')
    ORDER BY period_date, calc_type_code
""")
display(cumulative.tail(10))
cumulative.pivot(index="period_date", columns="calc_type_code", values="value").plot()
plt.title(TEXT["cumulative_title"])
plt.ylabel(TEXT["percent_axis"])
finish_plot()
'''),
    ("counts", '''
counts = query(f"""
    SELECT period_date, {LABEL} AS label, value FROM v_observation
    WHERE calc_type_code = 'value' AND series_kind = 'transaction_count'
      AND geography_code = 'AM'
    ORDER BY period_date
""")
display(counts.tail(9))
counts.pivot(index="period_date", columns="label", values="value").plot()
plt.title(TEXT["counts_title"])
plt.ylabel(TEXT["counts_axis"])
finish_plot()
'''),
    ("values", '''
values = query(f"""
    SELECT period_date, {LABEL} AS label, value FROM v_observation
    WHERE calc_type_code = 'value' AND series_kind = 'transaction_value'
      AND geography_code = 'AM'
    ORDER BY period_date
""")
display(values.tail(9))
values.pivot(index="period_date", columns="label", values="value").plot()
plt.title(TEXT["values_title"])
plt.ylabel(TEXT["values_axis"])
finish_plot()
'''),
    ("average", '''
average = query("""
    SELECT v.period_date, v.value / c.value * 1000 AS million_amd
    FROM v_observation v
    JOIN v_observation c ON c.period_date = v.period_date AND c.series_id = 'count_residential_am'
    WHERE v.series_id = 'value_residential_am' AND v.calc_type_code = 'value' AND c.calc_type_code = 'value'
    ORDER BY v.period_date
""")
display(average.tail(10))
average.plot(x="period_date", y="million_amd", legend=False)
plt.title(TEXT["average_title"])
plt.ylabel(TEXT["average_axis"])
finish_plot()
'''),
    ("geography_counts", '''
geo_counts = query(f"""
    SELECT {LABEL} AS label, geography_code, value, period_date
    FROM v_observation
    WHERE calc_type_code = 'value' AND series_kind = 'transaction_count'
      AND property_type = 'apartment'
      AND period_date = (SELECT max(period_date) FROM v_observation WHERE calc_type_code = 'value')
    ORDER BY value
""")
display(geo_counts)
geo_counts.plot(kind="barh", x="label", y="value", legend=False)
plt.title(TEXT["geography_counts_title"])
plt.xlabel(TEXT["counts_axis"])
finish_plot()
'''),
    ("weights", '''
weights = query(f"""
    SELECT {LABEL} AS label, geography_code, weight_fraction * 100 AS weight_pct
    FROM methodology_weight w JOIN dim_series s USING (series_id)
    WHERE w.series_id != 'index_residential_am'
    ORDER BY weight_fraction
""")
display(weights)
weights.plot(kind="barh", x="label", y="weight_pct", legend=False)
plt.title(TEXT["weights_title"])
plt.xlabel(TEXT["weights_axis"])
finish_plot()
'''),
    ("pdf", '''
display(query("SELECT file_id, source_lang, file_kind, period_year, period_quarter, pdf_pages, url FROM v_sources WHERE format = 'pdf' ORDER BY file_id"))
pdf_text = query(f"""
    SELECT u.file_id, u.page_number, u.unit_kind, substr(u.text_{LANG}, 1, 500) AS text
    FROM pdf_text_unit u
    WHERE u.file_id = (SELECT file_id FROM meta_file WHERE file_kind = 'quarterly_report' AND source_lang = 'hy' ORDER BY period_year DESC, period_quarter DESC LIMIT 1)
    ORDER BY u.page_number, u.unit_index
    LIMIT 12
""")
display(pdf_text)
'''),
    ("translations", '''
display(query("SELECT method, model, reviewed, count(*) AS texts FROM translation GROUP BY ALL ORDER BY method"))
query("SELECT hy, en, ru, method, reviewed FROM translation ORDER BY hy LIMIT 20")
'''),
    ("quality", '''
query("SELECT check_name, status, details FROM qc_summary ORDER BY check_name")
'''),
    ("lineage", '''
query("""
    SELECT period_date, series_id, calc_type_code, value, source_lang, file_id, sheet_index, cell_ref, source_value, source_path
    FROM v_observation_lineage
    WHERE observation_id = (
        SELECT observation_id FROM observation
        WHERE series_id = 'index_residential_am' AND calc_type_id = 22
        ORDER BY period_date DESC LIMIT 1
    )
    ORDER BY source_lang
""")
'''),
    ("custom", '''
search_term = {search_term!r}
result = query(f"SELECT series_id, {{LABEL}} AS label, first_period, last_period, observation_count FROM v_series WHERE {{LABEL}} ILIKE ? ORDER BY observation_count DESC", [f"%{{search_term}}%"])
display(result)
con.close()
'''),
]


def code(value):
    return textwrap.dedent(value).strip()


def translate_ui(translator, lang):
    if lang == "en":
        return UI
    text = "Chart labels for a residential property price statistics notebook:\n" + "\n".join(f"{key}: {value}" for key, value in UI.items())
    translated = translator.translate(text, lang)
    values = {key: value.strip() for key, value in re.findall(r"^([a-z_]+):\s*(.+)$", translated, re.MULTILINE)}
    if set(values) != set(UI):
        raise RuntimeError(f"UI translation keys differ for {lang}: missing {set(UI) - set(values)}, extra {set(values) - set(UI)}")
    return values


def main():
    translator = ProseTranslator()
    for lang in ("en", "hy", "ru"):
        localized_ui = translate_ui(translator, lang)
        cells = [nbformat.v4.new_markdown_cell(translator.markdown(NARRATIVE["title"], lang))]
        for key, source in CELLS:
            cells.append(nbformat.v4.new_markdown_cell(translator.markdown(NARRATIVE[key], lang)))
            if key == "model":
                rendered = code(source).format(lang=lang, ui_json=json.dumps(localized_ui, ensure_ascii=False))
                rendered = "import json\n" + rendered
            elif key == "custom":
                term = {"en": "Apartment", "hy": "բնակարան", "ru": "квартир"}[lang]
                rendered = code(source).format(search_term=term)
            else:
                rendered = code(source)
            cells.append(nbformat.v4.new_code_cell(rendered))
        notebook = nbformat.v4.new_notebook(cells=cells, metadata={
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python", "version": "3.12"},
        })
        path = ROOT / "docs" / lang / "examples.ipynb"
        path.parent.mkdir(parents=True, exist_ok=True)
        nbformat.write(notebook, path)
        print(f"Generated {path.relative_to(ROOT)} with {len(cells)} cells")


if __name__ == "__main__":
    main()
