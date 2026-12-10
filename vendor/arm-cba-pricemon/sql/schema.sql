CREATE TABLE meta_language (
    lang VARCHAR PRIMARY KEY,
    name_en VARCHAR NOT NULL,
    name_native VARCHAR NOT NULL
);
COMMENT ON TABLE meta_language IS 'Languages of the source website and consolidated database.';

CREATE TABLE meta_page (
    lang VARCHAR PRIMARY KEY,
    url VARCHAR NOT NULL,
    title VARCHAR,
    fetched_at TIMESTAMPTZ NOT NULL,
    size_bytes BIGINT NOT NULL,
    sha256 VARCHAR NOT NULL,
    local_path VARCHAR NOT NULL
);
COMMENT ON TABLE meta_page IS 'English and Armenian price-statistics HTML pages with retrieval metadata.';

CREATE TABLE meta_file (
    file_id VARCHAR PRIMARY KEY,
    lang VARCHAR NOT NULL,
    ext VARCHAR NOT NULL,
    url VARCHAR NOT NULL,
    original_filename VARCHAR,
    media_type VARCHAR,
    fetched_at TIMESTAMPTZ NOT NULL,
    size_bytes BIGINT NOT NULL,
    sha256 VARCHAR NOT NULL,
    local_path VARCHAR NOT NULL
);
COMMENT ON TABLE meta_file IS 'All six complete source exports: XLSX, JSON and XML in English and Armenian.';

CREATE TABLE meta_sheet (
    file_id VARCHAR NOT NULL,
    sheet_index INTEGER NOT NULL,
    sheet_name VARCHAR NOT NULL,
    comparison_code VARCHAR NOT NULL,
    source_rows INTEGER NOT NULL,
    n_cells INTEGER NOT NULL,
    numeric_cells INTEGER NOT NULL,
    placeholder_zeros INTEGER NOT NULL,
    parsed_observations INTEGER NOT NULL,
    parse_status VARCHAR NOT NULL,
    PRIMARY KEY (file_id, sheet_index)
);
COMMENT ON TABLE meta_sheet IS 'Every XLSX worksheet, its comparison type and parsing/cell counts.';

CREATE TABLE dim_comparison (
    comparison_code VARCHAR PRIMARY KEY,
    calc_type_id INTEGER NOT NULL UNIQUE,
    section_order INTEGER NOT NULL UNIQUE,
    period_code VARCHAR NOT NULL,
    is_cumulative BOOLEAN NOT NULL,
    label_hy VARCHAR NOT NULL,
    label_en VARCHAR NOT NULL,
    label_ru VARCHAR
);
COMMENT ON TABLE dim_comparison IS 'Four official index bases: previous month, year-ago month, previous December and cumulative year-ago period.';
COMMENT ON COLUMN dim_comparison.label_en IS 'Official English source label; TranslationGemma alternatives remain in translation.';

CREATE TABLE dim_indicator (
    indicator_code VARCHAR PRIMARY KEY,
    source_order INTEGER NOT NULL UNIQUE,
    family VARCHAR NOT NULL,
    coicop_code VARCHAR,
    label_hy VARCHAR NOT NULL,
    label_en VARCHAR NOT NULL,
    label_ru VARCHAR
);
COMMENT ON TABLE dim_indicator IS 'Eighteen price indicators with official Armenian/English labels and TranslationGemma Russian labels.';
COMMENT ON COLUMN dim_indicator.family IS 'headline | core | coicop | broad_group.';
COMMENT ON COLUMN dim_indicator.coicop_code IS 'Two-digit COICOP division code for the 12 consumer-basket groups; otherwise NULL.';

CREATE TABLE dim_unit (
    unit_code VARCHAR PRIMARY KEY,
    label_hy VARCHAR NOT NULL,
    label_en VARCHAR NOT NULL,
    label_ru VARCHAR,
    value_kind VARCHAR NOT NULL
);
COMMENT ON TABLE dim_unit IS 'Units are stored as published. Index values around 100 are not percentage changes.';

CREATE TABLE price_observation (
    observation_id VARCHAR PRIMARY KEY,
    indicator_code VARCHAR NOT NULL,
    comparison_code VARCHAR NOT NULL,
    observation_date DATE NOT NULL,
    period_year INTEGER NOT NULL,
    period_month INTEGER NOT NULL,
    unit_code VARCHAR NOT NULL,
    value DOUBLE NOT NULL,
    UNIQUE (indicator_code, comparison_code, observation_date)
);
COMMENT ON TABLE price_observation IS 'Canonical long-format monthly observations from the full-precision English JSON export.';
COMMENT ON COLUMN price_observation.value IS 'Published index value. Subtract 100 to obtain percentage change; the stored value is never rescaled.';

CREATE TABLE observation_source (
    observation_id VARCHAR NOT NULL,
    file_id VARCHAR NOT NULL,
    lang VARCHAR NOT NULL,
    ext VARCHAR NOT NULL,
    source_value DOUBLE NOT NULL,
    value_difference DOUBLE NOT NULL,
    sheet_index INTEGER,
    row_num INTEGER,
    col_num INTEGER,
    cell_ref VARCHAR,
    source_section VARCHAR,
    source_label VARCHAR,
    PRIMARY KEY (observation_id, file_id)
);
COMMENT ON TABLE observation_source IS 'Value-level lineage to every JSON, XML and XLSX representation in both languages.';
COMMENT ON COLUMN observation_source.value_difference IS 'Source representation value minus the canonical full-precision JSON value.';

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
COMMENT ON TABLE raw_xlsx_cell IS 'Lossless dump of every non-empty source XLSX cell and its worksheet coordinates.';

CREATE TABLE source_note (
    note_id VARCHAR PRIMARY KEY,
    note_type VARCHAR NOT NULL,
    note_hy VARCHAR NOT NULL,
    note_en VARCHAR,
    note_ru VARCHAR,
    source_url VARCHAR NOT NULL
);
COMMENT ON TABLE source_note IS 'Source attribution and other significant explanatory text from the CBA pages.';

CREATE TABLE source_text (
    text_id VARCHAR PRIMARY KEY,
    text_type VARCHAR NOT NULL,
    source_key VARCHAR NOT NULL,
    hy VARCHAR NOT NULL,
    en_official VARCHAR,
    UNIQUE (text_type, source_key)
);
COMMENT ON TABLE source_text IS 'Significant Armenian source strings and official English counterparts used by the translation pipeline.';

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
COMMENT ON TABLE translation IS 'Persistent TranslationGemma memory. en and ru are local model outputs; en_official preserves published English.';
COMMENT ON COLUMN translation.reviewed IS 'False unless a human reviewer explicitly marks the translation as reviewed.';

CREATE TABLE qc_xlsx_placeholder_zero (
    file_id VARCHAR NOT NULL,
    sheet_index INTEGER NOT NULL,
    row_num INTEGER NOT NULL,
    col_num INTEGER NOT NULL,
    cell_ref VARCHAR NOT NULL,
    indicator_code VARCHAR NOT NULL,
    observation_date DATE NOT NULL,
    PRIMARY KEY (file_id, sheet_index, row_num, col_num)
);
COMMENT ON TABLE qc_xlsx_placeholder_zero IS 'XLSX zero-fill cells where JSON/XML have no observation. They are preserved but excluded from analytical data.';

CREATE TABLE qc_value_mismatch (
    observation_id VARCHAR NOT NULL,
    file_id VARCHAR NOT NULL,
    source_value DOUBLE NOT NULL,
    canonical_value DOUBLE NOT NULL,
    abs_difference DOUBLE NOT NULL,
    PRIMARY KEY (observation_id, file_id)
);
COMMENT ON TABLE qc_value_mismatch IS 'Source representations differing from canonical JSON by more than 1e-8 index points.';

CREATE TABLE qc_summary (
    check_name VARCHAR PRIMARY KEY,
    status VARCHAR NOT NULL,
    details VARCHAR
);
COMMENT ON TABLE qc_summary IS 'Quality checks executed on every build. ERROR blocks replacement of the published database.';
