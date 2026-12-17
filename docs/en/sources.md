# Sources and collection scope

The root source is the [CBA statistics portal](https://www.cba.am/en/statistics). Discovery recursively follows same-host links under `/en/statistics` and `/hy/statistics`, including intermediate dataset lists. Price statistics (section 27) and residential property statistics (section 277) are not downloaded again: their existing repositories and quality-checked databases are vendored and imported.

## Snapshot accounting

| Metric | Count |
|---|---|
| Pages | 352 |
| Files | 467 |
| Exports | 256 |
| Documents | 211 |
| Observations | 855184 |
| Generic | 839985 |
| Series | 11360 |
| Cells | 2282448 |
| Pdf Pages | 2468 |
| Word Units | 963 |
| Translations | 25817 |

Every page and file has a stable identifier, original URL, retrieval timestamp, local path and SHA-256 where available. `meta_file_page` retains every page that links a document. `collection.json`, `files.json`, `pages.json`, `fetch_summary.json` and `integrations.json` are the machine-readable manifests.

The collection includes complete XLSX, JSON and XML exports where offered, plus linked legacy XLS, XLSX, PDF, DOC and DOCX publications. Original bytes are retained even when a parser cannot interpret a legacy or damaged file. Failures are never silently dropped. When the live link to `PRESS_RELEASE_2025Q2.pdf` failed, the identical publication was collected from the official `old.cba.am` archive; `requested_url` preserves the original live-site address. The two section-108 XLSX endpoints remain source-side HTTP 500 failures, while their JSON and XML data are collected.
