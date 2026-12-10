# Sources and collection

## Publisher and scope

The source is the Central Bank of Armenia's [Price statistics](https://www.cba.am/en/statistics/price-statistics/27) page ([Armenian version](https://www.cba.am/hy/statistics/price-statistics/27)). The embedded statistic has ID 22 and category ID 27. The page attributes the CPI to the Statistical Committee of the Republic of Armenia.

This section is an interactive statistical dataset, not a PDF/document archive. Its **Export all data** action offers XLSX, JSON and XML. The collector preserves every offered format in both available page languages. It also preserves both HTML pages because they contain comparison labels, period labels and the source note.

## Raw files

| local path | contents |
|---|---|
| `data/raw/pages/en.html` | English page, comparison options and source attribution |
| `data/raw/pages/hy.html` | Armenian page and original significant strings |
| `data/raw/files/price_statistics_en.xlsx` | four-sheet English workbook |
| `data/raw/files/price_statistics_hy.xlsx` | four-sheet Armenian workbook |
| `data/raw/files/price_statistics_en.json` | canonical full-precision English values |
| `data/raw/files/price_statistics_hy.json` | Armenian values and labels |
| `data/raw/files/price_statistics_en.xml` | English XML representation |
| `data/raw/files/price_statistics_hy.xml` | Armenian XML representation |

Export URLs follow this pattern; XLSX is the default when `extension` is absent:

```text
https://www.cba.am/{en|hy}/statistics/price-statistics/27/export-all/?extension={xlsx|json|xml}
```

`data/catalog/pages.json`, `files.json` and `manifest.json` record source URLs, original download filenames, media types, retrieval timestamps, byte sizes and SHA-256 hashes. The build refuses to parse a local file whose size or hash differs from its catalog entry.

## Document structures

### JSON

The root object has four keys, one per comparison base. Each value is a list of indicator records:

- previous period: 18 indicator records;
- same period previous year: 18;
- previous December: 16 (the two core series are not present);
- cumulative same period previous year: 16.

A record contains one label field (`Indicators` or `Ցուցանիշի անվանում`) and date keys such as `2026-11-30`. Missing observations are absent keys, not zero values. English JSON supplies the canonical numeric value because it retains full source precision.

### XLSX

Each workbook has four worksheets. Worksheet names are truncated to Excel's 31-character limit, so stable comparison codes are assigned by sheet order and checked against the full title in cell `A1`.

- Row 1: full section title;
- Row 2: `Indicators` and the 18 or 16 indicator labels in columns;
- Rows 3 onward: month-end date in column A and index values in the remaining columns.

Unlike JSON/XML, XLSX writes `0` in unavailable cells. These are technical placeholders, not observed deflation of 100%. All non-empty cells are preserved, and placeholders are separately identified.

### XML

The root contains 68 repeated record nodes (18 + 18 + 16 + 16). The first child is the indicator label; subsequent children encode dates in tag names such as `_2026-11-30`. XML decimal serialization can differ slightly from JSON floating-point text, so the lineage table retains each representation and its difference from canonical JSON.

## Indicators and comparisons

The parser assigns stable codes from exact English labels, not worksheet positions alone. An unknown English label aborts the build rather than silently misclassifying a new series. Armenian and English sections must have matching row counts and date sets. COICOP divisions use stable codes `coicop_01` through `coicop_12`; the other families are `headline`, `core` and `broad_group`.

Comparison calculation IDs come from the page options: 5 (previous period), 7 (year-ago period), 6 (previous December) and 15 (cumulative year-ago period). All series are monthly and use month-end observation dates.

## Refresh behavior

`collect` keeps a file only when its existing local size and SHA-256 match the catalog. Use `collect --force` to retrieve all files again. The collector validates XLSX ZIP members, JSON's four sections and XML's non-empty root before replacing the raw file. The current snapshot stores the latest complete exports; it does not create a revision archive by itself.
