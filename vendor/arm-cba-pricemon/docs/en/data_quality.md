# Data quality and interpretation

Run checks with:

```bash
PYTHONPATH=src .venv/Scripts/python.exe -m arm_cba_pricemon qc
```

`ERROR` blocks replacement of the working DuckDB. `WARN` marks an unresolved non-fatal issue, such as missing translations in the deliberate initial pre-translation build. The final snapshot has all checks `OK`.

## Verified properties

- Six complete exports and two HTML pages match catalog byte sizes and SHA-256 hashes.
- 13,259 canonical observations each have exactly six source representations.
- Every source file contains the same canonical observation set.
- Armenian and English JSON values are exactly equal after numeric parsing.
- Maximum XLSX/XML serialization difference is approximately `5e-12`; no difference exceeds `1e-8` index points.
- All eight worksheets are parsed; raw cell counts and numeric-cell accounting reconcile exactly.
- All observation dates are month ends and all canonical index values are positive.
- Core series do not occur in unsupported comparison bases.
- All 27 significant Armenian strings have TranslationGemma English and Russian outputs with the current model and prompt version.

## XLSX zero placeholders

The most important source convention is the XLSX zero fill. For dates before a series starts, or for a not-yet-published month, the workbook writes numeric zero. JSON and XML omit the date/value pair.

There are **28,018** such zero cells across the two workbooks. Treating them as observations would create false `-100%` changes. The parser therefore:

1. creates canonical observations only from date/value keys present in JSON;
2. links the corresponding non-placeholder XLSX cells to those observations;
3. stores zero-only, non-canonical cells in `qc_xlsx_placeholder_zero` and the lossless raw-cell table;
4. fails on any non-zero XLSX value that cannot be mapped to a canonical observation.

`meta_sheet.numeric_cells = parsed_observations + placeholder_zeros` is enforced for every worksheet.

## Known source characteristics

- Headline CPI, broad groups and their available comparisons extend through **November 2026**. The two core series currently end in **October 2026**. This is why latest dates must be selected per series, not from one global maximum.
- COICOP divisions begin in January 2017. The cumulative Communication series has no January 2017 value, while the other cumulative divisions do. It remains missing; no interpolation is applied.
- Core inflation is not published in the previous-December and cumulative export sections. This is a source-layout constraint, not a parser omission.
- December-over-December inflation differs from annual-average inflation. The cumulative comparison is also a distinct average-based concept and should not be summed with monthly indices.
- Early 1993–1994 high-inflation observations are genuine source values and can dominate chart scales. They are not winsorized or smoothed.
- XLSX worksheet names are truncated; full section titles and stable comparison codes are used instead.

## Revisions and completeness

The raw snapshot contains current complete exports, not historical vintages. A later `collect` may update a source file and checksum; there is no automatic revision-dimension or vintage comparison. Use version control or separate dated snapshots if revision analysis is required.

The parser checks exact English labels and aborts on a new unknown indicator. This is intentional: a future CBA layout change requires an explicit stable-code mapping and documentation update rather than silent data loss.

## Translation quality

Translations are machine-produced and `reviewed = false` by default. The local client checks for empty/corrupted output, prompt leakage, retained Armenian text and missing Cyrillic in Russian. Official English labels supply terminology context, and targeted glossary notes disambiguate core inflation, Communication, cumulative periods and alcoholic beverages.

These checks reduce common failure modes but do not replace expert review. Curated corrections belong in `data/translations/overrides.csv`; they take precedence and are marked as manual overrides. Numeric quality checks are independent of translation quality.
