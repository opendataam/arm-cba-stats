# Data quality and interpretation

## Automated checks

The build checks the expected 1,940 canonical observations and 28 series, all 18 source files, two source links per observation, exact English/Armenian numeric equality, exact equality of all 1,940 official JSON, XML and XLSX values, complete numeric-cell mapping, quarter-end dates, non-negative transaction totals, ten methodology weights and PDF text extraction.

The current snapshot passes all structural and cross-language checks with zero unmapped numeric cells and zero unequal language pairs. Numeric comparisons allow an absolute tolerance of `1e-9` solely for decimal serialization differences between file formats. Translation coverage is checked separately. The initial build may warn about missing translations; the final build must have complete coverage.

## Source conventions

The complete export contains blank-free numeric data areas. Calculation sheets have different starting dates because growth rates require earlier comparison periods. Base-index and native-value sheets start in 2018Q1; year-on-year sheets start in 2019Q1.

Although source price-index headers include `(%)`, base-index observations are levels with 2018 = 100. Percentage changes remain percentages: 15.0 means 15.0%, not 0.15. Methodology weights are the exception and are explicitly stored as fractions.

## Derived values

Notebooks derive average value per transaction as total transaction value divided by transaction count, multiplied by 1,000 to convert billion AMD to million AMD. This is an average across transactions, not a quality-adjusted price, median price or price per square metre. It can change because of market composition as well as prices.

Do not add Yerevan sub-strata to outside-Yerevan values and compare them to national totals without checking coverage. Some source aggregates overlap by design, and not every aggregate has the same geographic detail.

## PDF extraction

PDF narrative is extracted with `pypdf`. Full page text is preserved, including chart labels. The significant-unit filter excludes long runs of axis values but retains narrative, captions and tables. Chart lines are not converted into extra observations when the official workbook already supplies the underlying series.

Machine translations can contain terminology or grammar errors, especially in mathematical notation and long methodological paragraphs. Prompt-echo prefixes and missing target scripts are checked automatically, but semantic accuracy still requires review. The Armenian source is authoritative. Use `translation.reviewed` and the overrides file for terminology governance.

## Known scope limits

The live page links only five quarterly report periods in each language. Earlier reports are not inferred or downloaded from guessed URLs. The CPI line shown in a report chart is not present in the RPPI workbook and is not reconstructed from chart pixels. The database therefore contains the CPI chart caption and raw PDF text, not a synthetic CPI time series.
