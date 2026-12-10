import logging
from itertools import islice

import duckdb

from . import config
from .parser import SourceParser
from .translations import translation_map
from .utils import read_json, sha256_file

log = logging.getLogger(__name__)


def insert(connection, table: str, records, batch_size: int = 5000) -> int:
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


def boolean(value) -> bool:
    return value is True or str(value).casefold() in ("1", "true", "yes")


def verify_catalog_file(record: dict) -> None:
    path = config.ROOT / record["local_path"]
    if not path.exists():
        raise FileNotFoundError(path)
    if path.stat().st_size != record["size_bytes"] or sha256_file(path) != record["sha256"]:
        raise ValueError(f"Source file size or SHA-256 changed: {path}")


def translated(records: dict, text_id: str, lang: str):
    record = records.get(text_id)
    return record.get(lang) or None if record else None


def build() -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    pages = read_json(config.CATALOG_DIR / "pages.json", [])
    files = read_json(config.CATALOG_DIR / "files.json", [])
    if len(pages) != 2 or len(files) != 6:
        raise RuntimeError("Run the collect command first: expected two pages and six exports")
    for record in pages + files:
        verify_catalog_file(record)
    parser = SourceParser(files, pages)
    result = parser.result()
    translations = translation_map()
    temporary = config.DATA_DIR / "arm_cba_pricemon.building.duckdb"
    temporary.unlink(missing_ok=True)
    connection = duckdb.connect(str(temporary))
    try:
        connection.execute("PRAGMA disable_progress_bar")
        connection.execute((config.SQL_DIR / "schema.sql").read_text(encoding="utf-8"))
        insert(connection, "meta_language", [
            {"lang": "hy", "name_en": "Armenian", "name_native": "Հայերեն"},
            {"lang": "en", "name_en": "English", "name_native": "English"},
            {"lang": "ru", "name_en": "Russian", "name_native": "Русский"},
        ])
        insert(connection, "meta_page", pages)
        insert(connection, "meta_file", files)
        insert(connection, "source_text", result["texts"])
        for record in result["comparisons"] + result["indicators"] + [result["unit"]]:
            record["label_ru"] = translated(translations, record["_text_id"], "ru")
        for record in result["notes"]:
            record["note_ru"] = translated(translations, record["_text_id"], "ru")
        insert(connection, "dim_comparison", result["comparisons"])
        insert(connection, "dim_indicator", sorted(result["indicators"], key=lambda record: record["source_order"]))
        insert(connection, "dim_unit", [result["unit"]])
        insert(connection, "source_note", result["notes"])
        insert(connection, "price_observation", sorted(result["observations"],
               key=lambda record: (record["observation_date"], record["indicator_code"], record["comparison_code"])))
        insert(connection, "observation_source", result["lineage"])
        insert(connection, "raw_xlsx_cell", result["raw_cells"])
        insert(connection, "meta_sheet", result["sheets"])
        insert(connection, "qc_xlsx_placeholder_zero", result["placeholders"])
        translation_records = []
        for source in result["texts"]:
            record = translations.get(source["text_id"], {})
            valid = (record.get("hy") == source["hy"]
                     and record.get("prompt_version") == config.TRANSLATION_PROMPT_VERSION)
            translation_records.append({
                "text_id": source["text_id"], "hy": source["hy"],
                "en": record.get("en") if valid else None,
                "ru": record.get("ru") if valid else None,
                "en_official": source["en_official"],
                "method": record.get("method") if valid else None,
                "model": record.get("model") if valid else None,
                "prompt_version": record.get("prompt_version") if valid else None,
                "reviewed": boolean(record.get("reviewed")) if valid else False,
            })
        insert(connection, "translation", translation_records)
        connection.execute((config.SQL_DIR / "views.sql").read_text(encoding="utf-8"))
        connection.execute((config.SQL_DIR / "qc.sql").read_text(encoding="utf-8"))
        counts = dict(connection.execute("SELECT check_name, details FROM qc_summary").fetchall())
        errors = connection.execute("SELECT check_name, details FROM qc_summary WHERE status = 'ERROR'").fetchall()
        connection.close()
        if errors:
            raise RuntimeError(f"Database quality checks failed: {errors}")
        temporary.replace(config.DUCKDB_PATH)
        log.info("Built %s: %s observations, %s raw cells, %s XLSX placeholders", config.DUCKDB_PATH,
                 counts.get("price_observations"), counts.get("raw_cells"), counts.get("xlsx_placeholder_zeros"))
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
        print(f"{status:5} {name:32} {details}")
    if any(status == "ERROR" for _, status, _ in rows):
        raise RuntimeError("Database has failed quality checks")
