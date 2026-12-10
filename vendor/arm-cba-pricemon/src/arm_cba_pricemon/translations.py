import csv
import logging
import re

import duckdb

from . import config
from .http import Client
from .utils import clean_text

log = logging.getLogger(__name__)
LABELS_PATH = config.TRANSLATIONS_DIR / "labels.csv"
OVERRIDES_PATH = config.TRANSLATIONS_DIR / "overrides.csv"
FIELDS = ("text_id", "text_type", "source_key", "hy", "en", "ru", "en_official", "method", "model", "prompt_version", "reviewed")
OVERRIDE_FIELDS = ("text_id", "en", "ru", "reviewed")


def contains_armenian(value) -> bool:
    return bool(value and re.search(r"[\u0531-\u0587]", value))


def read_csv(path, key="text_id") -> dict[str, dict]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return {record[key]: record for record in csv.DictReader(stream) if record.get(key)}


def translation_map() -> dict[str, dict]:
    records = read_csv(LABELS_PATH)
    for text_id, override in read_csv(OVERRIDES_PATH).items():
        if text_id not in records:
            continue
        records[text_id] = {**records[text_id], **{key: value for key, value in override.items() if value},
                            "method": "manual_override"}
    return records


def required_texts(db_path=None) -> list[dict]:
    connection = duckdb.connect(str(db_path or config.DUCKDB_PATH), read_only=True)
    try:
        rows = connection.execute("""
            SELECT text_id, text_type, source_key, hy, en_official
            FROM source_text ORDER BY text_type, source_key
        """).fetchall()
    finally:
        connection.close()
    return [{"text_id": row[0], "text_type": row[1], "source_key": row[2], "hy": row[3], "en_official": row[4]}
            for row in rows]


def write_labels(records: dict[str, dict]) -> None:
    LABELS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LABELS_PATH.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        for text_id in sorted(records):
            writer.writerow({field: records[text_id].get(field, "") for field in FIELDS})


def translate_one(client: Client, source_text: str, target_lang: str, en_official: str | None) -> str:
    target_name = {"en": "English", "ru": "Russian"}[target_lang]
    context = ""
    if en_official:
        context = (f' The text is a Central Bank of Armenia statistical label. Use this official English label only as '
                   f'terminology context: "{en_official}". Do not translate or repeat the context or these instructions.')
    glossary = ""
    if "աճողական" in source_text:
        glossary += ' The term "աճողական" means cumulative (нарастающий итог), not growth.'
    if "ոգ. խմիչք" in source_text:
        glossary += ' The term "ոգ. խմիչք" means alcoholic beverages (алкогольные напитки), not soft drinks.'
    prompt = (
        f"You are a professional Armenian (hy) to {target_name} ({target_lang}) translator. "
        "Your goal is to accurately convey the meaning and nuances of the original Armenian text while adhering to "
        f"{target_name} grammar, vocabulary, and cultural sensitivities. Produce only the {target_name} translation, "
        f"without any additional explanations or commentary.{context}{glossary} "
        f"Please translate the following Armenian text into {target_name}:\n{source_text}"
    )
    response = client.post(config.LM_STUDIO_URL, json={
        "model": config.TRANSLATION_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "max_tokens": 512,
    }, timeout=180)
    payload = response.json()
    if payload.get("model") != config.TRANSLATION_MODEL:
        raise ValueError(f"Unexpected translation model: {payload.get('model')}")
    raw_target = payload["choices"][0]["message"]["content"].strip()
    instruction = prompt.rsplit("\n", 1)[0]
    if raw_target.startswith(instruction):
        raw_target = raw_target[len(instruction):].strip()
        if raw_target.startswith(source_text):
            raw_target = raw_target[len(source_text):].strip()
    target = clean_text(raw_target)
    if not target or "\ufffd" in target:
        raise ValueError(f"Empty or corrupted {target_lang} translation for {source_text!r}: {target!r}")
    if "translate the following" in target.casefold() or "professional armenian" in target.casefold():
        raise ValueError(f"Instruction leakage in {target_lang} translation for {source_text!r}: {target!r}")
    if target_lang == "ru" and any(phrase in target.casefold() for phrase in
                                   ("профессиональный переводчик", "переведите следующий", "ваша задача")):
        raise ValueError(f"Russian instruction leakage for {source_text!r}: {target!r}")
    if target_lang == "ru" and contains_armenian(target):
        raise ValueError(f"Russian translation retains Armenian text for {source_text!r}: {target!r}")
    if target_lang == "ru" and not re.search(r"[\u0400-\u04ff]", target):
        raise ValueError(f"Russian translation has no Cyrillic text for {source_text!r}: {target!r}")
    if target_lang == "en" and contains_armenian(target):
        raise ValueError(f"English translation retains Armenian text for {source_text!r}: {target!r}")
    return target


def translate(offline: bool = False) -> None:
    texts = required_texts()
    existing = read_csv(LABELS_PATH)
    records = {}
    pending = []
    for source in texts:
        text_id = source["text_id"]
        record = {field: "" for field in FIELDS}
        record.update(existing.get(text_id, {}))
        if record.get("hy") != source["hy"] or record.get("prompt_version") != config.TRANSLATION_PROMPT_VERSION:
            for field in ("en", "ru", "method", "model"):
                record[field] = ""
            record["reviewed"] = "false"
        record.update(source)
        record["prompt_version"] = config.TRANSLATION_PROMPT_VERSION
        record.setdefault("reviewed", "false")
        if not record["reviewed"]:
            record["reviewed"] = "false"
        records[text_id] = record
        if contains_armenian(source["hy"]):
            for lang in ("en", "ru"):
                if not record.get(lang):
                    pending.append((text_id, lang))
    log.info("Translation memory: %d texts, %d missing TranslationGemma outputs", len(records), len(pending))
    write_labels(records)
    if offline or not pending:
        return
    client = Client(delay=0.05)
    models_url = config.LM_STUDIO_URL.rsplit("/", 2)[0] + "/models"
    try:
        models = client.get(models_url, timeout=10).json()
    except RuntimeError as error:
        raise RuntimeError("LM Studio is unavailable. Start it with `lms server start` and load TranslationGemma.") from error
    if config.TRANSLATION_MODEL not in {record.get("id") for record in models.get("data", [])}:
        raise RuntimeError(f"Model {config.TRANSLATION_MODEL} is not available in LM Studio")
    try:
        for index, (text_id, lang) in enumerate(pending, 1):
            target = translate_one(client, records[text_id]["hy"], lang, records[text_id].get("en_official"))
            record = records[text_id]
            record[lang] = target
            methods = {part for part in record.get("method", "").split("+") if part}
            methods.add(f"translategemma_{lang}")
            record["method"] = "+".join(sorted(methods))
            record["model"] = config.TRANSLATION_MODEL
            record["reviewed"] = "false"
            if index % 5 == 0 or index == len(pending):
                write_labels(records)
            log.info("TranslationGemma %d/%d: %s -> %s", index, len(pending), text_id, lang)
    finally:
        write_labels(records)
