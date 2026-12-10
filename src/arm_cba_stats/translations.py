import csv
import logging
import re
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from threading import local

import duckdb
import requests

from . import config
from .utils import clean_text, contains_armenian

log = logging.getLogger(__name__)
LABELS_PATH = config.TRANSLATIONS_DIR / "labels.csv"
OVERRIDES_PATH = config.TRANSLATIONS_DIR / "overrides.csv"
FIELDS = ("hy", "en", "ru", "method", "model", "prompt_version", "reviewed")
LANGUAGE_NAMES = {"hy": "Armenian", "en": "English", "ru": "Russian"}
PROMPT_VERSION = "translategemma-v1"


def sanitize_translation(value, target_lang: str, preserve_format: bool = False):
    if not value:
        return value
    result = str(value).strip()
    heading = re.compile(r"(?:\*\*)?(?:English|Russian|Armenian) Translation:(?:\*\*)?", re.IGNORECASE)
    headings = list(heading.finditer(result))
    if headings:
        result = result[headings[-1].end():].strip()
    marker = {"en": "Please translate the following", "ru": "Переведите следующий"}.get(target_lang)
    if marker and marker.casefold() in result.casefold():
        position = result.casefold().rfind(marker.casefold())
        colon = result.find(":", position)
        if colon >= 0 and result[colon + 1:].strip():
            result = result[colon + 1:].strip()
    if "\n\n" in result:
        blocks = []
        for block in result.split("\n\n"):
            lower = block.casefold()
            instruction = (
                "professional translator" in lower or "профессиональный переводчик" in lower
                or "produce only the" in lower or "please translate the following" in lower
                or "предоставьте только перевод" in lower or "переведите следующий" in lower
            )
            if not instruction:
                blocks.append(block)
        result = "\n\n".join(blocks).strip()
    return result.strip() if preserve_format else clean_text(result)


def invalid_translation(value, target_lang: str) -> bool:
    if not value:
        return False
    result = sanitize_translation(value, target_lang)
    if contains_armenian(result) and target_lang in ("en", "ru"):
        return True
    if "professional translator" in result.casefold() or "профессиональный переводчик" in result.casefold():
        return True
    return target_lang == "ru" and not re.search(r"[А-Яа-яЁё]", result)


def read_csv(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return {record["hy"]: dict(record) for record in csv.DictReader(stream) if record.get("hy")}


def imported_memories() -> dict[str, dict]:
    records = {}
    for path in sorted(config.VENDOR_DIR.glob("arm-cba-*/data/translations/*.csv")):
        if "override" in path.name:
            continue
        for hy, source in read_csv(path).items():
            record = {field: source.get(field, "") or "" for field in FIELDS}
            record["hy"] = hy
            if source.get("en_official") and not record["en"]:
                record["en"] = source["en_official"]
            records[hy] = record
    return records


def translation_map() -> dict[str, dict]:
    records = imported_memories()
    records.update(read_csv(LABELS_PATH))
    for hy, override in read_csv(OVERRIDES_PATH).items():
        records[hy] = {
            "hy": hy, "en": override.get("en"), "ru": override.get("ru"),
            "method": "manual_override", "model": None, "prompt_version": None, "reviewed": "true",
        }
    for record in records.values():
        for lang in ("en", "ru"):
            record[lang] = sanitize_translation(record.get(lang), lang)
    return records


def write_labels(records: dict[str, dict]) -> None:
    LABELS_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = LABELS_PATH.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        for hy in sorted(records):
            writer.writerow({field: records[hy].get(field, "") or "" for field in FIELDS})
    temporary.replace(LABELS_PATH)


def required_texts() -> dict[str, dict]:
    if not config.DUCKDB_PATH.exists():
        raise FileNotFoundError("Run the initial build before translation")
    connection = duckdb.connect(str(config.DUCKDB_PATH), read_only=True)
    rows = connection.execute("SELECT hy, en_official FROM source_text").fetchall()
    connection.close()
    return {hy: {"official_en": en} for hy, en in rows if contains_armenian(hy)}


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
            raise RuntimeError(f"LM Studio model {model!r} is unavailable; found {sorted(models)}")

    def start_server(self) -> None:
        executable = shutil.which("lms")
        if not executable and (Path.home() / ".lmstudio" / "bin" / "lms.exe").exists():
            executable = str(Path.home() / ".lmstudio" / "bin" / "lms.exe")
        if not executable:
            raise RuntimeError("LM Studio CLI 'lms' is unavailable")
        subprocess.run([executable, "server", "start"], check=True, capture_output=True, timeout=90)
        subprocess.run([executable, "load", self.model, "--ttl", "7200"], check=True, capture_output=True, timeout=180)

    def translate(self, text: str, source_lang: str, target_lang: str, preserve_format: bool = False, attempts: int = 3) -> str:
        if len(text) > 3000:
            pieces = re.split(r"(\n\s*\n|(?<=[.!?։])\s+)", text)
            sentences = ["".join(pieces[index:index + 2]) for index in range(0, len(pieces), 2)]
            chunks = []
            current = ""
            for sentence in sentences:
                if current and len(current) + len(sentence) + 1 > 3000:
                    chunks.append(current)
                    current = ""
                while len(sentence) > 3000:
                    if current:
                        chunks.append(current)
                        current = ""
                    chunks.append(sentence[:3000])
                    sentence = sentence[3000:]
                current = current + ("\n\n" if current and preserve_format else " " if current else "") + sentence
            if current:
                chunks.append(current)
            separator = "\n\n" if preserve_format else " "
            return separator.join(self.translate(chunk, source_lang, target_lang, preserve_format, attempts) for chunk in chunks)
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
            "model": self.model, "messages": [{"role": "user", "content": prompt}],
            "temperature": 0, "max_tokens": min(4096, max(256, len(text) + 256)),
        }
        last_error = None
        for attempt in range(attempts):
            try:
                response = self.session.post(f"{self.endpoint}/chat/completions", json=payload, timeout=300)
                response.raise_for_status()
                content = response.json()["choices"][0]["message"]["content"]
                result = sanitize_translation(content, target_lang, preserve_format=preserve_format)
                if not result:
                    raise ValueError("empty translation")
                if target_lang in ("en", "ru") and contains_armenian(result):
                    raise ValueError("translation unexpectedly retains Armenian")
                if target_lang == "ru" and not re.search(r"[А-Яа-яЁё]", result):
                    raise ValueError("Russian translation contains no Cyrillic")
                if target_lang == "hy" and not contains_armenian(result):
                    raise ValueError("Armenian translation contains no Armenian")
                return result
            except (requests.RequestException, KeyError, IndexError, ValueError) as error:
                last_error = error
                if attempt < attempts - 1:
                    if isinstance(error, requests.ConnectionError):
                        self.start_server()
                    time.sleep(2 * (attempt + 1))
        raise RuntimeError(f"TranslateGemma failed for {source_lang}->{target_lang}: {text[:120]!r}") from last_error


def translate(offline: bool = False, workers: int = 4) -> None:
    required = required_texts()
    existing = translation_map()
    overrides = read_csv(OVERRIDES_PATH)
    records = {}
    pending = []
    for hy, requirement in required.items():
        record = dict(existing.get(hy, {field: "" for field in FIELDS}))
        record["hy"] = hy
        if requirement["official_en"]:
            record["en"] = requirement["official_en"]
            methods = {part for part in record.get("method", "").split("+") if part and part != "translategemma_en"}
            methods.add("official_cba_en")
            record["method"] = "+".join(sorted(methods))
        records[hy] = record
        for lang in ("en", "ru"):
            if invalid_translation(record.get(lang), lang):
                record[lang] = ""
            if not record.get(lang) and hy not in overrides:
                pending.append((hy, lang))
    log.info("Translation memory: %d texts, %d missing outputs", len(records), len(pending))
    if offline:
        write_labels(records)
        return
    if not pending:
        write_labels(records)
        return
    thread_state = local()

    def run(item):
        hy, lang = item
        if not hasattr(thread_state, "translator"):
            thread_state.translator = LMStudioTranslator()
        translator = thread_state.translator
        record = records[hy]
        via_english = False
        try:
            target = translator.translate(hy, "hy", lang)
        except RuntimeError:
            if lang != "ru" or not record.get("en"):
                raise
            target = translator.translate(record["en"], "en", "ru")
            via_english = True
        return hy, lang, target, via_english, translator.model

    iterator = pending if workers == 1 else None
    if workers < 1:
        raise ValueError("workers must be at least 1")
    try:
        if iterator is not None:
            completed = map(run, iterator)
            executor = None
        else:
            executor = ThreadPoolExecutor(max_workers=workers)
            futures = [executor.submit(run, item) for item in pending]
            completed = (future.result() for future in as_completed(futures))
        for index, (hy, lang, target, via_english, model) in enumerate(completed, 1):
            record = records[hy]
            record[lang] = target
            methods = {part for part in record.get("method", "").split("+")
                       if part and not part.endswith(f"_{lang}") and part != "translategemma_en_ru"}
            methods.add("translategemma_en_ru" if via_english else f"translategemma_{lang}")
            record["method"] = "+".join(sorted(methods))
            record["model"] = model
            record["prompt_version"] = PROMPT_VERSION
            if index % 25 == 0 or index == len(pending):
                write_labels(records)
                log.info("Translated %d/%d missing outputs", index, len(pending))
    finally:
        if executor is not None:
            executor.shutdown(wait=True, cancel_futures=True)
        write_labels(records)
