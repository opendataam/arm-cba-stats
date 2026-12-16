# Data quality and interpretation

`qc_summary` is regenerated on every build. `ERROR` prevents replacement of the working database. `WARN` identifies a source or translation issue that must be visible rather than silently discarded. Run `make qc` for the current results.

File checksums and sizes are verified before every build. Generic English and Armenian JSON values are linked at observation level and differences above `1e-8` are reported. Integrated source databases must have no `ERROR` rows in their own `qc_summary` before import.

## Comparing series

Do not compare values solely because they share a date. Filter by `frequency`, `comparison_code` and `unit_code` before comparing or plotting series. Do not sum indices or mix monthly, quarterly and annual periodicities. A missing observation is not zero.

## Zeros at series edges

CBA exports write 0 both for true zeros and for periods before or after an indicator was compiled, such as BPM6 balance-of-payments items before 2013. `observation.value_status` flags zero runs at the start (`leading_zero`) or end (`trailing_zero`) of a series and series that are entirely zero (`all_zero_series`). Treat them as missing for growth rates, averages and charts unless a true zero is known. Zeros inside a series keep the status `reported`. Raw workbook zeros remain source values.

## Units

Units are taken from the English or Armenian row label when it states both scale and unit. For sections whose labels state only a currency, `data/metadata/unit_rules.csv` assigns the scale with written evidence: `cross_check` means equality with a labelled series of another section, `inferred` means magnitude evidence. Check `dim_series.unit_basis` and `unit_note` before relying on an inferred scale. The quality checks report series without a unit, unknown unit codes, byte-identical exports normalized twice and duplicate keys in `v_observation`.

## Scale breaks and identical labels

CBA occasionally changes the scale of a series without changing its label. Sections 55 and 337 publish their thousand-AMD volume rows in million AMD before January 2017 and January 2012 respectively, which appears as a thousandfold jump. `data/metadata/scale_breaks.csv` documents such periods with evidence, `observation.scale_factor` records the correction and `v_observation.value_in_unit` applies it; `value` stays as published. The `unexplained_scale_breaks` check reports any other stable thousandfold level shift. Some source tables repeat a row label, and some sections publish the same label in several tables; `table_key` separates the tables, and `series_label_collisions` counts the remaining identical labels within one table, which only `series_id` and `row_index` tell apart.

## Statistical overview editions

The Statistical overview window is short: most series cover December 2024 to September 2026, and the tables of main indicators give only the previous and the current month of each edition, so their series start in July 2025. Three table editions are rejected because their values are shifted against the labels or a part is headed with the wrong year (table 8.2 in August 2026, 8.6 in November 2025 and 5.16 in January 2026); `meta_workbook_table.error` names them. From January 2026 the income and expense rows of table 8.4 (credit organizations) are filled in thousand AMD although the unit row reads million AMD; a declared scale rule sets `observation.scale_factor` for them, and the `bulletin_scale_conflicts` check reports any other thousandfold difference between editions. `bulletin_revisions` counts observations revised between editions, such as the number of paper payment orders, which was redefined from the October 2025 edition. Table 6.5 (non-performing assets by sector) is not normalized because its date headers skip months and contain invalid dates.

## Hierarchy and sums

The inferred hierarchy is only as complete as the source arithmetic. A breakdown is accepted when the aggregate equals the sum of its components in at least 80% of the checked periods; `series_breakdown` shows how many periods match, and the `series_hierarchy` check counts breakdowns that do not add up in every period, such as the analytical accounts of the CBA, whose totals differ from their components in some months. Rows of an incomplete breakdown (two of several insurance services), memorandum and supplementary items stay without a parent, and non-additive measures (rates, indices, shares) have no hierarchy. Sum only the components of one breakdown, respect `hierarchy_sign`, and exclude aggregates before summing the rows of a table.

## Workbook series

Workbook series are produced only for declared tables and fail visibly: `meta_workbook_table` and the `workbook_tables` check report a missing file, a sheet whose title no longer confirms the declared unit, or a period that cannot be parsed. Values from the English and Armenian workbooks are compared cell by cell in `cross_language_value_mismatch`; the financial-market workbook currently differs between the two language versions in a few cells. The monthly blocks of `14_Deposit_and_lending_rates` give new loan and deposit volumes in thousands of the row currency and the minimum, weighted average and maximum rate and its standard deviation by sector, currency and maturity. Rate statistics of a month without volume are not stored, and series are keyed by their position in the block because one Armenian block stores its labels in legacy ArmSCII-8 encoding. In the money-transfer workbooks, the 'annual in AMD' sheet of section 194 is labelled thousand USD but holds million AMD, so its unit is declared with `unit_basis = 'cross_check'`; Armenian month names with typos are matched approximately; and the Armenian annual sheet assigns 5.25 million AMD differently between Lebanon and other countries in one year. The loans-by-sector workbook of section 233 changed its data source in July 2023, as its own footnote states. Section 299 (GDP by income approach) links the production-approach workbook, so the income approach exists only in the historical SNA 1993 workbooks of section 307 (2003–2013), where each year heads a group of income components. Section 307 tables are separate series from the current SNA 2008 tables of sections 28 and 297; do not splice them without checking the methodology.

## Translations

The Russian labels of all generic series and the Russian names of sections and workbook tables are reviewed and stored in `data/translations/overrides.csv`; balance-of-payments, investment-position and external-debt labels are composed from the Russian terms of the IMF Balance of Payments Manual, sixth edition (BPM6). Other machine translations, such as page and file titles, notes and prose, are not human-reviewed. Official English source text takes precedence over generated English. The Armenian original remains the authoritative field for translation review.
