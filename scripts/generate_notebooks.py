from pathlib import Path

import nbformat

from arm_cba_stats.prose import ProseTranslator

ROOT = Path(__file__).resolve().parents[1]

SECTIONS = [
    ("title", """# Central Bank of Armenia statistics: SQL and visualization

This executable notebook opens `data/arm_cba_stats.duckdb` read-only. It covers generic monetary, financial and external-sector exports, the complete specialist price and property datasets, linked workbooks, PDF documents, trilingual translations and source lineage. Saved outputs make it readable without execution; **Run → Run All Cells** reproduces every table and chart.

See [sources](sources.md), [database](database.md), [data quality](data_quality.md), [translations](translations.md) and [maintenance](maintenance.md)."""),
    ("model", """## 1. Connection and common helpers

`v_observation` is the unified long-format view. Stable identifiers are used for filtering; the notebook selects labels in its own language. Values are never rescaled. Every chart is based on a SQL result returned as a pandas DataFrame."""),
    ("inventory", """## 2. Source inventory

The portal is recursively archived in English and Armenian. Complete XLSX/JSON/XML exports and linked XLS/XLSX/PDF/DOC/DOCX documents have separate inventory records. The two specialist projects are integrated from their existing checked snapshots rather than downloaded again."""),
    ("coverage", """## 3. Analytical coverage by dataset

Counts show the number of stored observations, not necessarily the number of economically distinct indicators: comparison bases and language-independent editions can differ. Price and property observations come from their specialist schemas."""),
    ("search", """## 4. Trilingual dataset and series search

Use translated labels for discovery, but stable `dataset_id` and `series_id` fields for joins and programmatic filters. Null translations indicate a pending or non-Armenian source label and are visible rather than fabricated."""),
    ("price_history", """## 5. Long-run consumer inflation

The specialist price table stores index values around 100. For year-over-year CPI, `value - 100` is the percentage change. Early high-inflation observations are retained without smoothing; the chart starts in 2000 to keep recent patterns readable."""),
    ("price_groups", """## 6. Latest inflation across COICOP divisions

The 12 consumer-basket divisions are compared on the same year-over-year basis. Latest dates can differ by series, so the query retains each series' actual latest observation date."""),
    ("seasonality", """## 7. Monthly CPI seasonality

Each cell is CPI change from the previous month. This view reveals recurring calendar patterns but does not replace year-over-year inflation or the cumulative comparison bases."""),
    ("property_index", """## 8. Residential property price index

Calculation type 22 is the base index with 2018 = 100, despite the source workbook's percent-style column labels. The database preserves this distinction explicitly."""),
    ("property_regions", """## 9. Regional apartment price changes

The latest year-over-year indices for apartment series show geographic differences. A common calculation basis is essential; base indices, quarterly changes and cumulative measures must not be mixed."""),
    ("property_transactions", """## 10. Property transaction counts and values

Counts and values have different units. The derived average transaction value is value divided by count, multiplied by 1000 to convert billion AMD per transaction into million AMD. It is not an average property price or price per square metre."""),
    ("monetary", """## 11. Monetary aggregates

This generic example selects the longest exported rows in section 50 and plots each series separately. The generic layer does not infer units or comparison bases from labels; consult the source metadata before interpreting magnitudes."""),
    ("analytical", """## 12. Analytical accounts of the CBA

Section 198 provides monthly analytical accounts. The example again uses individual exported rows and preserves original period labels and value-level JSON lineage."""),
    ("loans", """## 13. Commercial bank loans by sector

Section 151 demonstrates a financial intermediation dataset. Selecting one series per line avoids adding values across sectors or currencies."""),
    ("deposits", """## 14. Commercial bank deposits by sector

Section 152 is the deposits counterpart. Loans and deposits can be explored with the same generic schema while retaining their distinct dataset identifiers."""),
    ("banking", """## 15. Banking-system balance indicators

Section 60 contains financial-institution indicators. The longest series are chosen only for demonstration, not because they are economically more important."""),
    ("bop", """## 16. Balance of payments: current and capital accounts

Section 273 is one of the external-sector exports. Period dates derived from year, quarter or month labels use their first day for sorting; `period_label` remains authoritative."""),
    ("iip", """## 17. International investment position

Section 187 illustrates another external position dataset. Levels and transactions should not be interpreted as interchangeable even when their labels are similar."""),
    ("debt", """## 18. Gross external debt positions

Section 35 is queried independently so its source units and row definitions remain visible. Use the original linked methodology documents for sector and instrument definitions."""),
    ("trade", """## 19. Export and import of goods

Section 43 provides external trade series. The chart displays individual exported rows without imposing a common economic transformation."""),
    ("reserves", """## 20. International reserves

Section 245 demonstrates the special-dissemination-standard reserves dataset. Related reserve sections remain separate where the portal publishes different templates or frequencies."""),
    ("remittances", """## 21. Personal remittances

Section 39 contains balance-of-payments remittance inflows. Money-transfer sections based on banking channels are separate sources and should not be summed with this series."""),
    ("exchange", """## 22. Real and nominal effective exchange rates

Section 229 contains effective exchange-rate measures. Index direction and base period must be checked in the source labels and methodology before interpretation."""),
    ("interest", """## 23. CBA financial-market interest rates

Section 219 demonstrates interest-rate operations. Different instruments and maturities remain separate rows; no attempt is made to average them."""),
    ("workbooks", """## 24. Linked workbook preservation

Many older and specialized publications exist only as XLS or XLSX with heterogeneous layouts. Every non-empty cell is stored by file, sheet and coordinates. This is a lossless document layer, distinct from normalized JSON observations."""),
    ("cells", """## 25. Inspect raw workbook cells

The example selects a workbook with textual and numeric cells, then displays its first populated rows. `meta_file` supplies the source URL and checksum; `meta_sheet` supplies extraction accounting."""),
    ("pdf", """## 26. PDF page inventory

Complete extracted page text is stored for collected PDFs, including methodology and statistical publications. Original PDF bytes remain in `data/raw/files` and in the two vendored projects."""),
    ("pdf_text", """## 27. Trilingual Armenian PDF text

Significant Armenian narrative, headings, captions and notes are extracted into `pdf_text_unit` and translated locally. Numeric-only pages remain available in `raw_pdf_page` but are not sent to the language model."""),
    ("translation", """## 28. Translation coverage and provenance

Official English labels are distinguished from model-produced English and Russian. Required coverage covers analytical labels, notes and methodology; full PDF/workbook prose remains available in Armenian. All machine outputs are marked unreviewed. Persistent memories make rebuilds offline and prevent repeated model calls."""),
    ("quality", """## 29. Quality checks

`ERROR` blocks database replacement; `WARN` makes a source or translation problem visible. Extraction failures, download failures and cross-language numeric mismatches have separate checks."""),
    ("lineage", """## 30. Trace an analytical value to its source

The lineage view joins generic and specialist provenance. A generic value links to English and Armenian JSON representations; specialist values link to their original JSON/XML/XLSX records. URLs and checksums support direct verification."""),
    ("custom", """## 31. Adapt the queries

Change the search text, section identifier, series identifier or date range. Always inspect units, comparison bases and original labels. Use raw cells and PDF pages for documents whose layouts do not justify automatic time-series normalization.

Run `make notebook` to execute all language versions or `make lab LANG=en` to open this notebook interactively."""),
]

SETUP = """%matplotlib inline
from pathlib import Path
import duckdb
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

plt.style.use('seaborn-v0_8-whitegrid')
plt.rcParams['figure.figsize'] = (12, 5)
plt.rcParams['axes.titlesize'] = 13
DB = Path('data/arm_cba_stats.duckdb')
assert DB.exists(), 'Run make build first'
con = duckdb.connect(str(DB), read_only=True)
def q(sql, **params):
    return con.execute(sql, params).df()
def show(sql, **params):
    display(q(sql, **params))
def generic(section, n=3):
    return q('''
        WITH longest AS (
            SELECT series_id FROM dim_series WHERE dataset_id = $dataset
            ORDER BY row_index LIMIT $n
        )
        SELECT o.series_id, s.label_{lang} AS series, o.period_date, o.period_label, o.value
        FROM observation o JOIN dim_series s USING (series_id)
        JOIN longest USING (series_id)
        WHERE o.period_date IS NOT NULL ORDER BY o.series_id, o.period_date
    '''.format(lang=LANG), dataset=f'cba_{section}', n=n)
def plot_generic(section, title, n=3):
    frame = generic(section, n)
    assert not frame.empty, f'No dated observations for section {section}'
    fig, ax = plt.subplots()
    for series_id, group in frame.groupby('series_id', sort=False):
        label = group['series'].iloc[0] or series_id
        ax.plot(group['period_label'], group['value'], label=label)
    ax.legend()
    ax.set_title(title)
    ax.set_xlabel('')
    plt.show(); plt.close('all')
"""

CODE = {
    "inventory": """show('''
    SELECT file_kind, format, lang, status, count(*) AS files,
           sum(size_bytes) AS bytes FROM meta_file
    GROUP BY ALL ORDER BY file_kind, format, lang, status
''')""",
    "coverage": """coverage = q('''
    SELECT dataset_{lang} AS dataset, dataset_id, count(*) AS observations
    FROM v_observation GROUP BY ALL ORDER BY observations DESC
'''.format(lang=LANG))
display(coverage)
ax = coverage.head(15).plot.barh(x='dataset', y='observations', legend=False)
ax.invert_yaxis(); ax.set_xlabel('observations'); plt.show(); plt.close('all')""",
    "search": """search = 'price'
show('''
    SELECT dataset_id, dataset_{lang} AS dataset, series_id, series_{lang} AS series
    FROM v_observation
    WHERE lower(dataset_{lang}) LIKE '%' || lower($search) || '%'
       OR lower(series_{lang}) LIKE '%' || lower($search) || '%'
    GROUP BY ALL LIMIT 40
'''.format(lang=LANG), search=search)""",
    "price_history": """frame = q('''
    SELECT observation_date, value - 100 AS change_pct FROM price.price_observation
    WHERE indicator_code = 'cpi' AND comparison_code = 'same_period_previous_year'
      AND observation_date >= DATE '2000-01-01' ORDER BY observation_date
''')
ax = frame.plot(x='observation_date', y='change_pct', legend=False)
ax.set_title(T['price_history']); plt.show(); plt.close('all')""",
    "price_groups": """frame = q('''
    WITH ranked AS (
        SELECT p.*, i.label_{lang} AS label,
               row_number() OVER (PARTITION BY indicator_code ORDER BY observation_date DESC) AS rn
        FROM price.price_observation p JOIN price.dim_indicator i USING (indicator_code)
        WHERE comparison_code = 'same_period_previous_year' AND family = 'coicop'
    ) SELECT indicator_code, label, observation_date, value - 100 AS change_pct FROM ranked WHERE rn = 1
      ORDER BY change_pct DESC
'''.format(lang=LANG))
display(frame)
ax = frame.plot.barh(x='label', y='change_pct', legend=False)
ax.invert_yaxis(); ax.set_xlabel('%'); plt.show(); plt.close('all')""",
    "seasonality": """frame = q('''
    SELECT period_year, period_month, value - 100 AS change_pct
    FROM price.price_observation
    WHERE indicator_code = 'cpi' AND comparison_code = 'previous_period'
      AND period_year BETWEEN 2017 AND 2025
''')
heat = frame.pivot(index='period_year', columns='period_month', values='change_pct')
fig, ax = plt.subplots(figsize=(12, 4)); image = ax.imshow(heat, aspect='auto', cmap='RdYlGn_r')
ax.set_yticks(range(len(heat)), heat.index); ax.set_xticks(range(12), range(1, 13))
fig.colorbar(image, ax=ax, label='%'); plt.show(); plt.close('all')""",
    "property_index": """frame = q('''
    SELECT period_date, value FROM property.observation
    WHERE series_id = 'index_residential_am' AND calc_type_id = 22 ORDER BY period_date
''')
ax = frame.plot(x='period_date', y='value', legend=False)
ax.set_title(T['property_index']); plt.show(); plt.close('all')""",
    "property_regions": """frame = q('''
    WITH ranked AS (
        SELECT o.*, s.label_{lang} AS label,
               row_number() OVER (PARTITION BY o.series_id ORDER BY period_date DESC) rn
        FROM property.observation o JOIN property.dim_series s USING (series_id)
        WHERE series_kind = 'price_index' AND property_type = 'apartment' AND calc_type_id = 7
    ) SELECT series_id, label, period_date, value - 100 AS change_pct FROM ranked WHERE rn = 1
'''.format(lang=LANG))
display(frame)
ax = frame.plot.barh(x='label', y='change_pct', legend=False); ax.invert_yaxis(); plt.show(); plt.close('all')""",
    "property_transactions": """frame = q('''
    SELECT c.period_date, c.value AS transactions, v.value AS billion_amd,
           v.value / nullif(c.value, 0) * 1000 AS million_amd_per_transaction
    FROM property.observation c JOIN property.observation v
      ON c.series_id = replace(v.series_id, 'value_', 'count_')
     AND c.period_date = v.period_date AND c.calc_type_id = v.calc_type_id
    WHERE v.series_id = 'value_residential_am' AND c.calc_type_id = 1 ORDER BY c.period_date
''')
display(frame.tail())
ax = frame.plot(x='period_date', y='million_amd_per_transaction', legend=False); plt.show(); plt.close('all')""",
    "monetary": "plot_generic(50, T['monetary'])",
    "analytical": "plot_generic(198, T['analytical'])",
    "loans": "plot_generic(151, T['loans'])",
    "deposits": "plot_generic(152, T['deposits'])",
    "banking": "plot_generic(60, T['banking'])",
    "bop": "plot_generic(273, T['bop'])",
    "iip": "plot_generic(187, T['iip'])",
    "debt": "plot_generic(35, T['debt'])",
    "trade": "plot_generic(43, T['trade'])",
    "reserves": "plot_generic(245, T['reserves'])",
    "remittances": "plot_generic(39, T['remittances'])",
    "exchange": "plot_generic(229, T['exchange'])",
    "interest": "plot_generic(219, T['interest'])",
    "workbooks": """frame = q('''
    SELECT f.format, count(DISTINCT f.file_id) AS files, count(c.cell_ref) AS cells
    FROM meta_file f JOIN raw_xlsx_cell c USING (file_id)
    WHERE f.file_kind = 'linked_document' GROUP BY ALL
''')
display(frame)
ax = frame.plot.bar(x='format', y='cells', legend=False); plt.show(); plt.close('all')""",
    "cells": """show('''
    WITH selected AS (
        SELECT file_id FROM raw_xlsx_cell GROUP BY file_id
        HAVING count(value_text) > 0 AND count(value_number) > 0
        ORDER BY count(*) DESC LIMIT 1
    )
    SELECT c.file_id, sheet_index, cell_ref, value_text, value_number, formula, f.url
    FROM raw_xlsx_cell c JOIN selected USING (file_id) JOIN meta_file f USING (file_id)
    ORDER BY sheet_index, row_num, col_num LIMIT 50
''')""",
    "pdf": """frame = q('''
    SELECT f.lang, count(DISTINCT f.file_id) AS files, count(p.page_number) AS pages, sum(p.n_chars) AS characters
    FROM meta_file f JOIN raw_pdf_page p USING (file_id) GROUP BY ALL
''')
display(frame)
ax = frame.plot.bar(x='lang', y='pages', legend=False); plt.show(); plt.close('all')""",
    "pdf_text": """show('''
    SELECT file_id, page_number, unit_kind, text_hy, text_en, text_ru
    FROM pdf_text_unit ORDER BY file_id, page_number, unit_index LIMIT 20
''')""",
    "translation": """frame = q('SELECT * FROM v_translation_coverage')
display(frame)
ax = frame.plot.bar(x='text_type', y=['source_strings', 'english_complete', 'russian_complete'])
ax.tick_params(axis='x', rotation=45); plt.show(); plt.close('all')""",
    "quality": "show('SELECT * FROM qc_summary ORDER BY check_name')",
    "lineage": """show('''
    WITH selected AS (SELECT observation_id FROM v_observation_lineage LIMIT 1)
    SELECT l.* FROM v_observation_lineage l JOIN selected USING (observation_id)
''')""",
    "custom": """section = 50
show('''
    SELECT series_id, label_{lang} AS series, table_label_hy AS table_name_hy,
           coalesce(tm.en_official, table_label_en) AS table_name_en, tm.ru AS table_name_ru
    FROM dim_series s LEFT JOIN v_translation_memory tm ON tm.hy = s.table_label_hy
    WHERE dataset_id = $dataset ORDER BY table_index, row_index
'''.format(lang=LANG), dataset=f'cba_{section}')
con.close()""",
}

CHART_TITLES = {
    "price_history": "CPI, year-over-year change (%)",
    "property_index": "Residential property price index, 2018=100",
    "monetary": "Monetary aggregates",
    "analytical": "Analytical accounts of the CBA, monthly",
    "loans": "Commercial bank loans by sector",
    "deposits": "Commercial bank deposits by sector",
    "banking": "Banking-system balance indicators",
    "bop": "Current and capital accounts",
    "iip": "International investment position",
    "debt": "Gross external debt positions",
    "trade": "Export and import of goods",
    "reserves": "International reserves",
    "remittances": "Personal remittance inflows",
    "exchange": "Effective exchange rates",
    "interest": "CBA financial-market interest rates",
}


LOCALIZED_NARRATIVE = {
    "hy": {"title": "# Հայաստանի Կենտրոնական բանկի վիճակագրություն․ SQL և պատկերացում"},
}


def generate(lang: str, translator: ProseTranslator) -> None:
    narrative = {}
    for key, text in SECTIONS:
        narrative[key] = LOCALIZED_NARRATIVE.get(lang, {}).get(key) or (translator.markdown(text, lang) if lang != "en" else text)
    cells = [nbformat.v4.new_markdown_cell(narrative["title"])]
    titles = {key: translator.translate(text, lang) for key, text in CHART_TITLES.items()} if lang != "en" else CHART_TITLES
    setup = f"LANG = '{lang}'\nT = {titles!r}\n" + SETUP
    for key, _ in SECTIONS[1:]:
        cells.append(nbformat.v4.new_markdown_cell(narrative[key]))
        code = SETUP if key == "model" else CODE[key]
        if key == "model":
            code = setup
        cells.append(nbformat.v4.new_code_cell(code))
    notebook = nbformat.v4.new_notebook(cells=cells, metadata={
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {"name": "python", "version": "3.12"},
    })
    target = ROOT / "docs" / lang / "examples.ipynb"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(nbformat.writes(notebook).encode("utf-8"))
    print(f"Generated {target.relative_to(ROOT)} with {len(CODE) + 1} code cells")


if __name__ == "__main__":
    prose = ProseTranslator()
    for language in ("en", "hy", "ru"):
        generate(language, prose)
