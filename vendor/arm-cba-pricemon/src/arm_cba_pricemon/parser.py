import re
from collections import defaultdict
from datetime import date
from pathlib import Path

from lxml import etree, html

from . import config
from .utils import clean_text, read_json, stable_id
from .xlsx import Workbook

DATE_KEY = re.compile(r"^\d{4}-\d{2}-\d{2}$")

COMPARISONS = (
    ("previous_period", 5, False),
    ("same_period_previous_year", 7, False),
    ("december_previous_year", 6, False),
    ("same_period_previous_year_cumulative", 15, True),
)

INDICATORS = (
    ("cpi", "Consumer price index¹ (%)", "headline", None),
    ("core_adjusted", "Core inflation (Exclusion and Adjustment method) (%)", "core", None),
    ("core_exclusion", "Core inflation (Exclusion method) (%)", "core", None),
    ("coicop_01", "CPI, Food and non-alcoholic beverages (%)", "coicop", "01"),
    ("coicop_02", "CPI, Alcoholic beverages and tobacco (%)", "coicop", "02"),
    ("coicop_03", "CPI, Clothing and footwear (%)", "coicop", "03"),
    ("coicop_04", "CPI, Housing, water, electricity, gas and other fuels (%)", "coicop", "04"),
    ("coicop_05", "CPI, Furnishings, household equipment and routine maintenance of the house (%)", "coicop", "05"),
    ("coicop_06", "CPI, Health (%)", "coicop", "06"),
    ("coicop_07", "CPI, Transport (%)", "coicop", "07"),
    ("coicop_08", "CPI, Communication (%)", "coicop", "08"),
    ("coicop_09", "CPI, Recreation and culture (%)", "coicop", "09"),
    ("coicop_10", "CPI, Education (%)", "coicop", "10"),
    ("coicop_11", "CPI, Restaurants and hotels (%)", "coicop", "11"),
    ("coicop_12", "CPI, Miscellaneous goods and services (%)", "coicop", "12"),
    ("food_goods", "CPI, Food goods (%)", "broad_group", None),
    ("non_food_goods", "CPI, Non-food goods (%)", "broad_group", None),
    ("services", "CPI, Services (%)", "broad_group", None),
)


class SourceParser:
    def __init__(self, files: list[dict], pages: list[dict]):
        self.files = {(record["lang"], record["ext"]): record for record in files}
        self.pages = {record["lang"]: record for record in pages}
        self.json_payload = {}
        self.json_rows = {}
        self.observations = {}
        self.lineage = []
        self.raw_cells = []
        self.sheets = []
        self.placeholders = []
        self.texts = {}
        self.notes = []
        self.comparisons = []
        self.indicators = {}
        self.period_labels = {}
        self._parse_pages()
        self._parse_json()
        self._parse_xml()
        self._parse_xlsx()
        self._validate_coverage()

    def path(self, lang: str, ext: str) -> Path:
        return config.ROOT / self.files[(lang, ext)]["local_path"]

    def register_text(self, text_type: str, source_key: str, hy: str, en_official: str | None) -> str:
        hy = clean_text(hy)
        en_official = clean_text(en_official)
        if not hy:
            raise ValueError(f"Missing Armenian text for {text_type}/{source_key}")
        text_id = stable_id("text", text_type, source_key)
        record = {"text_id": text_id, "text_type": text_type, "source_key": source_key,
                  "hy": hy, "en_official": en_official}
        if text_id in self.texts and self.texts[text_id] != record:
            raise ValueError(f"Inconsistent source text for {text_type}/{source_key}")
        self.texts[text_id] = record
        return text_id

    def _parse_pages(self) -> None:
        options = {}
        for lang in config.LANGS:
            document = html.fromstring((config.ROOT / self.pages[lang]["local_path"]).read_bytes())
            options[lang] = {
                int(node.get("value")): clean_text(node.text_content())
                for node in document.xpath("//select[contains(@class, 'filter-calc-type')]/option")
            }
            duration = document.xpath("//select[contains(@class, 'duration')]/option[@selected]")[0]
            self.period_labels[lang] = clean_text(duration.text_content())
            note_nodes = document.xpath("//div[contains(@class, 'static-content-text')]")
            note = clean_text(" ".join(" ".join(node.itertext()) for node in note_nodes))
            if not note:
                raise ValueError(f"Source note not found on {lang} page")
            self.period_labels.setdefault("note", {})[lang] = note
        for order, (code, calc_type, cumulative) in enumerate(COMPARISONS, 1):
            text_id = self.register_text("comparison", code, options["hy"][calc_type], options["en"][calc_type])
            self.comparisons.append({
                "comparison_code": code, "calc_type_id": calc_type, "section_order": order,
                "period_code": "month", "is_cumulative": cumulative,
                "label_hy": options["hy"][calc_type], "label_en": options["en"][calc_type],
                "_text_id": text_id,
            })
        self.period_text_id = self.register_text("period", "month", self.period_labels["hy"], self.period_labels["en"])
        self.page_title_text_id = self.register_text(
            "page_title", "price_statistics", self.pages["hy"]["title"], self.pages["en"]["title"]
        )
        self.note_text_id = self.register_text(
            "source_note", "statistical_committee", self.period_labels["note"]["hy"], self.period_labels["note"]["en"]
        )
        self.notes.append({
            "note_id": stable_id("note", "statistical_committee"), "note_type": "source_attribution",
            "note_hy": self.period_labels["note"]["hy"], "note_en": self.period_labels["note"]["en"],
            "source_url": self.pages["en"]["url"], "_text_id": self.note_text_id,
        })
        self.unit_text_id = self.register_text("unit", "percent_index", "Գների ինդեքս (%)", "Price index (%)")

    @staticmethod
    def label_and_dates(row: dict) -> tuple[str, str, list[str]]:
        label_keys = [key for key in row if not DATE_KEY.match(key)]
        if len(label_keys) != 1:
            raise ValueError(f"Expected one indicator label field, got {label_keys}")
        label_key = label_keys[0]
        dates = [key for key in row if DATE_KEY.match(key)]
        return label_key, clean_text(row[label_key]), dates

    def observation_id(self, indicator_code: str, comparison_code: str, observation_date: str) -> str:
        return stable_id("obs", indicator_code, comparison_code, observation_date)

    def add_lineage(self, lang: str, ext: str, key: tuple, source_value: float, **extra) -> None:
        observation_id = self.observation_id(*key)
        canonical = self.observations[key]["value"]
        self.lineage.append({
            "observation_id": observation_id, "file_id": self.files[(lang, ext)]["file_id"],
            "lang": lang, "ext": ext, "source_value": float(source_value),
            "value_difference": float(source_value) - canonical,
            "sheet_index": extra.get("sheet_index"), "row_num": extra.get("row_num"),
            "col_num": extra.get("col_num"), "cell_ref": extra.get("cell_ref"),
            "source_section": extra.get("source_section"), "source_label": extra.get("source_label"),
        })

    def _parse_json(self) -> None:
        for lang in config.LANGS:
            payload = read_json(self.path(lang, "json"))
            if not isinstance(payload, dict) or len(payload) != len(COMPARISONS):
                raise ValueError(f"Unexpected {lang} JSON sections")
            self.json_payload[lang] = payload
        header_keys = set()
        for section_index, (comparison, _calc_type, _cumulative) in enumerate(COMPARISONS):
            en_section = list(self.json_payload["en"])[section_index]
            hy_section = list(self.json_payload["hy"])[section_index]
            en_rows = self.json_payload["en"][en_section]
            hy_rows = self.json_payload["hy"][hy_section]
            if len(en_rows) != len(hy_rows):
                raise ValueError(f"Language row-count mismatch in {comparison}")
            for lang, section, rows in (("en", en_section, en_rows), ("hy", hy_section, hy_rows)):
                self.json_rows.setdefault(lang, []).append([])
            for row_index, (en_row, hy_row) in enumerate(zip(en_rows, hy_rows, strict=True)):
                en_label_key, en_label, en_dates = self.label_and_dates(en_row)
                hy_label_key, hy_label, hy_dates = self.label_and_dates(hy_row)
                header_keys.update((("en", en_label_key), ("hy", hy_label_key)))
                if set(en_dates) != set(hy_dates):
                    raise ValueError(f"Language date mismatch in {comparison}, row {row_index + 1}")
                definition = next((item for item in INDICATORS if clean_text(item[1]) == en_label), None)
                if definition is None:
                    raise ValueError(f"Unknown English indicator label: {en_label!r}")
                code, _en_definition, family, coicop = definition
                for lang, label, section, row in (
                    ("en", en_label, en_section, en_row), ("hy", hy_label, hy_section, hy_row)
                ):
                    self.json_rows[lang][section_index].append({
                        "code": code, "label": label, "section": section, "row": row,
                    })
                if code not in self.indicators:
                    source_order = next(index for index, item in enumerate(INDICATORS, 1) if item[0] == code)
                    text_id = self.register_text("indicator", code, hy_label, en_label)
                    self.indicators[code] = {
                        "indicator_code": code, "source_order": source_order, "family": family,
                        "coicop_code": coicop, "label_hy": hy_label, "label_en": en_label, "_text_id": text_id,
                    }
                for observation_date in en_dates:
                    key = (code, comparison, observation_date)
                    value = float(en_row[observation_date])
                    if key not in self.observations:
                        parsed_date = date.fromisoformat(observation_date)
                        observation_id = self.observation_id(*key)
                        self.observations[key] = {
                            "observation_id": observation_id, "indicator_code": code,
                            "comparison_code": comparison, "observation_date": observation_date,
                            "period_year": parsed_date.year, "period_month": parsed_date.month,
                            "unit_code": "percent_index", "value": value,
                        }
                    self.add_lineage("en", "json", key, en_row[observation_date],
                                     source_section=en_section, source_label=en_label)
                    self.add_lineage("hy", "json", key, hy_row[observation_date],
                                     source_section=hy_section, source_label=hy_label)
        en_header = next(key for lang, key in header_keys if lang == "en")
        hy_header = next(key for lang, key in header_keys if lang == "hy")
        if len({key for _lang, key in header_keys}) != 2:
            raise ValueError("Inconsistent JSON indicator header names")
        self.header_text_id = self.register_text("column_header", "indicators", hy_header, en_header)

    def _parse_xml(self) -> None:
        for lang in config.LANGS:
            root = etree.fromstring(self.path(lang, "xml").read_bytes())
            expected = [(section_index, row) for section_index, rows in enumerate(self.json_rows[lang]) for row in rows]
            if len(root) != len(expected):
                raise ValueError(f"Unexpected {lang} XML row count: {len(root)} != {len(expected)}")
            for node, (section_index, expected_row) in zip(root, expected, strict=True):
                label = clean_text(node[0].text)
                if label != expected_row["label"]:
                    raise ValueError(f"XML label mismatch for {lang}: {label!r} != {expected_row['label']!r}")
                comparison = COMPARISONS[section_index][0]
                code = expected_row["code"]
                expected_dates = {key for key in expected_row["row"] if DATE_KEY.match(key)}
                actual_dates = {child.tag[1:] for child in node[1:] if DATE_KEY.match(child.tag[1:])}
                if actual_dates != expected_dates or len(node) != len(expected_dates) + 1:
                    raise ValueError(f"XML date mismatch for {lang}/{comparison}/{code}")
                for child in node[1:]:
                    observation_date = child.tag[1:]
                    key = (code, comparison, observation_date)
                    self.add_lineage(lang, "xml", key, float(child.text),
                                     source_section=node.tag, source_label=label)

    def raw_record(self, file_id: str, sheet_index: int, cell) -> dict:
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

    def _parse_xlsx(self) -> None:
        for lang in config.LANGS:
            file = self.files[(lang, "xlsx")]
            file_id = file["file_id"]
            seen_keys = set()
            with Workbook(self.path(lang, "xlsx")) as workbook:
                if len(workbook.sheets) != len(COMPARISONS):
                    raise ValueError(f"Unexpected {lang} XLSX sheet count")
                for section_index, sheet in enumerate(workbook.sheets):
                    comparison = COMPARISONS[section_index][0]
                    expected_rows = self.json_rows[lang][section_index]
                    rows = defaultdict(dict)
                    cells = list(workbook.iter_cells(sheet))
                    for cell in cells:
                        self.raw_cells.append(self.raw_record(file_id, sheet["index"], cell))
                        if cell.value is not None:
                            rows[cell.row][cell.col] = cell.value
                    title = clean_text(rows[1].get(1))
                    if title != clean_text(expected_rows[0]["section"]):
                        raise ValueError(f"XLSX section title mismatch for {file_id}/{sheet['name']}")
                    column_codes = {}
                    for column, expected in enumerate(expected_rows, 2):
                        label = clean_text(rows[2].get(column))
                        if label != expected["label"]:
                            raise ValueError(f"XLSX header mismatch for {file_id}/{sheet['name']} column {column}")
                        column_codes[column] = expected["code"]
                    parsed = 0
                    placeholder_count = 0
                    for row_num in sorted(row for row in rows if row >= 3):
                        raw_date = clean_text(rows[row_num].get(1))
                        if not raw_date or not DATE_KEY.match(raw_date):
                            raise ValueError(f"Invalid XLSX date at {file_id}/{sheet['name']} row {row_num}")
                        for column, code in column_codes.items():
                            if column not in rows[row_num]:
                                continue
                            value = rows[row_num][column]
                            if not isinstance(value, (int, float)) or isinstance(value, bool):
                                raise TypeError(f"Non-numeric XLSX observation at {file_id} row {row_num} column {column}")
                            key = (code, comparison, raw_date)
                            cell_ref = f"{self._column_letter(column)}{row_num}"
                            if key in self.observations:
                                self.add_lineage(lang, "xlsx", key, value, sheet_index=sheet["index"],
                                                 row_num=row_num, col_num=column, cell_ref=cell_ref,
                                                 source_section=title, source_label=rows[2][column])
                                seen_keys.add(key)
                                parsed += 1
                            elif float(value) == 0.0:
                                self.placeholders.append({
                                    "file_id": file_id, "sheet_index": sheet["index"], "row_num": row_num,
                                    "col_num": column, "cell_ref": cell_ref, "indicator_code": code,
                                    "observation_date": raw_date,
                                })
                                placeholder_count += 1
                            else:
                                raise ValueError(f"Unmapped non-zero XLSX value at {file_id}/{cell_ref}")
                    numeric_cells = sum(isinstance(cell.value, (int, float)) and not isinstance(cell.value, bool)
                                        for cell in cells)
                    self.sheets.append({
                        "file_id": file_id, "sheet_index": sheet["index"], "sheet_name": sheet["name"],
                        "comparison_code": comparison, "source_rows": len(rows), "n_cells": len(cells),
                        "numeric_cells": numeric_cells, "placeholder_zeros": placeholder_count,
                        "parsed_observations": parsed, "parse_status": "parsed",
                    })
            if seen_keys != set(self.observations):
                missing = len(set(self.observations) - seen_keys)
                raise ValueError(f"{file_id} is missing {missing} canonical observations")

    @staticmethod
    def _column_letter(number: int) -> str:
        result = ""
        while number:
            number, remainder = divmod(number - 1, 26)
            result = chr(65 + remainder) + result
        return result

    def _validate_coverage(self) -> None:
        expected = len(self.observations)
        counts = defaultdict(int)
        for record in self.lineage:
            counts[record["file_id"]] += 1
        bad = {file_id: count for file_id, count in counts.items() if count != expected}
        if len(counts) != 6 or bad:
            raise ValueError(f"Source lineage coverage mismatch: {dict(counts)}")

    def result(self) -> dict:
        return {
            "observations": list(self.observations.values()), "lineage": self.lineage,
            "raw_cells": self.raw_cells, "sheets": self.sheets, "placeholders": self.placeholders,
            "texts": list(self.texts.values()), "notes": self.notes,
            "comparisons": self.comparisons, "indicators": list(self.indicators.values()),
            "unit": {"unit_code": "percent_index", "label_hy": "Գների ինդեքս (%)", "label_en": "Price index (%)",
                     "value_kind": "index_percent", "_text_id": self.unit_text_id},
        }
