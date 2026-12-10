CREATE TABLE meta_language (
    lang VARCHAR PRIMARY KEY,
    site_code VARCHAR,
    name_en VARCHAR NOT NULL,
    name_hy VARCHAR NOT NULL,
    name_ru VARCHAR NOT NULL
);
COMMENT ON TABLE meta_language IS 'Database languages. The CBA source website provides English and Armenian; Russian is translated locally.';

CREATE TABLE meta_page (
    page_id VARCHAR PRIMARY KEY,
    section_id INTEGER,
    lang VARCHAR NOT NULL,
    url VARCHAR NOT NULL,
    requested_url VARCHAR,
    parent_page_id VARCHAR,
    depth INTEGER,
    title VARCHAR,
    fetched_at TIMESTAMPTZ,
    size_bytes BIGINT,
    sha256 VARCHAR,
    local_path VARCHAR,
    status VARCHAR NOT NULL DEFAULT 'ok'
);
COMMENT ON TABLE meta_page IS 'Every recursively discovered CBA statistics HTML page with immutable-source metadata.';

CREATE TABLE meta_file (
    file_id VARCHAR PRIMARY KEY,
    section_id INTEGER,
    lang VARCHAR NOT NULL,
    file_kind VARCHAR NOT NULL,
    format VARCHAR NOT NULL,
    title VARCHAR,
    url VARCHAR NOT NULL,
    requested_url VARCHAR,
    original_filename VARCHAR,
    media_type VARCHAR,
    size_bytes BIGINT,
    sha256 VARCHAR,
    downloaded_at TIMESTAMPTZ,
    local_path VARCHAR NOT NULL,
    status VARCHAR NOT NULL,
    error VARCHAR
);
COMMENT ON TABLE meta_file IS 'All complete data exports and linked documents, including failed-source diagnostics and SHA-256 checksums.';

CREATE TABLE meta_file_page (
    file_id VARCHAR NOT NULL,
    page_id VARCHAR NOT NULL,
    PRIMARY KEY (file_id, page_id)
);
COMMENT ON TABLE meta_file_page IS 'Many-to-many lineage between downloaded files and every CBA page linking them.';

CREATE TABLE meta_sheet (
    file_id VARCHAR NOT NULL,
    sheet_index INTEGER NOT NULL,
    sheet_name VARCHAR NOT NULL,
    source_rows INTEGER NOT NULL,
    source_columns INTEGER NOT NULL,
    n_cells INTEGER NOT NULL,
    numeric_cells INTEGER NOT NULL,
    parse_status VARCHAR NOT NULL,
    error VARCHAR,
    PRIMARY KEY (file_id, sheet_index)
);
COMMENT ON TABLE meta_sheet IS 'Inventory and extraction outcome for every XLSX or legacy XLS worksheet.';

CREATE TABLE raw_xlsx_cell (
    file_id VARCHAR NOT NULL,
    sheet_index INTEGER NOT NULL,
    row_num INTEGER NOT NULL,
    col_num INTEGER NOT NULL,
    cell_ref VARCHAR NOT NULL,
    cell_type VARCHAR,
    value_text VARCHAR,
    value_number DOUBLE,
    value_bool BOOLEAN,
    formula VARCHAR,
    formula_type VARCHAR,
    formula_ref VARCHAR,
    formula_shared_index VARCHAR,
    PRIMARY KEY (file_id, sheet_index, row_num, col_num)
);
COMMENT ON TABLE raw_xlsx_cell IS 'Lossless non-empty cells from every downloaded XLSX and XLS workbook, including formulas where available.';

CREATE TABLE raw_pdf_page (
    file_id VARCHAR NOT NULL,
    page_number INTEGER NOT NULL,
    raw_text VARCHAR NOT NULL,
    n_chars INTEGER NOT NULL,
    n_links INTEGER NOT NULL,
    PRIMARY KEY (file_id, page_number)
);
COMMENT ON TABLE raw_pdf_page IS 'Complete extracted text for every PDF page. Original PDF bytes remain in data/raw/files.';

CREATE TABLE pdf_link (
    file_id VARCHAR NOT NULL,
    page_number INTEGER NOT NULL,
    link_index INTEGER NOT NULL,
    url VARCHAR NOT NULL,
    rectangle VARCHAR,
    PRIMARY KEY (file_id, page_number, link_index)
);
COMMENT ON TABLE pdf_link IS 'Hyperlinks embedded in collected PDF documents.';

CREATE TABLE meta_extraction (
    file_id VARCHAR NOT NULL,
    extractor VARCHAR NOT NULL,
    status VARCHAR NOT NULL,
    n_items BIGINT NOT NULL DEFAULT 0,
    error VARCHAR,
    PRIMARY KEY (file_id, extractor)
);
COMMENT ON TABLE meta_extraction IS 'Parser outcome for every downloaded JSON, XLSX, XLS and PDF source; failures are explicit quality-check items.';

CREATE TABLE raw_document_text (
    file_id VARCHAR NOT NULL,
    unit_index INTEGER NOT NULL,
    raw_text VARCHAR NOT NULL,
    PRIMARY KEY (file_id, unit_index)
);
COMMENT ON TABLE raw_document_text IS 'Ordered text units extracted from linked DOC and DOCX documents.';

CREATE TABLE source_text (
    text_id VARCHAR PRIMARY KEY,
    text_type VARCHAR NOT NULL,
    source_key VARCHAR NOT NULL,
    hy VARCHAR NOT NULL,
    en_official VARCHAR,
    UNIQUE (text_type, source_key)
);
COMMENT ON TABLE source_text IS 'Significant Armenian labels, titles, notes and document text with any official English counterpart.';

CREATE TABLE translation (
    text_id VARCHAR PRIMARY KEY,
    hy VARCHAR NOT NULL,
    en VARCHAR,
    ru VARCHAR,
    en_official VARCHAR,
    method VARCHAR,
    model VARCHAR,
    prompt_version VARCHAR,
    reviewed BOOLEAN NOT NULL DEFAULT FALSE
);
COMMENT ON TABLE translation IS 'Persistent local TranslateGemma outputs. Official English is preserved separately; machine output is not human-reviewed.';

CREATE TABLE dim_dataset (
    dataset_id VARCHAR PRIMARY KEY,
    section_id INTEGER NOT NULL UNIQUE,
    title_hy VARCHAR,
    title_en VARCHAR,
    title_ru VARCHAR,
    source_url VARCHAR NOT NULL,
    integration VARCHAR NOT NULL DEFAULT 'cba_generic'
);
COMMENT ON TABLE dim_dataset IS 'Top-level CBA statistical datasets and the two integrated specialist projects.';

CREATE TABLE dim_series (
    series_id VARCHAR PRIMARY KEY,
    dataset_id VARCHAR NOT NULL,
    table_index INTEGER NOT NULL,
    row_index INTEGER NOT NULL,
    label_hy VARCHAR,
    label_en VARCHAR,
    label_ru VARCHAR,
    label_text_id VARCHAR,
    table_label_hy VARCHAR,
    table_label_en VARCHAR,
    source_metadata VARCHAR,
    UNIQUE (dataset_id, table_index, row_index)
);
COMMENT ON TABLE dim_series IS 'Long-format generic series identified by CBA section, exported table and source row; translated labels are presentation fields.';

CREATE TABLE observation (
    observation_id VARCHAR PRIMARY KEY,
    series_id VARCHAR NOT NULL,
    period_label VARCHAR NOT NULL,
    period_date DATE,
    period_year INTEGER,
    period_month INTEGER,
    period_quarter INTEGER,
    value DOUBLE NOT NULL,
    UNIQUE (series_id, period_label)
);
COMMENT ON TABLE observation IS 'Canonical numeric observations from generic English JSON exports. Published values and units are never rescaled.';

CREATE TABLE observation_source (
    observation_id VARCHAR NOT NULL,
    file_id VARCHAR NOT NULL,
    lang VARCHAR NOT NULL,
    format VARCHAR NOT NULL,
    source_section VARCHAR,
    source_label VARCHAR,
    source_period VARCHAR NOT NULL,
    source_value DOUBLE,
    source_value_text VARCHAR,
    value_difference DOUBLE,
    PRIMARY KEY (observation_id, file_id, source_period)
);
COMMENT ON TABLE observation_source IS 'Value-level lineage from canonical generic observations to English and Armenian JSON representations.';

CREATE TABLE pdf_text_unit (
    text_id VARCHAR PRIMARY KEY,
    file_id VARCHAR NOT NULL,
    page_number INTEGER NOT NULL,
    unit_index INTEGER NOT NULL,
    unit_kind VARCHAR NOT NULL,
    text_hy VARCHAR NOT NULL,
    text_en VARCHAR,
    text_ru VARCHAR,
    translation_status VARCHAR NOT NULL,
    UNIQUE (file_id, page_number, unit_index)
);
COMMENT ON TABLE pdf_text_unit IS 'Significant Armenian PDF narrative, headings, captions and notes translated into English and Russian.';

CREATE TABLE integration_manifest (
    project VARCHAR PRIMARY KEY,
    source_path VARCHAR NOT NULL,
    integrated_path VARCHAR NOT NULL,
    database_path VARCHAR NOT NULL,
    database_sha256 VARCHAR NOT NULL,
    integrated_at TIMESTAMPTZ NOT NULL,
    table_counts VARCHAR NOT NULL
);
COMMENT ON TABLE integration_manifest IS 'Checksums and provenance for the vendored arm-cba-pricemon and arm-cba-propmon databases.';

CREATE TABLE qc_summary (
    check_name VARCHAR PRIMARY KEY,
    status VARCHAR NOT NULL,
    details VARCHAR
);
COMMENT ON TABLE qc_summary IS 'Build-time source, translation, integrity and analytical coverage checks.';
