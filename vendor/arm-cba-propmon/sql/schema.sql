CREATE TABLE meta_language (
    lang VARCHAR PRIMARY KEY,
    site_code VARCHAR,
    name_en VARCHAR NOT NULL,
    name_hy VARCHAR NOT NULL,
    name_ru VARCHAR NOT NULL
);
COMMENT ON TABLE meta_language IS 'Languages of the consolidated database; CBA source pages are English and Armenian.';

CREATE TABLE meta_page (
    page_id VARCHAR PRIMARY KEY,
    lang VARCHAR NOT NULL,
    page_kind VARCHAR NOT NULL,
    section_id INTEGER NOT NULL,
    url VARCHAR NOT NULL,
    requested_url VARCHAR NOT NULL,
    title VARCHAR,
    title_en VARCHAR,
    title_hy VARCHAR,
    title_ru VARCHAR,
    fetched_at TIMESTAMPTZ NOT NULL,
    sha256 VARCHAR NOT NULL,
    local_path VARCHAR NOT NULL
);
COMMENT ON TABLE meta_page IS 'Archived CBA HTML pages. requested_url preserves the originally supplied /2777 address, which resolved to a 404 at collection time.';

CREATE TABLE meta_file (
    file_id VARCHAR PRIMARY KEY,
    document_key VARCHAR NOT NULL,
    source_lang VARCHAR NOT NULL,
    file_kind VARCHAR NOT NULL,
    format VARCHAR NOT NULL,
    period_year INTEGER,
    period_quarter INTEGER,
    title VARCHAR,
    title_en VARCHAR,
    title_hy VARCHAR,
    title_ru VARCHAR,
    url VARCHAR NOT NULL,
    original_filename VARCHAR NOT NULL,
    size_bytes BIGINT,
    sha256 VARCHAR,
    downloaded_at TIMESTAMPTZ,
    local_path VARCHAR NOT NULL
);
COMMENT ON TABLE meta_file IS 'Every collected XLSX, JSON, XML and PDF file with provenance and SHA-256 checksums.';

CREATE TABLE meta_sheet (
    file_id VARCHAR NOT NULL,
    sheet_index INTEGER NOT NULL,
    sheet_name VARCHAR NOT NULL,
    calc_type_id INTEGER,
    source_rows INTEGER NOT NULL,
    source_columns INTEGER NOT NULL,
    n_cells INTEGER NOT NULL,
    numeric_cells INTEGER NOT NULL,
    parsed_observations INTEGER NOT NULL,
    parse_status VARCHAR NOT NULL,
    PRIMARY KEY (file_id, sheet_index)
);
COMMENT ON TABLE meta_sheet IS 'Worksheet inventory and parsing outcome for each language-specific XLSX export.';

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
    PRIMARY KEY (file_id, sheet_index, row_num, col_num)
);
COMMENT ON TABLE raw_xlsx_cell IS 'Lossless non-empty source cell values and formulas from both complete XLSX exports.';

CREATE TABLE raw_pdf_page (
    file_id VARCHAR NOT NULL,
    page_number INTEGER NOT NULL,
    raw_text VARCHAR NOT NULL,
    n_chars INTEGER NOT NULL,
    n_links INTEGER NOT NULL,
    PRIMARY KEY (file_id, page_number)
);
COMMENT ON TABLE raw_pdf_page IS 'Complete extracted text for every PDF page in English and Armenian, including chart labels and table text.';

CREATE TABLE pdf_link (
    file_id VARCHAR NOT NULL,
    page_number INTEGER NOT NULL,
    link_index INTEGER NOT NULL,
    url VARCHAR NOT NULL,
    rectangle VARCHAR,
    PRIMARY KEY (file_id, page_number, link_index)
);
COMMENT ON TABLE pdf_link IS 'External hyperlinks embedded in source PDF pages.';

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
COMMENT ON TABLE pdf_text_unit IS 'Significant Armenian titles, narrative, captions and table blocks extracted from PDF files, translated by local Translategemma. Full unfiltered text remains in raw_pdf_page.';

CREATE TABLE dim_series (
    series_id VARCHAR PRIMARY KEY,
    series_kind VARCHAR NOT NULL,
    property_type VARCHAR NOT NULL,
    geography_code VARCHAR NOT NULL,
    unit_code VARCHAR,
    label_hy VARCHAR NOT NULL,
    label_en VARCHAR NOT NULL,
    label_ru VARCHAR,
    label_en_source VARCHAR NOT NULL,
    source_column INTEGER NOT NULL
);
COMMENT ON TABLE dim_series IS 'Twenty-eight logical property-market indicators. English labels are official CBA labels; Armenian labels come from the matching column in the Armenian export.';
COMMENT ON COLUMN dim_series.series_kind IS 'price_index | transaction_count | transaction_value.';
COMMENT ON COLUMN dim_series.geography_code IS 'AM | YER | YER_CENTER | YER_EAST | YER_NORTH | YER_SOUTH | YER_WEST | OUTSIDE_YEREVAN.';

CREATE TABLE dim_calc_type (
    calc_type_id INTEGER PRIMARY KEY,
    code VARCHAR NOT NULL,
    name_hy VARCHAR NOT NULL,
    name_en VARCHAR NOT NULL,
    name_ru VARCHAR,
    unit_code VARCHAR
);
COMMENT ON TABLE dim_calc_type IS 'CBA calculation modes: value, quarter-on-quarter, year-on-year, cumulative year-on-year, and base index.';

CREATE TABLE dim_unit (
    unit_code VARCHAR PRIMARY KEY,
    name_hy VARCHAR NOT NULL,
    name_en VARCHAR NOT NULL,
    name_ru VARCHAR,
    value_kind VARCHAR NOT NULL
);
COMMENT ON TABLE dim_unit IS 'Published units; values are not implicitly rescaled.';

CREATE TABLE observation (
    observation_id VARCHAR PRIMARY KEY,
    series_id VARCHAR NOT NULL,
    calc_type_id INTEGER NOT NULL,
    period_date DATE NOT NULL,
    period_year INTEGER NOT NULL,
    period_quarter INTEGER NOT NULL,
    value DOUBLE NOT NULL,
    UNIQUE (series_id, calc_type_id, period_date)
);
COMMENT ON TABLE observation IS 'Canonical quarterly observations from the complete English XLSX, deduplicated across language editions.';

CREATE TABLE observation_source (
    observation_id VARCHAR NOT NULL,
    file_id VARCHAR NOT NULL,
    sheet_index INTEGER NOT NULL,
    row_num INTEGER NOT NULL,
    col_num INTEGER NOT NULL,
    cell_ref VARCHAR NOT NULL,
    source_value DOUBLE NOT NULL,
    PRIMARY KEY (observation_id, file_id)
);
COMMENT ON TABLE observation_source IS 'Two-way lineage from each canonical observation to its English and Armenian XLSX cells.';

CREATE TABLE methodology_weight (
    file_id VARCHAR NOT NULL,
    weight_year INTEGER NOT NULL,
    series_id VARCHAR NOT NULL,
    weight_fraction DOUBLE NOT NULL,
    source_page INTEGER NOT NULL,
    PRIMARY KEY (file_id, weight_year, series_id)
);
COMMENT ON TABLE methodology_weight IS 'The 2025 RPPI aggregation weights printed in Figure 2 of the methodology PDF; fractions are stored in the 0–1 range.';

CREATE TABLE translation (
    text_id VARCHAR PRIMARY KEY,
    hy VARCHAR NOT NULL,
    en VARCHAR,
    ru VARCHAR,
    method VARCHAR,
    model VARCHAR,
    reviewed BOOLEAN NOT NULL DEFAULT FALSE
);
COMMENT ON TABLE translation IS 'Persistent translation memory. Machine translations use the local LM Studio Translategemma model; official CBA English labels are identified in method.';

CREATE TABLE qc_summary (
    check_name VARCHAR PRIMARY KEY,
    status VARCHAR NOT NULL,
    details VARCHAR
);
COMMENT ON TABLE qc_summary IS 'Build-time completeness, cross-language, translation and arithmetic quality checks.';
