# Sources and collection scope

## Publisher

The source is the Central Bank of Armenia (CBA). The main section is [Residential Property Price Index](https://www.cba.am/en/statistics/residential-property-price-index/277), with the corresponding [Armenian page](https://www.cba.am/hy/statistics/residential-property-price-index/277). The supplied `/2777` URL returned 404; collection uses the live `/277` section and records this correction in metadata.

The [methodology page](https://www.cba.am/en/statistics/real-sector/225) also links an unrelated core-inflation document. That document is deliberately excluded: the collector accepts only RPPI methodology and quarterly-report links.

## Collected objects

The snapshot contains four HTML pages and 18 files:

- complete XLSX, JSON and XML exports in English and Armenian;
- five English and five Armenian quarterly PDF reports, 2025Q3 through 2026Q3;
- one English and one Armenian RPPI methodology PDF.

The workbook parser uses the complete XLSX exports. JSON and XML are retained as alternative official representations with checksums. The database does not combine values from different formats.

## Time coverage and indicators

Quarterly observations cover 2018Q1–2026Q3. There are 28 logical indicators: ten price-index series, nine transaction-count series and nine transaction-value series. The calculation modes are base index, quarter-on-quarter change, year-on-year change, cumulative year-on-year change and native value.

Geographies are Armenia, Yerevan, outside Yerevan and five Yerevan sub-strata: Center, East, North, South and West. Not every property type is available for every geography; the source layout is preserved rather than filled with invented values.

## Methodology summary

The methodology describes a hedonic time-dummy model using registered transactions from the Cadastre Committee of the Republic of Armenia. It documents quality adjustments, data cleaning, rolling four-quarter windows, stratification and Laspeyres-type aggregation. The first reference year is 2018, with a new base year planned every five years.

Figure 2 reports weights for 2025. Those ten values are normalized into `methodology_weight` as fractions. The complete methodology remains available in both languages in `raw_pdf_page`; Armenian narrative and table blocks are translated in `pdf_text_unit`.

## Provenance and reproducibility

`data/catalog/pages.json` and `files.json` record URLs, collection timestamps, local paths, sizes and SHA-256 checksums. Every build verifies file sizes and hashes before parsing. Original files are never edited.

Each canonical observation has exactly two `observation_source` rows, one for English and one for Armenian. Both retain workbook, sheet, row, column, cell reference and unmodified numeric value. PDF pages retain their original file and page number.
