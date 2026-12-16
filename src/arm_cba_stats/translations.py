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
PROMPT_VERSION = "translategemma-v2-numbered-batches"
MAX_SEGMENT_CHARS = 700
MAX_BATCH_CHARS = 700
CODE_LATIN = dict(zip("ԱԲԳԴԵԶԷԸԹԺԻԼԽԾԿՀՁՂՃՄՅՆՇՈՉՊՋՌՍՎՏՐՑՓՔՕՖ",
                      ("A", "B", "G", "D", "E", "Z", "E", "E", "T", "Zh", "I", "L", "Kh", "Ts", "K", "H", "Dz", "Gh", "Ch", "M", "Y", "N", "Sh", "O", "Ch", "P", "J", "R", "S", "V", "T", "R", "C", "P", "Q", "O", "F"), strict=True))
CODE_CYRILLIC = dict(zip("ԱԲԳԴԵԶԷԸԹԺԻԼԽԾԿՀՁՂՃՄՅՆՇՈՉՊՋՌՍՎՏՐՑՓՔՕՖ",
                         ("А", "Б", "Г", "Д", "Е", "З", "Э", "Э", "Т", "Ж", "И", "Л", "Х", "Ц", "К", "Н", "Дз", "Г", "Ч", "М", "Й", "Н", "Ш", "О", "Ч", "П", "Дж", "Р", "С", "В", "Т", "Р", "Ц", "П", "К", "О", "Ф"), strict=True))


def code_translation(text: str, target_lang: str) -> str | None:
    common = {"վերաբերյալ չկա:": ("No data available", "Нет данных")}
    if text in common:
        return common[text][0] if target_lang == "en" else common[text][1]
    if len(text) > 12 or not contains_armenian(text) or not re.fullmatch(r"[\d\s\W_Ա-ֆ]+", text):
        return None
    alphabet = CODE_LATIN if target_lang == "en" else CODE_CYRILLIC
    return "".join(alphabet.get(char.upper(), char) for char in text)


def sanitize_translation(value, target_lang: str, preserve_format: bool = False):
    if not value:
        return value
    result = str(value).strip()
    # The model sometimes repeats the translation prompt before the translation ("Translate the following text
    # from Armenian (hy) into Russian (ru). ... do not add comments. <translation>") or writes its own instruction
    # and quotes the translation after it ("You are a professional Armenian translator ...: \"<translation>\"").
    echoed = re.match(r"(?is)^translate the following text from .*(?:do not add comments|return only the \w+ translation)\.\s*",
                      result)
    if echoed:
        result = result[echoed.end():].strip()
    if re.match(r"(?i)^you are a professional\b", result) and "\n\n" not in result:
        quoted = re.search(r":\s*[\"“«](.+)[\"”»]\s*$", result, re.DOTALL)
        result = quoted.group(1).strip() if quoted else ""
    heading = re.compile(r"(?:\*\*)?(?:(?:English|Russian|Armenian)\s+)?Translation:(?:\*\*)?", re.IGNORECASE)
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
                or ("պրոֆեսիոնալ" in lower and "թարգման" in lower)
            )
            if not instruction:
                blocks.append(block)
        result = "\n\n".join(blocks).strip()
    if target_lang in ("en", "ru"):
        official_terms = {
            "ՀԱՅԱՍՏԱՆԻ ՀԱՆՐԱՊԵՏՈՒԹՅՈՒՆ": "Republic of Armenia" if target_lang == "en" else "Республика Армения",
            "Հայաստանի Հանրապետություն": "Republic of Armenia" if target_lang == "en" else "Республика Армения",
            "ԴՐԱՄ": "DRAM" if target_lang == "en" else "драм",
            "վերաբերյալ չկա:": "No data available" if target_lang == "en" else "Нет данных",
        }
        for source, target in official_terms.items():
            result = result.replace(source, target)
        latin = dict(zip("ԱԲԳԴԵԶԷԸԹԺԻԼԽԾԿՀՁՂՃՄՅՆՇՈՉՊՋՌՍՎՏՐՑՓՔՕՖ",
                         ("A", "B", "G", "D", "E", "Z", "E", "E", "T", "Zh", "I", "L", "Kh", "Ts", "K", "H", "Dz", "Gh", "Ch", "M", "Y", "N", "Sh", "O", "Ch", "P", "J", "R", "S", "V", "T", "R", "C", "P", "Q", "O", "F"), strict=True))
        for source, target in latin.items():
            result = re.sub(rf"(?<=\d[-–—]){source}", target, result)
            result = re.sub(rf"(?<=\d[-–—]){source.lower()}", target.lower(), result)
    if target_lang == "ru":
        # TranslateGemma often renders the Armenian dram as a "drachma".
        result = re.sub(r"(?<![А-Яа-яЁё])([Дд])рахм", r"\1рам", result)
        stripped = result.strip()
        if (not preserve_format and len(stripped) <= 150 and stripped.endswith(".") and not stripped.endswith("..")
                and ". " not in stripped and "\n" not in stripped):
            # Labels and titles are not sentences: drop the period the model appends.
            result = stripped[:-1]
    return result.strip() if preserve_format else clean_text(result)


def language_neutral_identifier(value: str) -> bool:
    text = value.strip()
    if re.search(r"\.\s*[A-Za-z0-9]{1,8}$", text) or re.match(r"^https?://", text):
        return True
    return len(text) <= 12 and bool(re.fullmatch(r"[A-Za-z0-9_.:/\\()\s\-]+", text)) and any(char.isdigit() for char in text)


def invalid_translation(value, target_lang: str) -> bool:
    if not value:
        return False
    result = sanitize_translation(value, target_lang)
    if target_lang == "ru" and language_neutral_identifier(result):
        return False
    if contains_armenian(result) and target_lang in ("en", "ru"):
        return True
    lower = result.casefold()
    if any(marker in lower for marker in ("professional translator", "профессиональный переводчик",
                                           "translate the following text", "you are a professional")):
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
        writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        for hy in sorted(records):
            writer.writerow({field: records[hy].get(field, "") or "" for field in FIELDS})
    temporary.replace(LABELS_PATH)


def required_texts() -> dict[str, dict]:
    if not config.DUCKDB_PATH.exists():
        raise FileNotFoundError("Run the initial build before translation")
    connection = duckdb.connect(str(config.DUCKDB_PATH), read_only=True)
    rows = connection.execute("SELECT hy, en_official FROM v_translation_required").fetchall()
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
        if len(text) > MAX_SEGMENT_CHARS:
            pieces = re.split(r"(\n\s*\n|(?<=[.!?։])\s+)", text)
            sentences = ["".join(pieces[index:index + 2]) for index in range(0, len(pieces), 2)]
            chunks = []
            current = ""
            for sentence in sentences:
                if current and len(current) + len(sentence) + 1 > MAX_SEGMENT_CHARS:
                    chunks.append(current)
                    current = ""
                while len(sentence) > MAX_SEGMENT_CHARS:
                    if current:
                        chunks.append(current)
                        current = ""
                    chunks.append(sentence[:MAX_SEGMENT_CHARS])
                    sentence = sentence[MAX_SEGMENT_CHARS:]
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
            if attempt == 1:
                payload["messages"][0]["content"] = (
                    f"Translate the following text from {source_name} ({source_lang}) into {target_name} ({target_lang}). "
                    f"Translate every word and abbreviation, but preserve all numbers and numeric formatting. "
                    f"Return only the {target_name} translation. Do not repeat the prompt or source text and do not add comments.\n\n{text}"
                )
            elif attempt >= 2:
                payload["messages"][0]["content"] = (
                    f"Translate all Armenian content in the following text into {target_name} ({target_lang}). "
                    f"Transliterate proper nouns and abbreviations when necessary. Preserve numbers. "
                    f"The response must contain no Armenian letters, no prompt repetition and no commentary.\n\n{text}"
                )
            try:
                response = self.session.post(f"{self.endpoint}/chat/completions", json=payload, timeout=300)
                response.raise_for_status()
                content = response.json()["choices"][0]["message"]["content"]
                result = sanitize_translation(content, target_lang, preserve_format=preserve_format)
                if not result:
                    raise ValueError("empty translation")
                if any(marker in result for marker in ("[Data or category]", "[Symbols/Abbreviations]", "Likely representing")):
                    raise ValueError("translation contains unresolved placeholders")
                if target_lang in ("en", "ru") and contains_armenian(result):
                    raise ValueError("translation unexpectedly retains Armenian")
                if target_lang == "ru" and not re.search(r"[А-Яа-яЁё]", result) and not language_neutral_identifier(result):
                    raise ValueError("Russian translation contains no Cyrillic")
                if target_lang == "hy" and not contains_armenian(result):
                    raise ValueError("Armenian translation contains no Armenian")
                return result
            except (requests.RequestException, KeyError, IndexError, ValueError) as error:
                if isinstance(error, requests.HTTPError) and error.response is not None:
                    log.warning("LM Studio HTTP %s: %s", error.response.status_code, error.response.text[:500])
                    if error.response.status_code == 400 and "Context size" in error.response.text and len(text) > 400:
                        midpoint = len(text) // 2
                        positions = [text.rfind(marker, 0, midpoint) for marker in (". ", "։ ", "\n", " ")]
                        split_at = max(positions)
                        if split_at < len(text) // 4:
                            split_at = midpoint
                        left = text[:split_at].strip()
                        right = text[split_at:].strip()
                        log.warning("Splitting a context-heavy translation segment into %d and %d characters", len(left), len(right))
                        separator = "\n\n" if preserve_format else " "
                        return separator.join((
                            self.translate(left, source_lang, target_lang, preserve_format, attempts),
                            self.translate(right, source_lang, target_lang, preserve_format, attempts),
                        ))
                if isinstance(error, ValueError) and len(text) > 350 and any(
                    marker in str(error) for marker in ("retains Armenian", "no Cyrillic")
                ):
                    midpoint = len(text) // 2
                    positions = [text.rfind(marker, 0, midpoint) for marker in (". ", "։ ", "\n", " ")]
                    split_at = max(positions)
                    if split_at < len(text) // 4:
                        split_at = midpoint
                    left = text[:split_at].strip()
                    right = text[split_at:].strip()
                    log.warning("Splitting a language-heavy translation segment into %d and %d characters", len(left), len(right))
                    separator = "\n\n" if preserve_format else " "
                    return separator.join((
                        self.translate(left, source_lang, target_lang, preserve_format, attempts),
                        self.translate(right, source_lang, target_lang, preserve_format, attempts),
                    ))
                last_error = error
                if attempt < attempts - 1:
                    if isinstance(error, requests.ConnectionError):
                        self.start_server()
                    time.sleep(2 * (attempt + 1))
        raise RuntimeError(f"TranslateGemma failed for {source_lang}->{target_lang}: {text[:120]!r}") from last_error

    def translate_batch(self, texts: list[str], source_lang: str, target_lang: str) -> list[str]:
        source_name = LANGUAGE_NAMES[source_lang]
        target_name = LANGUAGE_NAMES[target_lang]
        numbered = "\n".join(f"{index}. {text}" for index, text in enumerate(texts, 1))
        prompt = (
            f"You are a professional {source_name} ({source_lang}) to {target_name} ({target_lang}) translator. "
            f"Translate each numbered item into {target_name}. Return only the translated numbered list with exactly "
            f"the same {len(texts)} item numbers, one item per line. Do not add explanations.\n\n{numbered}"
        )
        payload = {
            "model": self.model, "messages": [{"role": "user", "content": prompt}], "temperature": 0,
            "max_tokens": min(4096, max(512, sum(len(text) for text in texts) + 512)),
        }
        last_error = None
        for attempt in range(2):
            try:
                response = self.session.post(f"{self.endpoint}/chat/completions", json=payload, timeout=300)
                response.raise_for_status()
                content = response.json()["choices"][0]["message"]["content"].strip()
                markers = list(re.finditer(r"(?m)^\s*(?:\*\*)?(\d+)[.)](?:\*\*)?\s+", content))
                if [int(marker.group(1)) for marker in markers] != list(range(1, len(texts) + 1)):
                    raise ValueError("batch translation numbering mismatch")
                results = []
                for index, marker in enumerate(markers):
                    end = markers[index + 1].start() if index + 1 < len(markers) else len(content)
                    value = sanitize_translation(content[marker.end():end], target_lang)
                    if invalid_translation(value, target_lang):
                        raise ValueError(f"invalid batch item {index + 1}")
                    results.append(value)
                return results
            except (requests.RequestException, KeyError, IndexError, ValueError) as error:
                last_error = error
                if isinstance(error, requests.HTTPError) and error.response is not None:
                    log.warning("LM Studio batch HTTP %s: %s", error.response.status_code, error.response.text[:500])
                if attempt == 0:
                    time.sleep(2)
        raise RuntimeError(f"TranslateGemma batch failed for {source_lang}->{target_lang}") from last_error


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
            try:
                target = translator.translate(hy, "hy", lang)
            except RuntimeError:
                if lang != "ru" or not record.get("en"):
                    raise
                target = translator.translate(record["en"], "en", "ru")
                via_english = True
        except RuntimeError as error:
            code = code_translation(hy, lang)
            if code is not None and not invalid_translation(code, lang):
                return [(hy, lang, code, "code", translator.model)]
            log.error("Translation left pending after retries (%s->%s): %s; %s", "hy", lang, hy[:160], error)
            return []
        return [(hy, lang, target, via_english, translator.model)]

    def run_batch(items):
        if len(items) == 1:
            return run(items[0])
        if not hasattr(thread_state, "translator"):
            thread_state.translator = LMStudioTranslator()
        translator = thread_state.translator
        try:
            targets = translator.translate_batch([hy for hy, _ in items], "hy", items[0][1])
            return [(hy, lang, target, False, translator.model) for (hy, lang), target in zip(items, targets, strict=True)]
        except RuntimeError:
            results = []
            for item in items:
                results.extend(run(item))
            return results

    batches = []
    for lang in ("en", "ru"):
        current = []
        current_chars = 0
        for item in (item for item in pending if item[1] == lang):
            if len(item[0]) > MAX_SEGMENT_CHARS:
                if current:
                    batches.append(current)
                    current = []
                    current_chars = 0
                batches.append([item])
                continue
            if current and (len(current) >= 10 or current_chars + len(item[0]) > MAX_BATCH_CHARS):
                batches.append(current)
                current = []
                current_chars = 0
            current.append(item)
            current_chars += len(item[0])
        if current:
            batches.append(current)
    if workers < 1:
        raise ValueError("workers must be at least 1")
    log.info("Translation work: %d batches, %d workers", len(batches), workers)
    executor = None
    try:
        if workers == 1:
            completed = map(run_batch, batches)
        else:
            executor = ThreadPoolExecutor(max_workers=workers)
            futures = [executor.submit(run_batch, batch) for batch in batches]
            completed = (future.result() for future in as_completed(futures))
        translated_count = 0
        saved_count = 0
        for results in completed:
            for hy, lang, target, via_english, model in results:
                record = records[hy]
                record[lang] = target
                methods = {part for part in record.get("method", "").split("+")
                           if part and not part.endswith(f"_{lang}") and part != "translategemma_en_ru"}
                if via_english == "code":
                    methods.add("deterministic_code")
                else:
                    methods.add("translategemma_en_ru" if via_english else f"translategemma_{lang}")
                record["method"] = "+".join(sorted(methods))
                record["model"] = model
                record["prompt_version"] = PROMPT_VERSION
                translated_count += 1
            if translated_count - saved_count >= 25 or translated_count == len(pending):
                write_labels(records)
                saved_count = translated_count
                log.info("Translated %d/%d missing outputs", translated_count, len(pending))
        log.info("Translation run finished: %d successful, %d left pending", translated_count, len(pending) - translated_count)
    finally:
        if executor is not None:
            executor.shutdown(wait=True, cancel_futures=True)
        write_labels(records)
