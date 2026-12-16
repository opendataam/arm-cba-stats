from pathlib import Path

import nbformat

from arm_cba_stats.prose import ProseTranslator

ROOT = Path(__file__).resolve().parents[1]

SECTIONS = [
    ("title", """# Central Bank of Armenia statistics: SQL and visualization

This executable notebook opens `data/arm_cba_stats.duckdb` read-only. It covers generic monetary, financial and external-sector exports, the complete specialist price and property datasets, linked workbooks, PDF documents, trilingual translations and source lineage. Saved outputs make it readable without execution; **Run → Run All Cells** reproduces every table and chart.

See [sources](sources.md), [database](database.md), [data quality](data_quality.md), [translations](translations.md) and [maintenance](maintenance.md)."""),
    ("model", """## 1. Connection and common helpers

`v_observation` is the unified long-format view. Stable identifiers are used for filtering; the notebook selects labels in its own language. Values are never rescaled. Every series has a `frequency`, a `comparison_code` and a `unit_code` described in `dim_unit`, so a chart combines only series with the same frequency, measure and unit. Zeros at the edges of a series are flagged in `value_status` and drawn as gaps. Every chart is based on a SQL result returned as a pandas DataFrame."""),
    ("inventory", """## 2. Source inventory

The portal is recursively archived in English and Armenian. Complete XLSX/JSON/XML exports and linked XLS/XLSX/PDF/DOC/DOCX documents have separate inventory records. The two specialist projects are integrated from their existing checked snapshots rather than downloaded again."""),
    ("coverage", """## 3. Analytical coverage by dataset

Counts show the number of stored observations, not necessarily the number of economically distinct indicators: comparison bases and language-independent editions can differ. Price and property observations come from their specialist schemas."""),
    ("search", """## 4. Trilingual dataset and series search

Use translated labels for discovery, but stable `dataset_id` and `series_id` fields for joins and programmatic filters. Null translations indicate a pending or non-Armenian source label and are visible rather than fabricated."""),
    ("price_history", """## 5. Long-run consumer inflation

The specialist price table stores index values around 100. For year-over-year CPI, `value - 100` is the percentage change. Early high-inflation observations are retained without smoothing; the chart starts in 2000 to keep recent patterns readable. The second chart shows the CBA quarterly household survey (section 103): shares of respondents by expected change of the general price level over the next 12 months."""),
    ("price_groups", """## 6. Latest inflation across COICOP divisions

The 12 consumer-basket divisions are compared on the same year-over-year basis. Latest dates can differ by series, so the query retains each series' actual latest observation date."""),
    ("seasonality", """## 7. Monthly CPI seasonality

Each cell is CPI change from the previous month. This view reveals recurring calendar patterns but does not replace year-over-year inflation or the cumulative comparison bases."""),
    ("property_index", """## 8. Residential property price index

Calculation type 22 is the base index with 2018 = 100, despite the source workbook's percent-style column labels. The database preserves this distinction explicitly."""),
    ("property_regions", """## 9. Regional apartment price changes

The latest year-over-year percentage changes for apartment series show geographic differences. A common calculation basis is essential; base indices, quarterly changes and cumulative measures must not be mixed."""),
    ("property_transactions", """## 10. Property transaction counts and values

Counts and values have different units. The derived average transaction value is value divided by count, multiplied by 1000 to convert billion AMD per transaction into million AMD. It is not an average property price or price per square metre."""),
    ("monetary", """## 11. Monetary aggregates

Generic charts take the first rows of one export table with a single frequency, measure and unit: here monthly values in million AMD from section 50. The time axis uses period end dates, and the axis title is the unit label from `dim_unit`."""),
    ("analytical", """## 12. Analytical accounts of the CBA

Section 198 provides monthly analytical accounts. The example again uses individual exported rows and preserves original period labels and value-level JSON lineage."""),
    ("loans", """## 13. Commercial bank loans by sector

Section 151 demonstrates a financial intermediation dataset. Selecting one series per line avoids adding values across sectors or currencies."""),
    ("deposits", """## 14. Commercial bank deposits by sector

Section 152 is the deposits counterpart. Loans and deposits can be explored with the same generic schema while retaining their distinct dataset identifiers."""),
    ("banking", """## 15. Banking-system balance indicators

Section 60 contains financial-institution indicators. The longest series are chosen only for demonstration, not because they are economically more important."""),
    ("bop", """## 16. Balance of payments: current and capital accounts

Section 273 exports the complete balance of payments. Section 275 (financial account) publishes a byte-identical file, so it is linked through `dim_dataset.duplicate_of` instead of being normalized twice. The source labels say only USD; a cross-check with section 39 shows that values are in million USD (`dim_series.unit_basis`). Dates are period end dates."""),
    ("iip", """## 17. International investment position

Section 187 publishes the international investment position. Its asset rows are not labelled as assets: the inferred hierarchy (`v_series_hierarchy`) places direct, portfolio and other investment, financial derivatives and reserve assets under total assets, and the chart stacks these components, which add up to the total."""),
    ("debt", """## 18. Gross external debt positions

Section 35 is queried independently so its source units and row definitions remain visible. Use the original linked methodology documents for sector and instrument definitions."""),
    ("trade", """## 19. Export and import of goods

Section 43 provides external trade series. The chart displays individual exported rows without imposing a common economic transformation."""),
    ("reserves", """## 20. International reserves

Section 51 contains monthly international reserves. Section 245 publishes the identical export and is marked as its duplicate. Related reserve sections remain separate where the portal publishes different templates or frequencies."""),
    ("remittances", """## 21. Personal remittances

Section 39 contains balance-of-payments remittance inflows. Money-transfer sections based on banking channels are separate sources and should not be summed with this series. The second chart shows inflows through Armenian banks by sending country for the latest year, from the section 194 workbook."""),
    ("exchange", """## 22. Real and nominal effective exchange rates

Section 229 contains effective exchange-rate measures. Index direction and base period must be checked in the source labels and methodology before interpretation."""),
    ("interest", """## 23. CBA financial-market interest rates

Section 219 demonstrates interest-rate operations. Different instruments and maturities remain separate rows; no attempt is made to average them."""),
    ("exchange_rates", """## 24. AMD exchange rates

Section 227 publishes official exchange rates only as a workbook. Its four sheets (monthly and annual, end of period and period average) are normalized into one series per currency, with units such as AMD per US dollar; the Iranian rial is quoted per 100 rials. Armenian labels come from the Armenian workbook, whose series are matched to the English ones by equal values. The second chart shows the daily average AMD/USD rate formed in the foreign exchange market, which only the Armenian monthly Statistical overview (section 261) publishes; its editions are merged into one daily series from December 2024."""),
    ("market_rates", """## 25. Interest rates of commercial banks

The section 221 workbooks contain the bank reference rate, deposit and lending rates of commercial banks by maturity and currency, government securities yields, financial-market rates by sector and loan rates of credit organizations. The chart compares the average AMD lending and deposit rates with the bank reference rate, selected by their stable `series_id`. Monthly volumes of new loans and deposits and the distribution of their rates by sector, currency and maturity come from a workbook with one block per month. The second chart shows the daily turnover-weighted AMD REPO rate from `v_repo_daily`."""),
    ("gdp", """## 26. GDP growth by expenditure component

Sections 28 and 297 publish GDP by production (NACE 2) and by expenditure as annual and quarterly workbooks: current prices in million AMD, structure in percent of the total, real growth to the same period of the previous year (index, previous period = 100) and chain-linked volume indices (2015 = 100). The chart shows quarterly real growth, `value - 100`, of GDP and three expenditure components."""),
    ("workbooks", """## 27. Linked workbook preservation

Many older and specialized publications exist only as XLS or XLSX with heterogeneous layouts. Every non-empty cell is stored by file, sheet and coordinates. This lossless document layer is distinct from normalized observations; only the workbook tables declared in `workbook_series.py` (sections 24–26) and the Statistical overview tables declared in `bulletin.py` are also normalized into series, and `meta_workbook_table` records their outcome."""),
    ("cells", """## 28. Inspect raw workbook cells

The example selects a workbook with textual and numeric cells, then displays its first populated rows. `meta_file` supplies the source URL and checksum; `meta_sheet` supplies extraction accounting."""),
    ("pdf", """## 29. PDF page inventory

Complete extracted page text is stored for collected PDFs, including methodology and statistical publications. Original PDF bytes remain in `data/raw/files` and in the two vendored projects."""),
    ("pdf_text", """## 30. Trilingual Armenian PDF text

Significant Armenian narrative, headings, captions and notes are extracted into `pdf_text_unit` and translated locally. Numeric-only pages remain available in `raw_pdf_page` but are not sent to the language model."""),
    ("translation", """## 31. Translation coverage and provenance

Official English labels are distinguished from model-produced English and Russian. Required coverage covers analytical labels, notes and methodology; full PDF/workbook prose remains available in Armenian. All machine outputs are marked unreviewed. Persistent memories make rebuilds offline and prevent repeated model calls."""),
    ("quality", """## 32. Quality checks

`ERROR` blocks database replacement; `WARN` makes a source or translation problem visible. Extraction failures, download failures and cross-language numeric mismatches have separate checks."""),
    ("lineage", """## 33. Trace an analytical value to its source

The lineage view joins generic and specialist provenance. A generic value links to English and Armenian JSON representations; specialist values link to their original JSON/XML/XLSX records. URLs and checksums support direct verification."""),
    ("custom", """## 34. Adapt the queries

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
def generic(section, frequency, measure='value', n=3):
    # The first n rows of one export table that share frequency, measure and unit.
    return q('''
        WITH candidates AS (
            SELECT * FROM dim_series
            WHERE dataset_id = $dataset AND frequency = $frequency AND measure_code = $measure
        ), first_unit AS (
            SELECT unit_code FROM candidates ORDER BY table_index, row_index LIMIT 1
        ), selected AS (
            SELECT c.series_id, c.label_{lang} AS series, c.table_index, c.row_index, c.unit_code
            FROM candidates c JOIN first_unit USING (unit_code)
            ORDER BY c.table_index, c.row_index LIMIT $n
        )
        SELECT sel.series_id, sel.series, u.label_{lang} AS unit, o.period_date, o.value * o.scale_factor AS value, o.value_status
        FROM observation o JOIN selected sel USING (series_id) JOIN dim_unit u USING (unit_code)
        ORDER BY sel.table_index, sel.row_index, o.period_date
    '''.format(lang=LANG), dataset=f'cba_{section}', frequency=frequency, measure=measure, n=n)
def plot_generic(section, title, frequency, measure='value', n=3, steps=False):
    frame = generic(section, frequency, measure, n)
    assert not frame.empty, f'No {frequency} {measure} series in section {section}'
    frame['period_date'] = pd.to_datetime(frame['period_date'])
    # Zeros at series edges are usually placeholders for uncompiled periods: draw them as gaps.
    frame.loc[frame['value_status'] != 'reported', 'value'] = float('nan')
    fig, ax = plt.subplots()
    for series_id, group in frame.groupby('series_id', sort=False):
        ax.plot(group['period_date'], group['value'], label=group['series'].iloc[0] or series_id,
                drawstyle='steps-post' if steps else 'default')
    ax.legend()
    ax.set_title(title)
    ax.set_xlabel('')
    ax.set_ylabel(frame['unit'].iloc[0])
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
    SELECT dataset_id, dataset_{lang} AS dataset, series_id, series_{lang} AS series,
           frequency, comparison_code, unit_code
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
ax.set_title(T['price_history']); plt.show(); plt.close('all')
frame = q('''
    SELECT o.period_date, split_part(s.label_{lang}, ' / ', 2) AS answer, o.value
    FROM observation o JOIN dim_series s USING (series_id)
    WHERE s.table_key = 'inflation_expectations/households' AND s.label_en LIKE 'Table 1.2%'
    ORDER BY s.row_index, o.period_date
'''.format(lang=LANG))
shares = frame.pivot(index='period_date', columns='answer', values='value')[list(frame['answer'].unique())]
ax = shares.plot.area(stacked=True, linewidth=0)
ax.set_xlabel(''); ax.set_ylabel('%'); ax.legend(fontsize=8, loc='upper left', bbox_to_anchor=(1, 1))
ax.set_title(T['inflation_expectations']); plt.show(); plt.close('all')""",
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
    ) SELECT series_id, label, period_date, value AS change_pct FROM ranked WHERE rn = 1
'''.format(lang=LANG))
display(frame)
ax = frame.plot.barh(x='label', y='change_pct', legend=False); ax.invert_yaxis(); ax.set_xlabel('%')
plt.show(); plt.close('all')""",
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
    "monetary": "plot_generic(50, T['monetary'], 'monthly')",
    "analytical": "plot_generic(198, T['analytical'], 'monthly')",
    "loans": "plot_generic(151, T['loans'], 'monthly')",
    "deposits": "plot_generic(152, T['deposits'], 'monthly')",
    "banking": "plot_generic(60, T['banking'], 'monthly')",
    "bop": "plot_generic(273, T['bop'], 'quarterly')",
    "iip": """frame = q('''
    SELECT o.observation_date, h.label_{lang} AS component, o.value_in_unit AS value
    FROM v_series_hierarchy h
    JOIN dim_series p ON p.series_id = h.parent_series_id
    JOIN v_observation o ON o.series_id = h.series_id
    WHERE p.dataset_id = 'cba_187' AND p.frequency = 'quarterly' AND p.label_en = 'Assets, USD' AND h.breakdown = 1
    ORDER BY h.row_index, o.observation_date
'''.format(lang=LANG))
frame['component'] = frame['component'].str.rsplit(', ', n=1).str[0]
assets = frame.pivot(index='observation_date', columns='component', values='value')[list(frame['component'].unique())]
ax = assets.clip(lower=0).plot.area(stacked=True, linewidth=0)
ax.set_xlabel(''); ax.legend(fontsize=8, loc='upper left')
ax.set_title(T['iip']); plt.show(); plt.close('all')""",
    "debt": "plot_generic(35, T['debt'], 'quarterly')",
    "trade": "plot_generic(43, T['trade'], 'monthly')",
    "reserves": "plot_generic(51, T['reserves'], 'monthly')",
    "remittances": """plot_generic(39, T['remittances'], 'quarterly')
frame = q('''
    WITH countries AS (
        SELECT o.period_date, split_part(s.label_{lang}, ' / ', 1) AS country, o.value / 1000 AS million_usd
        FROM observation o JOIN dim_series s USING (series_id)
        WHERE s.table_key = 'money_transfers_by_country/annual/thousand_usd' AND s.label_en LIKE '% / Inflow'
          AND s.label_en NOT LIKE '%non-commercial%' AND s.label_en NOT LIKE 'Total /%' AND s.label_en NOT LIKE 'Others /%'
    )
    SELECT country, million_usd FROM countries
    WHERE period_date = (SELECT max(period_date) FROM countries)
    ORDER BY million_usd DESC LIMIT 10
'''.format(lang=LANG))
ax = frame.plot.barh(x='country', y='million_usd', legend=False); ax.invert_yaxis(); ax.set_ylabel('')
ax.set_title(T['remittances_countries']); plt.show(); plt.close('all')""",
    "exchange": "plot_generic(229, T['exchange'], 'monthly', 'base_index')",
    "interest": "plot_generic(219, T['interest'], 'irregular', steps=True)",
    "exchange_rates": """frame = q('''
    SELECT s.label_{lang} AS currency, o.period_date, o.value, u.label_{lang} AS unit
    FROM observation o JOIN dim_series s USING (series_id) JOIN dim_unit u USING (unit_code)
    WHERE s.dataset_id = 'cba_227' AND s.frequency = 'monthly' AND s.measure_code = 'period_average'
      AND s.unit_code IN ('amd_per_usd', 'amd_per_eur', 'amd_per_rub')
    ORDER BY s.row_index, o.period_date
'''.format(lang=LANG))
fig, axes = plt.subplots(1, 3, figsize=(14, 4))
for ax, (currency, group) in zip(axes, frame.groupby('currency', sort=False)):
    ax.plot(pd.to_datetime(group['period_date']), group['value'])
    ax.set_title(currency); ax.set_ylabel(group['unit'].iloc[0])
fig.suptitle(T['exchange_rates']); fig.tight_layout(); plt.show(); plt.close('all')
daily = q('''
    SELECT o.period_date, o.value FROM observation o JOIN dim_series s USING (series_id)
    WHERE s.table_key = 'statistical_overview/5.17' ORDER BY o.period_date
''')
ax = daily.plot(x='period_date', y='value', legend=False)
ax.set_xlabel(''); ax.set_title(T['daily_rate']); plt.show(); plt.close('all')""",
    "market_rates": """series = ['cba_221_m_val_cec786d6a2', 'cba_221_m_val_c7cdae791a', 'cba_221_m_val_da5eb2d354']
frame = q('''
    SELECT s.series_id, s.label_{lang} AS series, o.period_date, o.value
    FROM observation o JOIN dim_series s USING (series_id)
    WHERE list_contains($series, s.series_id) AND o.value_status = 'reported'
    ORDER BY s.series_id, o.period_date
'''.format(lang=LANG), series=series)
fig, ax = plt.subplots()
for series_id in series:
    group = frame[frame['series_id'] == series_id]
    ax.plot(pd.to_datetime(group['period_date']), group['value'], label=group['series'].iloc[0])
ax.legend(fontsize=8); ax.set_ylabel('%'); ax.set_title(T['market_rates']); plt.show(); plt.close('all')
frame = q("SELECT operation_date, rate_weighted_average FROM v_repo_daily WHERE currency = 'AMD' ORDER BY operation_date")
ax = frame.plot(x='operation_date', y='rate_weighted_average', legend=False)
ax.set_xlabel(''); ax.set_ylabel('%'); ax.set_title(T['repo_rate']); plt.show(); plt.close('all')""",
    "gdp": """series = ['cba_297_q_yoy_d4c3ad279d', 'cba_297_q_yoy_b241ee46b9', 'cba_297_q_yoy_8bbb9aedb8', 'cba_297_q_yoy_385820c082']
frame = q('''
    SELECT s.series_id, s.label_{lang} AS series, o.period_date, o.value - 100 AS growth
    FROM observation o JOIN dim_series s USING (series_id)
    WHERE list_contains($series, s.series_id) AND o.value_status = 'reported'
    ORDER BY s.series_id, o.period_date
'''.format(lang=LANG), series=series)
fig, ax = plt.subplots()
for series_id in series:
    group = frame[frame['series_id'] == series_id]
    ax.plot(pd.to_datetime(group['period_date']), group['growth'], label=group['series'].iloc[0])
ax.axhline(0, color='grey', linewidth=0.8); ax.legend(fontsize=8); ax.set_ylabel('%')
ax.set_title(T['gdp']); plt.show(); plt.close('all')""",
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
    SELECT s.series_id, s.label_{lang} AS series, s.frequency, s.measure_code,
           s.unit_code, u.label_{lang} AS unit, s.unit_basis
    FROM dim_series s LEFT JOIN dim_unit u USING (unit_code)
    WHERE s.dataset_id = $dataset ORDER BY s.table_index, s.row_index
'''.format(lang=LANG), dataset=f'cba_{section}')
con.close()""",
}

CHART_TITLES = {
    "price_history": "CPI, year-over-year change (%)",
    "inflation_expectations": "Households' expected price change over the next 12 months (% of respondents)",
    "property_index": "Residential property price index, 2018=100",
    "monetary": "Monetary aggregates",
    "analytical": "Analytical accounts of the CBA, monthly",
    "loans": "Commercial bank loans by sector",
    "deposits": "Commercial bank deposits by sector",
    "banking": "Banking-system balance indicators",
    "bop": "Balance of payments: current account",
    "iip": "International investment position: components of assets (million USD)",
    "debt": "Gross external debt positions",
    "trade": "Export and import of goods",
    "reserves": "International reserves",
    "remittances": "Personal remittance inflows",
    "remittances_countries": "Inflows through Armenian banks by sending country, latest year (million USD)",
    "exchange": "Effective exchange rates",
    "interest": "CBA financial-market interest rates",
    "exchange_rates": "AMD exchange rates, monthly average",
    "daily_rate": "Average AMD/USD rate in the foreign exchange market, daily",
    "market_rates": "Average AMD interest rates of commercial banks (%)",
    "repo_rate": "Daily AMD REPO rate, turnover-weighted (%)",
    "gdp": "Real growth of GDP and expenditure components, year over year (%)",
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
