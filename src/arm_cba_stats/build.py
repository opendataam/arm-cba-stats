import json
import logging
import shutil
import subprocess
import zipfile
from itertools import islice

import duckdb
import xlrd
from lxml import etree

from . import config
from .bulletin import parse_bulletins
from .consistency import apply_source_errors, find_repeated_periods, load_source_errors, match_series
from .hierarchy import infer_hierarchy
from .markets import parse_markets
from .parser import SourceParser
from .pdf import read_pdf, significant_units
from .repo import parse_repo
from .series_meta import (
    apply_scale_breaks,
    apply_series_rules,
    flag_implausible,
    load_scale_breaks,
    load_series_rules,
    repair_english,
    unit_records,
)
from .translations import translation_map
from .utils import contains_armenian, read_json, sha256_file, stable_id
from .workbook_series import parse_workbooks
from .xlsx import Workbook

log = logging.getLogger(__name__)


def insert(connection, table: str, records, batch_size: int = 5000) -> int:
    iterator = iter(records)
    columns = None
    total = 0
    while True:
        batch = list(islice(iterator, batch_size))
        if not batch:
            break
        if columns is None:
            columns = [row[0] for row in connection.execute(f"DESCRIBE {table}").fetchall()]
        values = [record.get(column) for record in batch for column in columns]
        row_placeholders = "(" + ", ".join("?" for _ in columns) + ")"
        placeholders = ", ".join(row_placeholders for _ in batch)
        connection.execute(f"INSERT INTO {table} VALUES {placeholders}", values)
        total += len(batch)
    return total


def verify_files(files) -> None:
    for record in files:
        if record["status"] != "ok":
            continue
        path = config.ROOT / record["local_path"]
        if not path.exists():
            raise FileNotFoundError(path)
        if record.get("size_bytes") and path.stat().st_size != record["size_bytes"]:
            raise ValueError(f"Size changed for {path}")
        if record.get("sha256") and sha256_file(path) != record["sha256"]:
            raise ValueError(f"SHA-256 changed for {path}")


def load_metadata(connection, files, pages, relations) -> None:
    insert(connection, "meta_language", [
        {"lang": "hy", "site_code": "hy", "name_en": "Armenian", "name_hy": "Հայերեն", "name_ru": "Армянский"},
        {"lang": "en", "site_code": "en", "name_en": "English", "name_hy": "Անգլերեն", "name_ru": "Английский"},
        {"lang": "ru", "site_code": None, "name_en": "Russian", "name_hy": "Ռուսերեն", "name_ru": "Русский"},
    ])
    insert(connection, "meta_page", pages)
    insert(connection, "meta_file", files)
    insert(connection, "meta_file_page", relations)


def raw_xlsx_record(file_id: str, sheet_index: int, cell) -> dict:
    is_number = isinstance(cell.value, (int, float)) and not isinstance(cell.value, bool)
    return {
        "file_id": file_id, "sheet_index": sheet_index, "row_num": cell.row, "col_num": cell.col,
        "cell_ref": cell.ref, "cell_type": cell.cell_type,
        "value_text": cell.value if isinstance(cell.value, str) else None,
        "value_number": float(cell.value) if is_number else None,
        "value_bool": cell.value if isinstance(cell.value, bool) else None,
        "formula": cell.formula, "formula_type": cell.formula_type, "formula_ref": cell.formula_ref,
        "formula_shared_index": cell.formula_shared_index,
    }


def process_xlsx(connection, file, parser: SourceParser) -> int:
    path = config.ROOT / file["local_path"]
    count = 0
    with Workbook(path) as workbook:
        for sheet in workbook.sheets:
            count_before_sheet = count
            cells = []
            rows = set()
            columns = set()
            numeric = 0
            for cell in workbook.iter_cells(sheet):
                record = raw_xlsx_record(file["file_id"], sheet["index"], cell)
                cells.append(record)
                rows.add(cell.row)
                columns.add(cell.col)
                numeric += record["value_number"] is not None
                if file["lang"] == "hy" and isinstance(cell.value, str):
                    parser.register_workbook_label(cell.value)
                if len(cells) >= 5000:
                    insert(connection, "raw_xlsx_cell", cells)
                    count += len(cells)
                    cells = []
            if cells:
                insert(connection, "raw_xlsx_cell", cells)
                count += len(cells)
            insert(connection, "meta_sheet", [{
                "file_id": file["file_id"], "sheet_index": sheet["index"], "sheet_name": sheet["name"],
                "source_rows": max(rows, default=0), "source_columns": max(columns, default=0),
                "n_cells": count - count_before_sheet, "numeric_cells": numeric, "parse_status": "ok", "error": None,
            }])
    return count


def process_xls(connection, file, parser: SourceParser) -> int:
    workbook = xlrd.open_workbook(str(config.ROOT / file["local_path"]), on_demand=True)
    total = 0
    for sheet_index in range(workbook.nsheets):
        sheet = workbook.sheet_by_index(sheet_index)
        records = []
        numeric = 0
        for row_num in range(sheet.nrows):
            for col_num in range(sheet.ncols):
                cell = sheet.cell(row_num, col_num)
                if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                    continue
                is_number = cell.ctype in (xlrd.XL_CELL_NUMBER, xlrd.XL_CELL_DATE)
                value_text = cell.value if cell.ctype == xlrd.XL_CELL_TEXT else None
                value_bool = bool(cell.value) if cell.ctype == xlrd.XL_CELL_BOOLEAN else None
                records.append({
                    "file_id": file["file_id"], "sheet_index": sheet_index + 1,
                    "row_num": row_num + 1, "col_num": col_num + 1,
                    "cell_ref": f"{xlrd.formula.colname(col_num)}{row_num + 1}", "cell_type": str(cell.ctype),
                    "value_text": value_text, "value_number": float(cell.value) if is_number else None,
                    "value_bool": value_bool, "formula": None, "formula_type": None,
                    "formula_ref": None, "formula_shared_index": None,
                })
                numeric += is_number
                if file["lang"] == "hy" and value_text:
                    parser.register_workbook_label(value_text)
        insert(connection, "raw_xlsx_cell", records)
        total += len(records)
        insert(connection, "meta_sheet", [{
            "file_id": file["file_id"], "sheet_index": sheet_index + 1, "sheet_name": sheet.name,
            "source_rows": sheet.nrows, "source_columns": sheet.ncols, "n_cells": len(records),
            "numeric_cells": numeric, "parse_status": "ok", "error": None,
        }])
    workbook.release_resources()
    return total


def process_workbooks(connection, files, parser: SourceParser) -> None:
    for file in files:
        if file["status"] != "ok" or file["format"] not in ("xlsx", "xls"):
            continue
        log.info("Extracting workbook %s", file["file_id"])
        try:
            if file["format"] == "xlsx":
                count = process_xlsx(connection, file, parser)
            else:
                count = process_xls(connection, file, parser)
            insert(connection, "meta_extraction", [{"file_id": file["file_id"], "extractor": "workbook",
                                                    "status": "ok", "n_items": count, "error": None}])
        except (OSError, ValueError, KeyError, IndexError, duckdb.Error) as error:
            connection.execute("DELETE FROM raw_xlsx_cell WHERE file_id = ?", [file["file_id"]])
            connection.execute("DELETE FROM meta_sheet WHERE file_id = ?", [file["file_id"]])
            log.error("Workbook extraction failed for %s: %s", file["file_id"], error)
            insert(connection, "meta_extraction", [{"file_id": file["file_id"], "extractor": "workbook",
                                                    "status": "error", "n_items": 0, "error": str(error)}])


def text_kind(value: str, page_number: int) -> str:
    lower = value.casefold()
    if page_number == 1:
        return "title"
    if lower.startswith(("graph ", "գծապատկեր", "figure ", "նկար ")):
        return "chart_caption"
    if lower.startswith(("table ", "աղյուսակ ")):
        return "table"
    if lower.startswith(("source:", "աղբյուր", "note.", "նշում")):
        return "source_note"
    return "narrative"


def process_pdfs(connection, files, parser: SourceParser) -> None:
    for file in files:
        if file["status"] != "ok" or file["format"] != "pdf":
            continue
        log.info("Extracting PDF %s", file["file_id"])
        try:
            result = read_pdf(config.ROOT / file["local_path"], file["file_id"])
            insert(connection, "raw_pdf_page", result["pages"])
            insert(connection, "pdf_link", result["links"])
            units = []
            if file["lang"] == "hy":
                for page in result["pages"]:
                    armenian_units = [value for value in significant_units(page["raw_text"]) if contains_armenian(value)]
                    for unit_index, value in enumerate(armenian_units, 1):
                        source_key = f"{file['file_id']}/{page['page_number']}/{unit_index}"
                        text_id = parser.register_text("pdf_text", source_key, value)
                        required = parser.translation_required("pdf_text", source_key)
                        complete = parser.translated(value, "en") and parser.translated(value, "ru")
                        units.append({
                            "text_id": text_id, "file_id": file["file_id"], "page_number": page["page_number"],
                            "unit_index": unit_index, "unit_kind": text_kind(value, page["page_number"]),
                            "text_hy": value, "text_en": parser.translated(value, "en"),
                            "text_ru": parser.translated(value, "ru"),
                            "translation_status": "complete" if complete else "pending" if required else "not_required",
                        })
                insert(connection, "pdf_text_unit", units)
            insert(connection, "meta_extraction", [{"file_id": file["file_id"], "extractor": "pdf",
                                                    "status": "ok", "n_items": len(result["pages"]), "error": None}])
        except (OSError, ValueError, TypeError, KeyError, IndexError, duckdb.Error) as error:
            log.error("PDF extraction failed for %s: %s", file["file_id"], error)
            insert(connection, "meta_extraction", [{"file_id": file["file_id"], "extractor": "pdf",
                                                    "status": "error", "n_items": 0, "error": str(error)}])


def process_documents(connection, files, parser: SourceParser) -> None:
    for file in files:
        if file["status"] != "ok" or file["format"] not in ("doc", "docx"):
            continue
        log.info("Extracting Word document %s", file["file_id"])
        try:
            path = config.ROOT / file["local_path"]
            if file["format"] == "docx":
                with zipfile.ZipFile(path) as archive:
                    root = etree.fromstring(archive.read("word/document.xml"))
                ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
                units = ["".join(node.itertext()).strip() for node in root.xpath("//w:p", namespaces=ns)]
            else:
                executable = shutil.which("antiword")
                if not executable:
                    raise RuntimeError("antiword is required for legacy DOC extraction")
                result = subprocess.run([executable, "-m", "UTF-8.txt", str(path)], check=True,
                                        capture_output=True, timeout=120)
                units = result.stdout.decode("utf-8").splitlines()
            units = [unit for unit in units if unit.strip()]
            records = [{"file_id": file["file_id"], "unit_index": index, "raw_text": unit}
                       for index, unit in enumerate(units, 1)]
            insert(connection, "raw_document_text", records)
            if file["lang"] == "hy":
                for record in records:
                    parser.register_text("document_text", f"{file['file_id']}/{record['unit_index']}", record["raw_text"])
            insert(connection, "meta_extraction", [{"file_id": file["file_id"], "extractor": "word",
                                                    "status": "ok", "n_items": len(records), "error": None}])
        except (OSError, ValueError, KeyError, IndexError, RuntimeError, subprocess.SubprocessError) as error:
            log.error("Word extraction failed for %s: %s", file["file_id"], error)
            insert(connection, "meta_extraction", [{"file_id": file["file_id"], "extractor": "word",
                                                    "status": "error", "n_items": 0, "error": str(error)}])


def import_integrated(connection) -> None:
    manifest = read_json(config.CATALOG_DIR / "integrations.json", [])
    schemas = {"arm-cba-pricemon": "price", "arm-cba-propmon": "property"}
    for record in manifest:
        schema = schemas[record["project"]]
        source_alias = f"{schema}_source"
        path = config.ROOT / record["database"]
        escaped = str(path).replace("'", "''")
        connection.execute(f"ATTACH '{escaped}' AS {source_alias} (READ_ONLY)")
        connection.execute(f"CREATE SCHEMA {schema}")
        tables = connection.execute(
            f"SELECT table_name FROM duckdb_tables() WHERE database_name = '{source_alias}' ORDER BY table_name"
        ).fetchall()
        for (table,) in tables:
            quoted = table.replace('"', '""')
            connection.execute(f'CREATE TABLE {schema}."{quoted}" AS SELECT * FROM {source_alias}."{quoted}"')
        connection.execute(f"DETACH {source_alias}")
        insert(connection, "integration_manifest", [{
            "project": record["project"], "source_path": record["source_path"],
            "integrated_path": record["integrated_path"], "database_path": record["database"],
            "database_sha256": record["database_sha256"], "integrated_at": record["integrated_at"],
            "table_counts": json.dumps(record["tables"], ensure_ascii=False),
        }])
        log.info("Imported %d tables into schema %s", len(tables), schema)


def build() -> None:
    files = read_json(config.CATALOG_DIR / "files.json", [])
    pages = []
    seen_page_ids = set()
    for row in read_json(config.CATALOG_DIR / "pages.json", []):
        if row.get("status") == "integrated_externally":
            continue
        page = {**row, "status": row.get("status", "ok")}
        if page["page_id"] in seen_page_ids:
            page["page_id"] = f"{page['page_id']}_{stable_id(page['url'])[:8]}"
        seen_page_ids.add(page["page_id"])
        pages.append(page)
    relations = read_json(config.CATALOG_DIR / "file_pages.json", [])
    if not files:
        raise RuntimeError("The source catalogue is empty; run catalog and fetch first")
    verify_files(files)
    translations = translation_map()
    parser = SourceParser(files, pages, translations)
    parser.register_pages()
    temporary = config.DATA_DIR / "arm_cba_stats.building.duckdb"
    temporary.unlink(missing_ok=True)
    connection = duckdb.connect(str(temporary))
    try:
        connection.execute("PRAGMA disable_progress_bar")
        connection.execute((config.SQL_DIR / "schema.sql").read_text(encoding="utf-8"))
        load_metadata(connection, files, pages, relations)
        parser.parse_exports()
        for file in files:
            if file["status"] == "ok" and file["format"] == "json":
                insert(connection, "meta_extraction", [{"file_id": file["file_id"], "extractor": "json",
                                                        "status": "ok", "n_items": 1, "error": None}])
        process_workbooks(connection, files, parser)
        process_pdfs(connection, files, parser)  # before the Statistical overview, whose first editions are PDF only
        insert(connection, "meta_workbook_table",
               parse_workbooks(connection, files, parser) + parse_bulletins(connection, files, parser))
        repo_records, repo_error = parse_repo(connection, files)
        if repo_error:
            log.error("REPO workbook not normalized: %s", repo_error)
        insert(connection, "repo_operation", repo_records)
        market_records, market_tables = parse_markets(connection, files)
        insert(connection, "market_operation", market_records)
        insert(connection, "meta_market_table", market_tables)
        process_documents(connection, files, parser)
        for dataset in parser.datasets.values():
            dataset["title_en"] = repair_english(dataset.get("title_en"))
        insert(connection, "dim_dataset", parser.datasets.values())
        insert(connection, "dim_unit", unit_records())
        log.info("Scale-break rules adjust %d observations",
                 apply_scale_breaks(parser.series, parser.observations, load_scale_breaks()))
        for record in parser.series:
            record["label_en"] = repair_english(record.get("label_en"))
            record["table_label_en"] = repair_english(record.get("table_label_en"))
        for text in parser.texts.values():
            text["en_official"] = repair_english(text.get("en_official"))
        log.info("Series rules: %s", apply_series_rules(parser.series, *load_series_rules()))
        source_errors = apply_source_errors(parser.series, parser.observations, load_source_errors(), parser.sources)
        log.info("Documented source errors: %d values", len(source_errors))
        # after the source errors: a documented wrong value is not a neighbour of the values checked for plausibility
        units = {unit["unit_code"]: unit for unit in unit_records()}
        log.info("Implausible values flagged: %s", flag_implausible(parser.series, parser.observations, units))
        hierarchy, breakdowns = infer_hierarchy(parser.series, parser.observations, units)
        for record in parser.series:
            record.update(hierarchy[record["series_id"]])
        log.info("Inferred %d breakdowns covering %d component series", len(breakdowns),
                 sum(1 for fields in hierarchy.values() if fields["parent_series_id"]))
        insert(connection, "dim_series", parser.series)
        insert(connection, "series_breakdown", breakdowns)
        insert(connection, "observation", parser.observations)
        insert(connection, "source_error", source_errors)
        insert(connection, "observation_source", parser.sources)
        insert(connection, "source_text", parser.texts.values())
        translation_records = []
        for text in parser.texts.values():
            memory = translations.get(text["hy"], {})
            translation_records.append({
                "text_id": text["text_id"], "hy": text["hy"], "en": repair_english(memory.get("en") or text.get("en_official")),
                "ru": memory.get("ru"), "en_official": text.get("en_official"),
                "method": memory.get("method") or ("official_cba_en" if text.get("en_official") else None),
                "model": memory.get("model"), "prompt_version": memory.get("prompt_version"),
                "reviewed": str(memory.get("reviewed")).casefold() == "true",
            })
        insert(connection, "translation", translation_records)
        import_integrated(connection)
        log.info("Columns repeating the previous period: %d", find_repeated_periods(connection))
        log.info("Series of two sections that publish the same indicator: %d pairs", match_series(connection))
        connection.execute((config.SQL_DIR / "views.sql").read_text(encoding="utf-8"))
        connection.execute((config.SQL_DIR / "qc.sql").read_text(encoding="utf-8"))
        errors = connection.execute("SELECT check_name, details FROM qc_summary WHERE status = 'ERROR'").fetchall()
        counts = dict(connection.execute("SELECT check_name, details FROM qc_summary").fetchall())
        connection.close()
        if errors:
            raise RuntimeError(f"Database quality checks failed: {errors}")
        temporary.replace(config.DUCKDB_PATH)
        log.info("Built %s: %s", config.DUCKDB_PATH, counts.get("generic_observations"))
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
        print(f"{status:5} {name:36} {details}")
    if any(status == "ERROR" for _, status, _ in rows):
        raise RuntimeError("Database has failed quality checks")
