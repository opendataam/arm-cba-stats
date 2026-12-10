import json
import re
from datetime import date, datetime
from pathlib import Path

from lxml import etree
from openpyxl import load_workbook

from .utils import stable_id

CALC_BY_SHEET_INDEX = {1: 7, 2: 5, 3: 22, 4: 15, 5: 1}
CALC_TYPES = {
    1: {"code": "value", "name_en": "Value", "name_hy": "Արժեք", "unit_code": None},
    5: {"code": "qoq", "name_en": "Compared to the previous period", "name_hy": "Նախորդ ժամանակաշրջանի համեմատ", "unit_code": "percent"},
    7: {"code": "yoy", "name_en": "Compared to the same period of the previous year", "name_hy": "Նախորդ տարվա նույն ժամանակաշրջանի համեմատ", "unit_code": "percent"},
    15: {"code": "ytd_yoy", "name_en": "Compared to the same period of the previous year, cumulative", "name_hy": "Նախորդ տարվա նույն ժամանակաշրջանի համեմատ, կուտակային", "unit_code": "percent"},
    22: {"code": "base_index", "name_en": "Base index (2018 = 100)", "name_hy": "Բազիսային ինդեքս (2018 = 100)", "unit_code": "index_2018_100"},
}
UNITS = {
    "piece": {"name_en": "Transaction", "name_hy": "Գործարք", "value_kind": "count"},
    "billion_amd": {"name_en": "Billion Armenian dram", "name_hy": "Մլրդ ՀՀ դրամ", "value_kind": "monetary_amount"},
    "percent": {"name_en": "Percent", "name_hy": "Տոկոս", "value_kind": "percentage_change"},
    "index_2018_100": {"name_en": "Index, 2018 = 100", "name_hy": "Ինդեքս, 2018 = 100", "value_kind": "index_level"},
}


def geography(label: str) -> str:
    value = label.casefold().replace("  ", " ")
    for name, code in (
        ("yerevan-center", "YER_CENTER"),
        ("yerevan-east", "YER_EAST"),
        ("yerevan-north", "YER_NORTH"),
        ("yerevan-south", "YER_SOUTH"),
        ("yerevan-west", "YER_WEST"),
        ("outside yerevan", "OUTSIDE_YEREVAN"),
    ):
        if name in value:
            return code
    if re.search(r",\s*yerevan\b", value):
        return "YER"
    return "AM"


def parse_series(label: str, column: int) -> dict:
    normalized = re.sub(r"\s+", " ", label).strip()
    lower = normalized.casefold()
    if lower.startswith("number of"):
        kind, prefix, unit = "transaction_count", "count", "piece"
    elif lower.startswith("value of"):
        kind, prefix, unit = "transaction_value", "value", "billion_amd"
    else:
        kind, prefix, unit = "price_index", "index", None
    property_type = "house" if "individual house" in lower else "apartment" if "apartment" in lower else "residential"
    geo = geography(normalized)
    series_id = f"{prefix}_{property_type}_{geo.casefold()}"
    return {
        "series_id": series_id,
        "series_kind": kind,
        "property_type": property_type,
        "geography_code": geo,
        "unit_code": unit,
        "label_en": normalized,
        "source_column": column,
        "label_en_source": "official_cba",
    }


def parse_period(value) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def read_export(path, file_id: str):
    workbook = load_workbook(path, data_only=True, read_only=True)
    formula_workbook = load_workbook(path, data_only=False, read_only=True)
    raw_cells = []
    sheets = []
    series = {}
    observations = []
    sources = []
    for sheet_index, (sheet, formula_sheet) in enumerate(zip(workbook.worksheets, formula_workbook.worksheets, strict=True), 1):
        calc_type_id = CALC_BY_SHEET_INDEX.get(sheet_index)
        if calc_type_id is None:
            raise ValueError(f"Unexpected sheet {sheet.title!r} in {path}")
        rows = list(sheet.iter_rows())
        formula_rows = list(formula_sheet.iter_rows())
        numeric_cells = 0
        n_cells = 0
        parsed = 0
        headers = {}
        for row, formula_row in zip(rows, formula_rows, strict=True):
            for cell, formula_cell in zip(row, formula_row, strict=True):
                value = cell.value
                formula = formula_cell.value if formula_cell.data_type == "f" else None
                if value is None and formula is None:
                    continue
                n_cells += 1
                is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
                numeric_cells += int(is_number)
                raw_cells.append({
                    "file_id": file_id,
                    "sheet_index": sheet_index,
                    "row_num": cell.row,
                    "col_num": cell.column,
                    "cell_ref": cell.coordinate,
                    "cell_type": cell.data_type,
                    "value_text": value if isinstance(value, str) else None,
                    "value_number": float(value) if is_number else None,
                    "value_bool": value if isinstance(value, bool) else None,
                    "formula": formula,
                })
                if cell.row == 2 and cell.column >= 2 and isinstance(value, str):
                    headers[cell.column] = value
        if file_id.endswith("_en_xlsx"):
            for column, label in headers.items():
                record = parse_series(label, column)
                if record["series_id"] in series and series[record["series_id"]]["label_en"] != record["label_en"]:
                    raise ValueError(f"Conflicting series identifier for {label}")
                series[record["series_id"]] = record
        for row in rows[2:]:
            if not row or row[0].value is None:
                continue
            period = parse_period(row[0].value)
            for column, label in headers.items():
                cell = row[column - 1]
                if not isinstance(cell.value, (int, float)) or isinstance(cell.value, bool):
                    if cell.value is not None:
                        raise ValueError(f"Non-numeric observation at {file_id} {cell.coordinate}: {cell.value!r}")
                    continue
                parsed_record = parse_series(label, column)
                series_id = parsed_record["series_id"]
                observation_id = stable_id("obs", f"{series_id}|{calc_type_id}|{period.isoformat()}", 24)
                value = float(cell.value)
                observations.append({
                    "observation_id": observation_id,
                    "series_id": series_id,
                    "calc_type_id": calc_type_id,
                    "period_date": period,
                    "period_year": period.year,
                    "period_quarter": (period.month - 1) // 3 + 1,
                    "value": value,
                    "label_hy": None,
                })
                sources.append({
                    "observation_id": observation_id,
                    "file_id": file_id,
                    "sheet_index": sheet_index,
                    "row_num": cell.row,
                    "col_num": cell.column,
                    "cell_ref": cell.coordinate,
                    "source_value": value,
                })
                parsed += 1
        sheets.append({
            "file_id": file_id,
            "sheet_index": sheet_index,
            "sheet_name": sheet.title,
            "calc_type_id": calc_type_id,
            "source_rows": sheet.max_row,
            "source_columns": sheet.max_column,
            "n_cells": n_cells,
            "numeric_cells": numeric_cells,
            "parsed_observations": parsed,
            "parse_status": "parsed",
        })
    workbook.close()
    formula_workbook.close()
    return {"raw_cells": raw_cells, "sheets": sheets, "series": series, "observations": observations, "sources": sources}


def observation_values(observations) -> dict:
    return {(row["series_id"], row["calc_type_id"], row["period_date"].isoformat()): row["value"] for row in observations}


def compare_export_values(actual, expected, format_name: str) -> int:
    if actual.keys() != expected.keys():
        missing = len(expected.keys() - actual.keys())
        extra = len(actual.keys() - expected.keys())
        raise ValueError(f"{format_name}/XLSX observation keys differ: {missing} missing, {extra} extra")
    differences = [key for key in expected if abs(expected[key] - actual[key]) > 1e-9]
    if differences:
        raise ValueError(f"{format_name}/XLSX values differ at {len(differences)} keys; first: {differences[0]}")
    return len(actual)


def validate_json_export(path, observations) -> int:
    path = Path(path)
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    expected = observation_values(observations)
    actual = {}
    for sheet_index, (sheet_name, rows) in enumerate(payload.items(), 1):
        calc_type_id = CALC_BY_SHEET_INDEX[sheet_index]
        for row in rows:
            series_id = parse_series(row["Indicators"], 0)["series_id"]
            for key, value in row.items():
                if key == "Indicators":
                    continue
                actual[(series_id, calc_type_id, key)] = float(value)
    return compare_export_values(actual, expected, "JSON")


def validate_xml_export(path, observations) -> int:
    root = etree.parse(str(path)).getroot()
    expected = observation_values(observations)
    actual = {}
    position = 0
    for sheet_index, row_count in enumerate((10, 10, 10, 10, 18), 1):
        calc_type_id = CALC_BY_SHEET_INDEX[sheet_index]
        for row in list(root)[position:position + row_count]:
            series_id = parse_series(row.findtext("indicators"), 0)["series_id"]
            for node in row:
                if node.tag == "indicators":
                    continue
                actual[(series_id, calc_type_id, node.tag.removeprefix("_"))] = float(node.text)
        position += row_count
    return compare_export_values(actual, expected, "XML")
