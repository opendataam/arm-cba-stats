# Data quality and interpretation

`qc_summary` is regenerated on every build. `ERROR` prevents replacement of the working database. `WARN` identifies a source or translation issue that must be visible rather than silently discarded. Run `make qc` for the current results.

File checksums and sizes are verified before every build. Generic English and Armenian JSON values are linked at observation level and differences above `1e-8` are reported. Integrated source databases must have no `ERROR` rows in their own `qc_summary` before import.

## Comparing series

Do not compare values solely because they share a date. Filter by `frequency`, `comparison_code` and `unit_code` before comparing or plotting series. Do not sum indices or mix monthly, quarterly and annual periodicities. A missing observation is not zero.

## Zeros at series edges

CBA exports write 0 both for true zeros and for periods before or after an indicator was compiled, such as BPM6 balance-of-payments items before 2013. `observation.value_status` flags zero runs at the start (`leading_zero`) or end (`trailing_zero`) of a series and series that are entirely zero (`all_zero_series`). Treat them as missing for growth rates, averages and charts unless a true zero is known. Zeros inside a series keep the status `reported`. Raw workbook zeros remain source values.

## Units

Units are taken from the English or Armenian row label when it states both scale and unit. For sections whose labels state only a currency, `data/metadata/unit_rules.csv` assigns the scale with written evidence: `cross_check` means equality with a labelled series of another section, `inferred` means magnitude evidence. Check `dim_series.unit_basis` and `unit_note` before relying on an inferred scale. The quality checks report series without a unit, unknown unit codes, byte-identical exports normalized twice and duplicate keys in `v_observation`.

## Translations

Machine translations are not human-reviewed. Official English source text takes precedence over generated English. The Armenian original remains the authoritative field for translation review.
