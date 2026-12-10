import csv
import logging
import re
import shutil
import subprocess
import time
from pathlib import Path

import duckdb
import requests

from . import config
from .utils import clean_text, stable_id

log = logging.getLogger(__name__)
LABELS_PATH = config.TRANSLATIONS_DIR / "labels.csv"
OVERRIDES_PATH = config.TRANSLATIONS_DIR / "overrides.csv"
FIELDS = ("text_id", "hy", "en", "ru", "method", "model", "reviewed")
LANGUAGE_NAMES = {"hy": "Armenian", "en": "English", "ru": "Russian"}


def contains_armenian(value) -> bool:
    return bool(value and re.search(r"[\u0531-\u0587]", str(value)))


def sanitize_translation(value, target_lang: str):
    if not value:
        return value
    result = str(value).strip()
    translation_heading = re.compile(r"(?:\*\*)?(?:English|Russian|Armenian) Translation:(?:\*\*)?", re.IGNORECASE)
    headings = list(translation_heading.finditer(result))
    if headings:
        result = result[headings[-1].end():].strip()
    markers = {
        "en": "Please translate the following",
        "ru": "Переведите следующий",
    }
    marker = markers.get(target_lang)
    if marker and marker.casefold() in result.casefold():
        position = result.casefold().rfind(marker.casefold())
        colon = result.find(":", position)
        if colon >= 0 and result[colon + 1:].strip():
            result = result[colon + 1:].strip()
    if result.casefold().startswith("you are a professional translator") and "source text:" in result.casefold():
        position = result.casefold().rfind("source text:")
        result = result[position + len("source text:"):].strip()
    if "\n\n" in result:
        blocks = result.split("\n\n")
        first = blocks[0].casefold()
        is_prompt = ("professional" in first or "профессиональный переводчик" in first
                     or ("թարգմանիչ" in first and "անգլերեն" in first and "հայերեն" in first))
        if is_prompt:
            candidates = []
            for block in blocks[1:]:
                lower = block.casefold()
                if "professional" in lower or "профессиональный переводчик" in lower or "պրոֆեսիոնալ" in lower:
                    continue
                if ((target_lang == "hy" and contains_armenian(block))
                        or (target_lang == "ru" and re.search(r"[А-Яа-яЁё]", block))
                        or (target_lang == "en" and re.search(r"[A-Za-z]", block) and not contains_armenian(block))):
                    candidates.append(block)
            result = "\n\n".join(candidates).strip() if candidates else ""
    if "\n\n" in result:
        clean_blocks = []
        for block in result.split("\n\n"):
            lower = block.casefold()
            is_instruction = (
                "produce only the" in lower or "please translate the following" in lower
                or "предоставьте только перевод" in lower or "переведите следующий" in lower
                or ("պիտանի է" in lower and "թարգման" in lower)
                or "խնդրում եմ թարգմանել" in lower
            )
            if not is_instruction:
                clean_blocks.append(block)
        result = "\n\n".join(clean_blocks).strip()
    return result


def invalid_translation(value, target_lang: str) -> bool:
    if not value:
        return False
    result = sanitize_translation(value, target_lang)
    if contains_armenian(result) and target_lang in ("en", "ru"):
        return True
    if "professional translator" in result.casefold() or "профессиональный переводчик" in result.casefold():
        return True
    return target_lang == "ru" and not re.search(r"[А-Яа-яЁё]", result)


def read_csv(path) -> dict[str, dict]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as stream:
        return {record["hy"]: record for record in csv.DictReader(stream) if record.get("hy")}


def translation_map() -> dict[str, dict]:
    records = read_csv(LABELS_PATH)
    for record in records.values():
        for lang in ("en", "ru"):
            record[lang] = sanitize_translation(record.get(lang), lang)
    for source_text, override in read_csv(OVERRIDES_PATH).items():
        records[source_text] = {
            "text_id": stable_id("translation", source_text),
            "hy": source_text,
            "en": override.get("en"),
            "ru": override.get("ru"),
            "method": "manual_override",
            "model": None,
            "reviewed": "true",
        }
    return records


def translated(records, source_text, lang: str):
    if source_text is None or lang == "hy":
        return source_text
    record = records.get(source_text)
    return (record.get(lang) or None) if record else None


def write_labels(records: dict[str, dict]) -> None:
    LABELS_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = LABELS_PATH.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        for source_text in sorted(records):
            record = records[source_text]
            for lang in ("en", "ru"):
                record[lang] = sanitize_translation(record.get(lang), lang)
            writer.writerow({field: record.get(field, "") or "" for field in FIELDS})
    temporary.replace(LABELS_PATH)


def required_texts(db_path=None) -> dict[str, dict]:
    db_path = db_path or config.DUCKDB_PATH
    connection = duckdb.connect(str(db_path), read_only=True)
    records = {}
    queries = [
        ("SELECT label_hy, label_en FROM dim_series", "official_cba_en"),
        ("SELECT name_hy, name_en FROM dim_calc_type", "official_cba_en"),
        ("SELECT name_hy, NULL FROM dim_unit", None),
        ("SELECT text_hy, NULL FROM pdf_text_unit", None),
        ("SELECT h.title, e.title_en FROM meta_page h JOIN meta_page e ON h.page_kind = e.page_kind AND e.lang = 'en' WHERE h.lang = 'hy'", "official_cba_en"),
        ("SELECT h.title, e.title_en FROM meta_file h JOIN meta_file e ON h.document_key = e.document_key AND h.format = e.format AND e.source_lang = 'en' WHERE h.source_lang = 'hy'", "official_cba_en"),
    ]
    for query, method in queries:
        for source_text, official_en in connection.execute(query).fetchall():
            source_text = clean_text(source_text)
            if contains_armenian(source_text):
                records[source_text] = {"official_en": clean_text(official_en) or None, "method": method}
    connection.close()
    return records


class LMStudioTranslator:
    def __init__(self, model: str = config.LM_STUDIO_MODEL, endpoint: str = config.LM_STUDIO_URL):
        self.model = model
        self.endpoint = endpoint.rstrip("/")
        self.session = requests.Session()
        try:
            response = self.session.get(f"{self.endpoint}/models", timeout=30)
            response.raise_for_status()
        except requests.ConnectionError:
            self.start_server()
            response = self.session.get(f"{self.endpoint}/models", timeout=30)
            response.raise_for_status()
        models = {item["id"]: item for item in response.json().get("data", [])}
        if model not in models:
            raise RuntimeError(f"LM Studio model {model!r} is not available; found {sorted(models)}")

    def start_server(self) -> None:
        executable = shutil.which("lms")
        if not executable and (Path.home() / ".lmstudio" / "bin" / "lms.exe").exists():
            executable = str(Path.home() / ".lmstudio" / "bin" / "lms.exe")
        if not executable:
            raise RuntimeError("LM Studio CLI 'lms' is not available")
        log.warning("Restarting the local LM Studio server and loading %s", self.model)
        subprocess.run([executable, "server", "start"], check=True, capture_output=True, timeout=90)
        subprocess.run([executable, "load", self.model, "--ttl", "7200"], check=True, capture_output=True, timeout=180)

    def translate(self, text: str, source_lang: str, target_lang: str, preserve_format: bool = False, attempts: int = 3) -> str:
        source_name = LANGUAGE_NAMES[source_lang]
        target_name = LANGUAGE_NAMES[target_lang]
        prompt = (
            f"You are a professional {source_name} ({source_lang}) to {target_name} ({target_lang}) translator. "
            f"Your goal is to accurately convey the meaning and nuances of the original {source_name} text while adhering to "
            f"{target_name} grammar, vocabulary, and cultural sensitivities.\n"
            f"Produce only the {target_name} translation, without any additional explanations or commentary. "
            f"Please translate the following {source_name} text into {target_name}:\n\n\n{text}\n"
        )
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
            "max_tokens": min(4096, max(256, len(text) + 256)),
        }
        last_error = None
        for attempt in range(attempts):
            if attempt and len(text) < 200:
                official_instruction = f"Please translate the following {source_name} text into {target_name}:"
                heading_instruction = f"The following short text is a heading in software documentation. Translate this complete heading into {target_name}:"
                payload["messages"][0]["content"] = prompt.replace(official_instruction, heading_instruction)
            try:
                response = self.session.post(f"{self.endpoint}/chat/completions", json=payload, timeout=300)
                response.raise_for_status()
                content = response.json()["choices"][0]["message"]["content"]
                result = content.strip() if preserve_format else clean_text(content)
                result = sanitize_translation(result, target_lang)
                if not result:
                    raise ValueError("empty translation")
                if target_lang in ("en", "ru") and contains_armenian(result):
                    raise ValueError("translation unexpectedly retains Armenian text")
                if target_lang == "ru" and not re.search(r"[А-Яа-яЁё]", result):
                    raise ValueError("Russian translation contains no Cyrillic text")
                if target_lang == "hy" and not contains_armenian(result):
                    raise ValueError("Armenian translation contains no Armenian text")
                return result
            except (requests.RequestException, KeyError, IndexError, ValueError) as error:
                last_error = error
                if attempt < attempts - 1:
                    if isinstance(error, requests.ConnectionError):
                        self.start_server()
                    time.sleep(2 * (attempt + 1))
        raise RuntimeError(f"Translategemma failed for {source_lang}->{target_lang}: {text[:120]!r}") from last_error


def translate(offline: bool = False) -> None:
    required = required_texts()
    existing = read_csv(LABELS_PATH)
    overrides = read_csv(OVERRIDES_PATH)
    records = {}
    pending = []
    for source_text, requirement in required.items():
        record = existing.get(source_text, {
            "text_id": stable_id("translation", source_text), "hy": source_text,
            "en": "", "ru": "", "method": "", "model": "", "reviewed": "false",
        })
        record["hy"] = source_text
        record["text_id"] = stable_id("translation", source_text)
        if requirement["official_en"]:
            record["en"] = requirement["official_en"]
            methods = {part for part in record.get("method", "").split("+") if part and part != "translategemma_en"}
            if requirement["method"]:
                methods.add(requirement["method"])
            record["method"] = "+".join(sorted(methods))
        records[source_text] = record
        for lang in ("en", "ru"):
            if invalid_translation(record.get(lang), lang):
                record[lang] = ""
                methods = {part for part in record.get("method", "").split("+") if part and part != f"translategemma_{lang}"}
                record["method"] = "+".join(sorted(methods))
            if not record.get(lang) and source_text not in overrides:
                pending.append((source_text, lang))
    log.info("Translation memory: %d texts, %d missing translations", len(records), len(pending))
    if offline:
        write_labels(records)
        return
    translator = LMStudioTranslator() if pending else None
    try:
        for index, (source_text, lang) in enumerate(pending, 1):
            record = records[source_text]
            via_english = False
            try:
                target = translator.translate(source_text, "hy", lang)
            except RuntimeError:
                if lang != "ru" or not record.get("en"):
                    raise
                target = translator.translate(record["en"], "en", "ru")
                via_english = True
                log.warning("Used Translategemma HY->EN->RU fallback for %s", source_text[:100])
            record[lang] = target
            methods = {part for part in record.get("method", "").split("+") if part and not part.endswith(f"_{lang}")}
            methods.add("translategemma_en_ru" if via_english else f"translategemma_{lang}")
            record["method"] = "+".join(sorted(methods))
            record["model"] = translator.model
            if index % 5 == 0 or index == len(pending):
                write_labels(records)
                log.info("Translated %d/%d missing strings", index, len(pending))
    finally:
        write_labels(records)
