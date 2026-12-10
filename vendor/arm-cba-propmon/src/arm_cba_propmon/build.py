import logging
from itertools import islice

import duckdb

from . import config
from .pdf import methodology_weights, read_pdf
from .translations import translated, translation_map
from .utils import read_json, sha256_file
from .xlsx import CALC_TYPES, UNITS, read_export, validate_json_export, validate_xml_export

log = logging.getLogger(__name__)


def insert(connection, table: str, records, batch_size: int = 5000) -> int:
    records = list(records)
    if not records:
        return 0
    columns = [row[0] for row in connection.execute(f"DESCRIBE {table}").fetchall()]
    iterator = iter(records)
    total = 0
    while True:
        batch = list(islice(iterator, batch_size))
        if not batch:
            break
        values = [record.get(column) for record in batch for column in columns]
        row_placeholders = "(" + ", ".join("?" for _ in columns) + ")"
        placeholders = ", ".join(row_placeholders for _ in batch)
        connection.execute(f"INSERT INTO {table} VALUES {placeholders}", values)
        total += len(batch)
    return total


def localized(record, translations):
    result = dict(record)
    if record.get("source_lang") == "hy" or record.get("lang") == "hy":
        source = record.get("title")
        result.update(title_hy=source, title_en=translated(translations, source, "en"), title_ru=translated(translations, source, "ru"))
    else:
        result.update(title_en=record.get("title"), title_hy=None, title_ru=None)
    return result


def load_metadata(connection, translations):
    insert(connection, "meta_language", [
        {"lang": "hy", "site_code": "hy", "name_en": "Armenian", "name_hy": "Հայերեն", "name_ru": "Армянский"},
        {"lang": "en", "site_code": "en", "name_en": "English", "name_hy": "Անգլերեն", "name_ru": "Английский"},
        {"lang": "ru", "site_code": None, "name_en": "Russian", "name_hy": "Ռուսերեն", "name_ru": "Русский"},
    ])
    pages = [localized(record, translations) for record in read_json(config.CATALOG_DIR / "pages.json", [])]
    insert(connection, "meta_page", pages)
    files = [localized(record, translations) for record in read_json(config.CATALOG_DIR / "files.json", [])]
    insert(connection, "meta_file", files)
    insert(connection, "dim_calc_type", [
        {**record, "calc_type_id": calc_type_id, "name_ru": translated(translations, record["name_hy"], "ru")}
        for calc_type_id, record in CALC_TYPES.items()
    ])
    insert(connection, "dim_unit", [
        {**record, "unit_code": unit_code, "name_ru": translated(translations, record["name_hy"], "ru")}
        for unit_code, record in UNITS.items()
    ])
    return files


def process_exports(connection, files, translations):
    selected = {record["source_lang"]: record for record in files if record["file_kind"] == "data_export" and record["format"] == "xlsx"}
    if set(selected) != {"en", "hy"}:
        raise RuntimeError("Both English and Armenian XLSX exports are required")
    parsed = {}
    for lang, file in selected.items():
        path = config.ROOT / file["local_path"]
        result = read_export(path, file["file_id"])
        parsed[lang] = result
        insert(connection, "raw_xlsx_cell", result["raw_cells"])
        insert(connection, "meta_sheet", result["sheets"])
    en = parsed["en"]
    hy = parsed["hy"]
    json_path = config.FILES_DIR / "export_all_en_json.json"
    validated = validate_json_export(json_path, en["observations"])
    validate_xml_export(config.FILES_DIR / "export_all_en_xml.xml", en["observations"])
    log.info("Verified %d JSON and XML observations against XLSX", validated)
    insert(connection, "observation_source", en["sources"])
    hy_values = {(row["sheet_index"], row["row_num"], row["col_num"]): row["value_number"] for row in hy["raw_cells"]}
    hy_sources = [{
        **source,
        "file_id": hy["sheets"][0]["file_id"],
        "source_value": hy_values[(source["sheet_index"], source["row_num"], source["col_num"])],
    } for source in en["sources"]]
    insert(connection, "observation_source", hy_sources)
    hy_headers = {(row["sheet_index"], row["col_num"]): row["value_text"] for row in hy["raw_cells"] if row["row_num"] == 2}
    series_records = []
    for record in en["series"].values():
        sheet_index = 3 if record["series_kind"] == "price_index" else 5
        label_hy = hy_headers[(sheet_index, record["source_column"])]
        series_records.append({
            **record,
            "label_hy": label_hy,
            "label_ru": translated(translations, label_hy, "ru"),
        })
    insert(connection, "dim_series", series_records)
    insert(connection, "observation", en["observations"])
    log.info("Parsed %d observations, %d series and %d bilingual source links", len(en["observations"]), len(series_records), len(en["sources"]) + len(hy["sources"]))


def process_pdfs(connection, files, translations):
    weights = []
    for file in files:
        if file["format"] != "pdf":
            continue
        path = config.ROOT / file["local_path"]
        result = read_pdf(path, file["file_id"], file["source_lang"])
        insert(connection, "raw_pdf_page", result["pages"])
        insert(connection, "pdf_link", result["links"])
        units = []
        for record in result["text_units"]:
            source = record["text_hy"]
            text_en = translated(translations, source, "en")
            text_ru = translated(translations, source, "ru")
            units.append({**record, "text_en": text_en, "text_ru": text_ru,
                          "translation_status": "complete" if text_en and text_ru else "pending"})
        insert(connection, "pdf_text_unit", units)
        if file["file_id"] == "methodology_en":
            page_six = next(page for page in result["pages"] if page["page_number"] == 6)
            weights = methodology_weights(page_six["raw_text"], file["file_id"])
    insert(connection, "methodology_weight", weights)


def verify_files(files):
    for record in files:
        path = config.ROOT / record["local_path"]
        if not path.exists():
            raise FileNotFoundError(path)
        if record.get("size_bytes") and path.stat().st_size != record["size_bytes"]:
            raise ValueError(f"Size changed for {path}")
        if record.get("sha256") and sha256_file(path) != record["sha256"]:
            raise ValueError(f"SHA-256 changed for {path}")


def build() -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    temporary = config.DATA_DIR / "arm_cba_propmon.building.duckdb"
    temporary.unlink(missing_ok=True)
    connection = duckdb.connect(str(temporary))
    translations = translation_map()
    try:
        connection.execute("PRAGMA disable_progress_bar")
        connection.execute((config.SQL_DIR / "schema.sql").read_text(encoding="utf-8"))
        files = load_metadata(connection, translations)
        if not files:
            raise RuntimeError("The source catalogue is empty")
        verify_files(files)
        process_exports(connection, files, translations)
        process_pdfs(connection, files, translations)
        insert(connection, "translation", [
            {"text_id": record["text_id"], "hy": source_text, "en": record.get("en") or None,
             "ru": record.get("ru") or None, "method": record.get("method") or None,
             "model": record.get("model") or None, "reviewed": str(record.get("reviewed")).casefold() == "true"}
            for source_text, record in sorted(translations.items())
        ])
        connection.execute((config.SQL_DIR / "views.sql").read_text(encoding="utf-8"))
        connection.execute((config.SQL_DIR / "qc.sql").read_text(encoding="utf-8"))
        counts = dict(connection.execute("SELECT check_name, details FROM qc_summary").fetchall())
        errors = connection.execute("SELECT check_name, details FROM qc_summary WHERE status = 'ERROR'").fetchall()
        connection.close()
        if errors:
            raise RuntimeError(f"Database quality checks failed: {errors}")
        temporary.replace(config.DUCKDB_PATH)
        log.info("Built %s: %s; %s", config.DUCKDB_PATH, counts.get("canonical_observations"), counts.get("pdf_text_extraction"))
    except Exception:
        connection.close()
        temporary.unlink(missing_ok=True)
        raise


def print_qc() -> None:
    if not config.DUCKDB_PATH.exists():
        raise FileNotFoundError("Build the database first")
    connection = duckdb.connect(str(config.DUCKDB_PATH), read_only=True)
    rows = connection.execute("SELECT check_name, status, details FROM qc_summary ORDER BY check_name").fetchall()
    connection.close()
    for name, status, details in rows:
        print(f"{status:5} {name:28} {details}")
    if any(status == "ERROR" for _, status, _ in rows):
        raise RuntimeError("Database has failed quality checks")
