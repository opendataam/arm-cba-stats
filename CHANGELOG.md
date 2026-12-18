# Changelog

All notable changes to this project are documented in this file. The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Data releases are tagged `data-` and the date the CBA statistics portal was catalogued; their files are published in [GitHub Releases](https://github.com/opendataam/arm-cba-stats/releases).

## [data-2026-12-10] - 2026-12-18

First data release: the Central Bank of Armenia statistics portal as catalogued on 2026-12-10.

### Added

- Recursive collector of the English and Armenian statistics portal: 352 pages and 469 catalogued files, of which 467 were downloaded. The two XLSX exports of section 108 fail at the source; their JSON and XML exports are collected.
- Trilingual DuckDB database with normalized complete exports, the declared workbook tables, the Statistical overview merged over its workbook and PDF editions, REPO and other market operations, an additive series hierarchy and value-level provenance, plus every workbook cell and the extracted text of PDF, DOC and DOCX documents.
- The price and residential property databases of `arm-cba-pricemon` and `arm-cba-propmon`, imported into the `price` and `property` schemas.
- Quality checks for completeness, units and scales, year-to-date flows, implausible values, documented source errors and differences between language versions and between sections.
- Local TranslateGemma translations with reviewed Russian labels; English, Armenian and Russian documentation and executed notebooks.
- `make release`: the verified compressed database, Parquet and raw-source archives, `release.json` and `SHA256SUMS`.

[data-2026-12-10]: https://github.com/opendataam/arm-cba-stats/releases/tag/data-2026-12-10
