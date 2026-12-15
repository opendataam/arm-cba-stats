import json
import logging
import re
from datetime import date
from pathlib import Path

from lxml import html

from . import config, series_meta
from .utils import clean_text, contains_armenian, read_json, stable_id

log = logging.getLogger(__name__)
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
YEAR = re.compile(r"^(?:19|20)\d{2}$")
MONTH = re.compile(r"^((?:19|20)\d{2})[-/.](\d{1,2})$")
QUARTER = re.compile(r"^((?:19|20)\d{2})[- ]?[Qq]([1-4])$")


def number(value):
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if not isinstance(value, str):
        return None
    text = value.strip().replace("\u00a0", "").replace(" ", "")
    if not text or text in {"-", "—", "–", "..", "..."}:
        return None
    negative = text.startswith("(") and text.endswith(")")
    if negative:
        text = text[1:-1]
    text = text.replace(",", ".") if text.count(",") == 1 and text.count(".") == 0 else text.replace(",", "")
    try:
        result = float(text)
        return -result if negative else result
    except ValueError:
        return None


def period(value: str, frequency: str | None = None) -> dict:
    """Parse a period label. CBA exports label periods by their last day (2025-03-31 for 2025 Q1).

    Calendar parts that are finer than the series frequency are left NULL: an annual value has no month
    or quarter, and a quarterly value has no month.
    """
    label = str(value)
    parsed = None
    if ISO_DATE.match(label):
        parsed = date.fromisoformat(label)
    elif YEAR.match(label):
        parsed = date(int(label), 1, 1)
    elif match := MONTH.match(label):
        parsed = date(int(match.group(1)), int(match.group(2)), 1)
    elif match := QUARTER.match(label):
        parsed = date(int(match.group(1)), (int(match.group(2)) - 1) * 3 + 1, 1)
    has_month = parsed is not None and frequency not in ("quarterly", "annual")
    has_quarter = parsed is not None and frequency != "annual"
    return {
        "period_label": label, "period_date": parsed,
        "period_year": parsed.year if parsed else None,
        "period_month": parsed.month if has_month else None,
        "period_quarter": (parsed.month - 1) // 3 + 1 if has_quarter else None,
    }


def date_key(key: str) -> bool:
    return bool(ISO_DATE.match(key) or YEAR.match(key) or MONTH.match(key) or QUARTER.match(key))


def find_tables(payload) -> list[dict]:
    tables = []

    def walk(value, path):
        if isinstance(value, dict):
            for key, child in value.items():
                walk(child, [*path, str(key)])
        elif isinstance(value, list):
            if value and all(isinstance(row, dict) for row in value):
                date_count = sum(any(date_key(str(key)) for key in row) for row in value)
                if date_count >= max(1, len(value) // 2):
                    tables.append({"label": " / ".join(path), "rows": value})
                    return
            for index, child in enumerate(value):
                walk(child, [*path, str(index)])

    walk(payload, [])
    return tables


def row_label(row: dict) -> str:
    for key, value in row.items():
        if not date_key(str(key)) and isinstance(value, str) and clean_text(value):
            return clean_text(value)
    for key in row:
        if not date_key(str(key)):
            return str(key)
    return "value"


def language_export(path: Path) -> list[dict]:
    payload = read_json(path)
    result = []
    for table in find_tables(payload):
        rows = []
        for row_index, row in enumerate(table["rows"], 1):
            metadata = {str(key): value for key, value in row.items() if not date_key(str(key))}
            values = {str(key): value for key, value in row.items() if date_key(str(key)) and number(value) is not None}
            rows.append({"row_index": row_index, "label": row_label(row),
                         "metadata": json.dumps(metadata, ensure_ascii=False), "values": values})
        result.append({**table, "rows": rows})
    return result


class SourceParser:
    def __init__(self, files: list[dict], pages: list[dict], translations: dict):
        self.files = files
        self.pages = pages
        self.translations = translations
        self.texts = {}
        self.datasets = {}
        self.series = []
        self.observations = []
        self.sources = []
        self.file_sections = {file["file_id"]: file["section_id"] for file in files}

    def translation_required(self, text_type: str, source_key: str) -> bool:
        if text_type in ("page_title", "page_note", "file_title", "series_label", "table_title", "document_text"):
            return True
        if text_type != "pdf_text":
            return False
        file_id = source_key.split("/", 1)[0]
        return self.file_sections.get(file_id) in (171, 330, 225, 138, 231)

    def translated(self, hy: str | None, lang: str):
        if not hy:
            return None
        record = self.translations.get(hy, {})
        if lang == "en":
            return record.get("en") or None
        return record.get(lang) or None

    def register_text(self, text_type: str, source_key: str, hy: str | None, en_official: str | None = None) -> str | None:
        hy = clean_text(hy)
        en_official = clean_text(en_official)
        if not hy or not contains_armenian(hy):
            return None
        text_id = stable_id("text", text_type, source_key)
        record = {"text_id": text_id, "text_type": text_type, "source_key": source_key,
                  "hy": hy, "en_official": en_official}
        previous = self.texts.get(text_id)
        if previous and previous != record:
            if not previous.get("en_official") and en_official:
                previous["en_official"] = en_official
            elif previous["hy"] != hy:
                raise ValueError(f"Inconsistent source text {text_type}/{source_key}")
        else:
            self.texts[text_id] = record
        return text_id

    def register_pages(self) -> None:
        by_section = {}
        for page in self.pages:
            if page.get("section_id") is not None:
                by_section.setdefault(page["section_id"], {})[page["lang"]] = page
        for identifier, pair in sorted(by_section.items()):
            en = pair.get("en", {})
            hy = pair.get("hy", {})
            title_hy = hy.get("title")
            title_en = en.get("title")
            dataset_id = f"cba_{identifier}"
            self.register_text("page_title", str(identifier), title_hy, title_en)
            self.datasets[dataset_id] = {
                "dataset_id": dataset_id, "section_id": identifier, "title_hy": title_hy,
                "title_en": title_en or self.translated(title_hy, "en"),
                "title_ru": self.translated(title_hy, "ru"), "source_url": en.get("url") or hy.get("url"),
                "integration": "cba_generic",
            }
            for file in self.files:
                if file["section_id"] == identifier and file["lang"] == "hy":
                    self.register_text("file_title", file["file_id"], file.get("title"))
            if hy.get("local_path") and (config.ROOT / hy["local_path"]).exists():
                document = html.fromstring((config.ROOT / hy["local_path"]).read_bytes())
                en_document = None
                if en.get("local_path") and (config.ROOT / en["local_path"]).exists():
                    en_document = html.fromstring((config.ROOT / en["local_path"]).read_bytes())
                hy_notes = document.xpath("//div[contains(@class, 'static-content-text')]")
                en_notes = en_document.xpath("//div[contains(@class, 'static-content-text')]") if en_document is not None else []
                for index, node in enumerate(hy_notes, 1):
                    official = clean_text(en_notes[index - 1].text_content()) if index <= len(en_notes) else None
                    self.register_text("page_note", f"{identifier}/{index}", node.text_content(), official)
        self.datasets["pricemon"] = {
            "dataset_id": "pricemon", "section_id": 27, "title_hy": "Գների վիճակագրություն",
            "title_en": "Price statistics", "title_ru": self.translated("Գների վիճակագրություն", "ru") or "Статистика цен",
            "source_url": "https://www.cba.am/en/statistics/price-statistics/27", "integration": "arm-cba-pricemon",
        }
        self.datasets["propmon"] = {
            "dataset_id": "propmon", "section_id": 277, "title_hy": "Բնակելի անշարժ գույքի գների ինդեքս",
            "title_en": "Residential Property Price Index",
            "title_ru": self.translated("Բնակելի անշարժ գույքի գների ինդեքս", "ru") or "Индекс цен на жилую недвижимость",
            "source_url": "https://www.cba.am/en/statistics/residential-property-price-index/277",
            "integration": "arm-cba-propmon",
        }

    def parse_exports(self) -> None:
        exports = {(row["section_id"], row["lang"], row["format"]): row for row in self.files
                   if row["file_kind"] == "data_export" and row["status"] == "ok"}
        sections = sorted({key[0] for key in exports if key[1:] == ("en", "json")})
        unit_rules = series_meta.load_unit_rules()
        canonical_sections = {}
        for identifier in sections:
            en_file = exports[(identifier, "en", "json")]
            hy_file = exports.get((identifier, "hy", "json"))
            dataset_id = f"cba_{identifier}"
            content = (en_file.get("sha256"), (hy_file or {}).get("sha256"))
            if content[0] and content in canonical_sections:
                # CBA serves the same complete export on several pages (e.g. sections 273 and 275 both return
                # the whole balance of payments). Normalize it once and link the other section to it.
                self.datasets[dataset_id]["duplicate_of"] = canonical_sections[content]
                log.info("Section %s export is byte-identical to %s; not normalized twice",
                         identifier, canonical_sections[content])
                continue
            canonical_sections[content] = dataset_id
            en_tables = language_export(config.ROOT / en_file["local_path"])
            hy_tables = language_export(config.ROOT / hy_file["local_path"]) if hy_file else []
            if not en_tables:
                log.warning("No dated table rows in %s", en_file["file_id"])
            for table_index in range(1, max(len(en_tables), len(hy_tables)) + 1):
                en_table = en_tables[table_index - 1] if table_index <= len(en_tables) else {"label": None, "rows": []}
                hy_table = hy_tables[table_index - 1] if table_index <= len(hy_tables) else {"label": None, "rows": []}
                self.register_text("table_title", f"{identifier}/{table_index}", hy_table["label"], en_table["label"])
                table_label = en_table["label"] or hy_table["label"]
                measure, frequency = series_meta.table_semantics(en_table["label"])
                occurrences = {}
                for row_index in range(1, max(len(en_table["rows"]), len(hy_table["rows"])) + 1):
                    en_row = en_table["rows"][row_index - 1] if row_index <= len(en_table["rows"]) else None
                    hy_row = hy_table["rows"][row_index - 1] if row_index <= len(hy_table["rows"]) else None
                    label_hy = hy_row["label"] if hy_row else None
                    label_en = en_row["label"] if en_row else self.translated(label_hy, "en")
                    text_id = self.register_text("series_label", f"{identifier}/{table_index}/{row_index}", label_hy, label_en)
                    identity_label = en_row["label"] if en_row else f"hy:{label_hy}"
                    normalized_label = series_meta.normalize(identity_label)
                    occurrences[normalized_label] = occurrences.get(normalized_label, 0) + 1
                    series_id = series_meta.series_id(identifier, frequency, measure, table_label, identity_label,
                                                      occurrences[normalized_label])
                    unit_code, unit_basis, unit_note = series_meta.resolve_unit(
                        dataset_id, label_en, label_hy, measure, unit_rules)
                    self.series.append({
                        "series_id": series_id, "dataset_id": dataset_id,
                        "source_kind": "json_export", "source_file_id": en_file["file_id"],
                        "table_key": series_meta.export_table_key(en_table["label"] or hy_table["label"]),
                        "table_label_ru": self.translated(hy_table["label"], "ru"),
                        "frequency": frequency, "measure_code": measure,
                        "unit_code": unit_code, "unit_basis": unit_basis, "unit_note": unit_note,
                        "table_index": table_index, "row_index": row_index,
                        "label_hy": label_hy, "label_en": label_en, "label_ru": self.translated(label_hy, "ru"),
                        "label_text_id": text_id, "table_label_hy": hy_table["label"], "table_label_en": en_table["label"],
                        "source_metadata": (en_row or hy_row)["metadata"],
                    })
                    series_observations = []
                    for period_label in sorted(set((en_row or {"values": {}})["values"]) | set((hy_row or {"values": {}})["values"])):
                        en_value = number(en_row["values"].get(period_label)) if en_row else None
                        hy_value = number(hy_row["values"].get(period_label)) if hy_row else None
                        canonical = en_value if en_value is not None else hy_value
                        if canonical is None:
                            continue
                        observation_id = stable_id("observation", series_id, period_label)
                        series_observations.append({"observation_id": observation_id, "series_id": series_id,
                                                    **period(period_label, frequency), "value": canonical})
                        for lang, row, file, source_value in (
                            ("en", en_row, en_file, en_value), ("hy", hy_row, hy_file, hy_value),
                        ):
                            if not row or source_value is None or file is None:
                                continue
                            raw = row["values"][period_label]
                            self.sources.append({
                                "observation_id": observation_id, "file_id": file["file_id"], "lang": lang,
                                "format": "json", "source_section": en_table["label"] if lang == "en" else hy_table["label"],
                                "source_label": row["label"], "source_period": period_label, "source_value": source_value,
                                "source_value_text": str(raw), "value_difference": source_value - canonical,
                            })
                    # Period labels are ISO dates, so label order is chronological.
                    statuses = series_meta.edge_zero_status([record["value"] for record in series_observations])
                    for record, status in zip(series_observations, statuses, strict=True):
                        record["value_status"] = status
                    self.observations.extend(series_observations)
            log.info("Parsed section %s: %d tables", identifier, len(en_tables))

    def register_workbook_label(self, value) -> None:
        value = clean_text(value)
        if contains_armenian(value):
            self.register_text("workbook_label", stable_id(value), value)
