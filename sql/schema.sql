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
    integration VARCHAR NOT NULL DEFAULT 'cba_generic',
    duplicate_of VARCHAR
);
COMMENT ON TABLE dim_dataset IS 'Top-level CBA statistical datasets and the two integrated specialist projects.';
COMMENT ON COLUMN dim_dataset.duplicate_of IS 'Canonical dataset whose complete export is byte-identical to this section''s export. Series are normalized once, under the canonical dataset; NULL for canonical datasets.';

CREATE TABLE dim_unit (
    unit_code VARCHAR PRIMARY KEY,
    base_unit VARCHAR,
    multiplier DOUBLE,
    value_kind VARCHAR NOT NULL,
    label_hy VARCHAR NOT NULL,
    label_en VARCHAR NOT NULL,
    label_ru VARCHAR NOT NULL
);
COMMENT ON TABLE dim_unit IS 'Units of v_observation.unit_code for generic, price and property series. Values are stored as published; multiply by multiplier to express them in base_unit.';
COMMENT ON COLUMN dim_unit.multiplier IS 'Scale of a published value in base_unit: 1e6 for million, 1 for unscaled units, percentages and indices.';
COMMENT ON COLUMN dim_unit.value_kind IS 'monetary_amount, exchange_rate, percentage, percentage_change, index_level, index_percent, count or ratio.';

CREATE TABLE dim_series (
    series_id VARCHAR PRIMARY KEY,
    dataset_id VARCHAR NOT NULL,
    source_kind VARCHAR NOT NULL,
    source_file_id VARCHAR NOT NULL,
    table_key VARCHAR NOT NULL,
    frequency VARCHAR,
    measure_code VARCHAR,
    unit_code VARCHAR,
    unit_basis VARCHAR,
    unit_note VARCHAR,
    table_index INTEGER NOT NULL,
    row_index INTEGER NOT NULL,
    label_hy VARCHAR,
    label_en VARCHAR,
    label_ru VARCHAR,
    label_text_id VARCHAR,
    table_label_hy VARCHAR,
    table_label_en VARCHAR,
    table_label_ru VARCHAR,
    source_metadata VARCHAR,
    parent_series_id VARCHAR,
    hierarchy_breakdown INTEGER,
    hierarchy_sign INTEGER,
    hierarchy_level INTEGER NOT NULL DEFAULT 0,
    is_aggregate BOOLEAN NOT NULL DEFAULT false,
    accumulation VARCHAR,
    flow_sign VARCHAR,
    label_note VARCHAR,
    UNIQUE (source_file_id, table_index, row_index)
);
COMMENT ON TABLE dim_series IS 'Long-format generic series from complete CBA exports and selected CBA workbooks, with explicit frequency, measure and unit; translated labels are presentation fields.';
COMMENT ON COLUMN dim_series.source_kind IS 'json_export: complete JSON export of a portal section; workbook: table declared in workbook_series.py and read from raw_xlsx_cell; bulletin: Armenian-only table of the monthly Statistical overview (section 261) declared in bulletin.py, merged over its editions.';
COMMENT ON COLUMN dim_series.table_key IS 'Stable key of the source table: export/<table label> for JSON exports, the declared key for workbook tables. With the label it distinguishes series that share a label, such as the NACE 1.1 and NACE 2 tables of section 307.';
COMMENT ON COLUMN dim_series.source_file_id IS 'English source file (meta_file) of the series: the JSON export or the workbook.';
COMMENT ON COLUMN dim_series.series_id IS 'Content-based identifier cba_<section>_<frequency>_<measure>_<hash>. The hash covers the section, the export table label (or the declared workbook table key), the normalized English row label and its occurrence number among identical labels, so it does not shift when CBA inserts or reorders other rows.';
COMMENT ON COLUMN dim_series.frequency IS 'daily, monthly, quarterly, annual or irregular, from the export table label.';
COMMENT ON COLUMN dim_series.measure_code IS 'value, weight, base_index or same_period_previous_year_cumulative, from the export table label. Also exposed as v_observation.comparison_code.';
COMMENT ON COLUMN dim_series.unit_code IS 'Unit and scale of published values; see dim_unit. NULL when neither the labels nor a documented rule establish them.';
COMMENT ON COLUMN dim_series.unit_basis IS 'label: stated in the English or Armenian source label; cross_check: equal to a labelled series of another section; inferred: magnitude evidence; correction: the label states a wrong unit, which the values disprove. Rules are in data/metadata/unit_rules.csv.';
COMMENT ON COLUMN dim_series.accumulation IS 'year_to_date: each value is the sum since the start of the calendar year (the second quarter holds the first two quarters); v_year_to_date_period derives the values of the periods themselves. NULL: values of the period itself or a stock. Rules with evidence are in data/metadata/accumulation.csv.';
COMMENT ON COLUMN dim_series.flow_sign IS 'Sign the period values of a year-to-date flow may take, set by the same rules: non_negative for income, expenses, premiums and claims, signed for profits, losses, net provisions and net income. The year_to_date_series check warns about negative period values of non_negative flows only. NULL when accumulation is NULL.';
COMMENT ON COLUMN dim_series.label_note IS 'Why the labels differ from the published ones: CBA labels the row wrongly in its own sources (data/metadata/label_corrections.csv). The published labels stay in source_text and observation_source.source_label.';
COMMENT ON COLUMN dim_series.unit_note IS 'Evidence for a unit that the source labels do not state.';
COMMENT ON COLUMN dim_series.table_index IS 'Position of the table in the source export, or the worksheet number of a workbook series (the order of the block when one sheet stacks several tables, as in sections 114, 116, 117 and 235). Source position only, not an identifier.';
COMMENT ON COLUMN dim_series.parent_series_id IS 'Aggregate of the same table, frequency and unit of which this series is an additive component, inferred from the values (hierarchy.py): the parent equals the sum of its components in the checked periods. Evidence per breakdown is in series_breakdown. NULL for top-level series, for non-additive measures (rates, indices, shares) and for rows whose total could not be verified, such as rows of an incomplete breakdown or memorandum items.';
COMMENT ON COLUMN dim_series.hierarchy_breakdown IS 'Breakdown of the parent that this component belongs to. 1 is the first breakdown; 2 and higher are alternative breakdowns of the same total listed by CBA (transport by type and by mode, the monetary base by sources and by uses). Sum the components of one breakdown only.';
COMMENT ON COLUMN dim_series.hierarchy_sign IS '+1 for a component that is added, -1 for one that is subtracted (imports in net exports, liabilities in the net investment position). NULL without a parent.';
COMMENT ON COLUMN dim_series.hierarchy_level IS 'Depth below the top-level series of the inferred hierarchy: 0 for series without a parent.';
COMMENT ON COLUMN dim_series.is_aggregate IS 'true when other series are verified components of this one. Exclude aggregates (or keep only one level) before summing series of a table.';
COMMENT ON COLUMN dim_series.row_index IS 'Position of the row in the source table (for workbooks: the row, or the column when periods run down the sheet); preserves the source ordering and its implicit hierarchy. Not an identifier.';

CREATE TABLE observation (
    observation_id VARCHAR PRIMARY KEY,
    series_id VARCHAR NOT NULL,
    period_label VARCHAR NOT NULL,
    period_date DATE,
    period_year INTEGER,
    period_month INTEGER,
    period_quarter INTEGER,
    value DOUBLE NOT NULL,
    value_status VARCHAR NOT NULL DEFAULT 'reported',
    scale_factor DOUBLE NOT NULL DEFAULT 1,
    UNIQUE (series_id, period_label)
);
COMMENT ON TABLE observation IS 'Canonical numeric observations from generic English JSON exports. Published values and units are never rescaled.';
COMMENT ON COLUMN observation.period_date IS 'Period end date as published by CBA (2025-03-31 for 2025 Q1, 2025-12-31 for 2025).';
COMMENT ON COLUMN observation.period_month IS 'Calendar month for daily, monthly and irregular series; NULL for quarterly and annual series.';
COMMENT ON COLUMN observation.period_quarter IS 'Calendar quarter; NULL for annual series.';
COMMENT ON COLUMN observation.scale_factor IS 'value * scale_factor is expressed in dim_series.unit_code. 1 except where data/metadata/scale_breaks.csv documents that CBA published some periods at another scale (for example million instead of thousand AMD).';
COMMENT ON COLUMN observation.value_status IS 'reported; a zero at a series edge: leading_zero (before the first non-zero value), trailing_zero (after the last non-zero value) or all_zero_series. CBA exports use 0 both for true zeros and for periods outside an indicator''s compiled range; treat edge zeros as missing unless a true zero is known. implausible_zero is a zero exchange rate or index level (a month without deals) and implausible_spike an isolated value of a rate, share, exchange rate or index far outside the series range and its neighbours (series_meta.implausible_status); the published value is kept, treat both as missing. source_error is a value that CBA published wrongly, documented in data/metadata/source_errors.csv and the source_error table; the published value is kept, treat it as missing.';

CREATE TABLE series_breakdown (
    parent_series_id VARCHAR NOT NULL,
    breakdown INTEGER NOT NULL,
    n_components INTEGER NOT NULL,
    periods_checked INTEGER NOT NULL,
    periods_matched INTEGER NOT NULL,
    max_abs_difference DOUBLE,
    PRIMARY KEY (parent_series_id, breakdown)
);
COMMENT ON TABLE series_breakdown IS 'Evidence for every inferred breakdown of an aggregate series: how many periods were checked and in how many the aggregate equals the signed sum of its components (value * scale_factor), within the rounding of the published values. Periods outside the aggregate''s compiled range or before any component is compiled are not checked. A breakdown is accepted when it adds up in at least 80% of the checked periods; the remaining periods are inconsistencies of the source.';
COMMENT ON COLUMN series_breakdown.periods_checked IS 'Periods in which the aggregate is compiled, at least one component is compiled, and the aggregate or the sum is non-zero. 0 for breakdowns of all-zero rows, which are placed by their labels.';
COMMENT ON COLUMN series_breakdown.max_abs_difference IS 'Largest absolute difference between the aggregate and the sum of its components over the checked periods, in the unit of the series.';

-- Decimal places of a published value, up to 6 (floating-point noise ignored).
CREATE MACRO decimal_places(x) AS CASE
    WHEN abs(x - round(x, 0)) <= 1e-9 * greatest(1, abs(x)) THEN 0
    WHEN abs(x - round(x, 1)) <= 1e-9 * greatest(1, abs(x)) THEN 1
    WHEN abs(x - round(x, 2)) <= 1e-9 * greatest(1, abs(x)) THEN 2
    WHEN abs(x - round(x, 3)) <= 1e-9 * greatest(1, abs(x)) THEN 3
    WHEN abs(x - round(x, 4)) <= 1e-9 * greatest(1, abs(x)) THEN 4
    WHEN abs(x - round(x, 5)) <= 1e-9 * greatest(1, abs(x)) THEN 5
    ELSE 6 END;
-- Two publications of a value agree when they differ by at most one unit in the last decimal place of the less
-- precise one, or by at most a millionth of the value (sums recomputed from unrounded data).
CREATE MACRO values_agree(a, b, places) AS abs(a - b) <= power(10, -places) + 1e-6 * greatest(abs(a), abs(b));

CREATE TABLE source_error (
    observation_id VARCHAR PRIMARY KEY,
    series_id VARCHAR NOT NULL,
    period_date DATE NOT NULL,
    error_kind VARCHAR NOT NULL,
    evidence VARCHAR NOT NULL
);
COMMENT ON TABLE source_error IS 'Observations that CBA published wrongly, documented with evidence in data/metadata/source_errors.csv. A wrong value is kept as published and flagged observation.value_status = source_error: treat it as missing. Where only the English version is wrong (error_kind wrong_in_english), the Armenian value is canonical instead and value_status stays reported.';
COMMENT ON COLUMN source_error.error_kind IS 'repeats_previous_period: the value repeats the previous period of the series (a copied column), flagged only while it still equals it; wrong_value: the row holds another quantity than its label says; wrong_in_english: the English and Armenian versions disagree and another section confirms the Armenian value, which observation.value then holds (the English value stays in observation_source).';
COMMENT ON COLUMN source_error.evidence IS 'Why the value is wrong: the cells, the other sections or language versions and the values that show it.';

CREATE TABLE repeated_period (
    dataset_id VARCHAR NOT NULL,
    table_key VARCHAR NOT NULL,
    frequency VARCHAR NOT NULL,
    measure_code VARCHAR,
    period_date DATE NOT NULL,
    series_compared INTEGER NOT NULL,
    series_repeated INTEGER NOT NULL,
    series_documented INTEGER NOT NULL
);
COMMENT ON TABLE repeated_period IS 'Table columns (section, table, frequency, measure and period) in which at least 3 series and at least half of the compared series repeat their previous value exactly, the signature of a column copied from the previous period. Compared are non-zero values that are not round multiples of ten, of monthly, quarterly and annual series that change in at least 80% of their periods. The repeated_periods check warns about columns that are not documented in data/metadata/source_errors.csv.';
COMMENT ON COLUMN repeated_period.series_documented IS 'Repeated values flagged source_error.';

CREATE TABLE series_match (
    series_id VARCHAR NOT NULL,
    other_series_id VARCHAR NOT NULL,
    periods_compared INTEGER NOT NULL,
    periods_equal INTEGER NOT NULL,
    PRIMARY KEY (series_id, other_series_id)
);
COMMENT ON TABLE series_match IS 'Pairs of monthly, quarterly or annual series of two sections that publish the same indicator: they share at least 12 periods and agree (values_agree: within one unit of the last decimal place or a millionth of the value) in at least 90% of them. The Statistical overview is not compared. v_cross_section_difference lists the periods in which they disagree.';

CREATE TABLE meta_workbook_table (
    table_key VARCHAR PRIMARY KEY,
    section_id INTEGER NOT NULL,
    sheet_index INTEGER NOT NULL,
    en_file_id VARCHAR,
    hy_file_id VARCHAR,
    series INTEGER NOT NULL,
    observations INTEGER NOT NULL,
    hy_matched INTEGER NOT NULL,
    status VARCHAR NOT NULL,
    error VARCHAR
);
COMMENT ON TABLE meta_workbook_table IS 'Outcome of every workbook table declared in workbook_series.py or bulletin.py: source files, series and observations produced, Armenian series matched by value (for the Armenian-only Statistical overview, every series), and errors. For the Statistical overview hy_file_id is the latest edition and error lists editions that could not be read.';

CREATE TABLE repo_operation (
    operation_id VARCHAR PRIMARY KEY,
    operation_date DATE NOT NULL,
    currency VARCHAR NOT NULL,
    security_type VARCHAR NOT NULL,
    security_type_hy VARCHAR,
    security_type_ru VARCHAR,
    counterparty_1 VARCHAR NOT NULL,
    counterparty_1_ru VARCHAR,
    counterparty_2 VARCHAR NOT NULL,
    counterparty_2_ru VARCHAR,
    counterparties_hy VARCHAR,
    term_days INTEGER,
    nominal_value DOUBLE,
    turnover_value DOUBLE,
    deals INTEGER,
    rate_weighted_average DOUBLE,
    rate_maximum DOUBLE,
    rate_minimum DOUBLE,
    file_id VARCHAR NOT NULL,
    source_row INTEGER NOT NULL,
    hy_file_id VARCHAR,
    hy_source_row INTEGER,
    hy_rate_difference DOUBLE
);
COMMENT ON TABLE repo_operation IS 'REPO market operations of section 288: one row per day, currency, security type, counterparty pair and term, from the English workbook with Armenian labels matched by date, amounts, deals and term.';
COMMENT ON COLUMN repo_operation.nominal_value IS 'Nominal value of the securities, AMD equivalent (the workbook states no unit; USD, EUR and RUB operations have the magnitude of AMD operations).';
COMMENT ON COLUMN repo_operation.turnover_value IS 'Money amount of the operations, AMD equivalent.';
COMMENT ON COLUMN repo_operation.rate_weighted_average IS 'Weighted average REPO rate, percent per year. The workbook stores rates as Excel fractions formatted as percentages.';
COMMENT ON COLUMN repo_operation.hy_rate_difference IS 'Largest difference in percentage points between the English and Armenian rates of the matched row; NULL if no Armenian row matched.';

CREATE TABLE market_operation (
    operation_id VARCHAR PRIMARY KEY,
    market VARCHAR NOT NULL,
    section_id INTEGER NOT NULL,
    operation_date DATE NOT NULL,
    currency VARCHAR NOT NULL,
    counterparty_1 VARCHAR,
    counterparty_1_hy VARCHAR,
    counterparty_1_ru VARCHAR,
    counterparty_2 VARCHAR,
    counterparty_2_hy VARCHAR,
    counterparty_2_ru VARCHAR,
    isin VARCHAR,
    maturity_date DATE,
    term_days INTEGER,
    nominal_value DOUBLE,
    amount DOUBLE,
    amount_amd DOUBLE,
    deals INTEGER,
    rate_weighted_average DOUBLE,
    rate_maximum DOUBLE,
    rate_minimum DOUBLE,
    source_lang VARCHAR NOT NULL,
    en_file_id VARCHAR,
    en_source_row INTEGER,
    hy_file_id VARCHAR,
    hy_source_row INTEGER,
    rate_difference DOUBLE
);
COMMENT ON TABLE market_operation IS 'Operations of the secondary government-bond market (section 286, market government_bonds), the interbank credit market (290, interbank_loans) and FX swaps (292, fx_swaps): one row per source row of the canonical language version, with the other language matched by date, currency, counterparties, security, amounts, deals and term.';
COMMENT ON COLUMN market_operation.counterparty_1 IS 'English counterparty category: side 1 of a bond deal, or Interbank/Other for swaps; _hy is the label as published in Armenian, _ru the Russian category name.';
COMMENT ON COLUMN market_operation.nominal_value IS 'Bonds: nominal value of the securities in the bond currency.';
COMMENT ON COLUMN market_operation.amount IS 'Interbank loans: loan amount in units of the loan currency. FX swaps: spot-leg notional in the underlying currency.';
COMMENT ON COLUMN market_operation.amount_amd IS 'Bonds: turnover value in AMD. FX swaps: AMD equivalent of the spot leg.';
COMMENT ON COLUMN market_operation.term_days IS 'Interbank loans: term in days. FX swaps: maturity in days.';
COMMENT ON COLUMN market_operation.rate_weighted_average IS 'Weighted average rate (bond yield, loan or swap rate), percent per year. The workbooks store rates as Excel fractions formatted as percentages.';
COMMENT ON COLUMN market_operation.source_lang IS 'Language version whose rows make the table: en for interbank loans and swaps; hy for bonds, because the Armenian bond workbook starts in January 2025 and the English one in January 2026.';
COMMENT ON COLUMN market_operation.rate_difference IS 'Largest difference in percentage points between the rates of the matched English and Armenian rows; NULL if no row of the other language matched.';

CREATE TABLE meta_market_table (
    market VARCHAR PRIMARY KEY,
    section_id INTEGER NOT NULL,
    source_lang VARCHAR NOT NULL,
    en_file_id VARCHAR,
    hy_file_id VARCHAR,
    operations INTEGER NOT NULL,
    matched INTEGER NOT NULL,
    unmatched_other INTEGER NOT NULL,
    daily_differences INTEGER NOT NULL,
    status VARCHAR NOT NULL,
    error VARCHAR
);
COMMENT ON TABLE meta_market_table IS 'Parsing status of every declared market workbook (markets.py): operations stored, rows matched to the other language, rows of the other language without a partner and day-currency groups whose totals differ between the languages.';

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
COMMENT ON TABLE observation_source IS 'Value-level lineage from canonical generic observations to English and Armenian JSON representations or workbook cells.';
COMMENT ON COLUMN observation_source.source_section IS 'JSON table label, or sheet!cell for workbook series.';
COMMENT ON COLUMN observation_source.value_difference IS 'Source value minus the canonical value: the difference between language versions, or for the Statistical overview the revision of an earlier monthly edition against the latest one. The January-July 2025 editions exist only as PDF, which prints rounded values: a difference within half a unit of the last digit of source_value_text (the printed text) is rounding.';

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
