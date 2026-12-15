# Data quality and interpretation

`qc_summary` is regenerated on every build. `ERROR` prevents replacement of the working database. `WARN` identifies a source or translation issue that must be visible rather than silently discarded. Run `make qc` for the current results.

File checksums and sizes are verified before every build. Generic English and Armenian JSON values are linked at observation level and differences above `1e-8` are reported. Integrated source databases must have no `ERROR` rows in their own `qc_summary` before import.

Do not compare values solely because they share a date. Inspect dataset, series label, specialist comparison basis and unit. Do not sum indices or mix monthly, quarterly and annual periodicities. A missing observation is not zero. Raw workbook zeros remain source values and are not generally treated as missing in the generic layer.

Machine translations are not human-reviewed. Official English source text takes precedence over generated English. The Armenian original remains the authoritative field for translation review.
