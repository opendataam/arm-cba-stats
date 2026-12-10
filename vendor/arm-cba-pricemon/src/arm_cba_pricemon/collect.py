import json
import logging
import re
from pathlib import Path
from urllib.parse import unquote

from lxml import etree, html

from . import config
from .http import Client
from .utils import read_json, sha256_bytes, sha256_file, utc_now, write_json
from .xlsx import validate_xlsx

log = logging.getLogger(__name__)


def atomic_write(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".part")
    temporary.write_bytes(raw)
    temporary.replace(path)


def disposition_filename(value: str | None) -> str | None:
    if not value:
        return None
    encoded = re.search(r"filename\*=utf-8''([^;]+)", value, flags=re.IGNORECASE)
    if encoded:
        return unquote(encoded.group(1))
    plain = re.search(r'filename="?([^";]+)', value, flags=re.IGNORECASE)
    return plain.group(1) if plain else None


def validate_export(path: Path, ext: str) -> None:
    if ext == "xlsx":
        validate_xlsx(path)
        return
    raw = path.read_bytes()
    if ext == "json":
        payload = json.loads(raw.decode("utf-8-sig"))
        if not isinstance(payload, dict) or len(payload) != 4:
            raise ValueError(f"Unexpected JSON export structure in {path}")
        if any(not isinstance(rows, list) or not rows for rows in payload.values()):
            raise ValueError(f"Empty JSON export section in {path}")
    elif ext == "xml":
        root = etree.fromstring(raw)
        if root.tag != "root" or len(root) == 0:
            raise ValueError(f"Unexpected XML export structure in {path}")


def cached(record: dict | None, path: Path) -> bool:
    return bool(
        record
        and path.exists()
        and record.get("sha256")
        and record.get("size_bytes") == path.stat().st_size
        and record.get("sha256") == sha256_file(path)
    )


def collect_page(client: Client, lang: str, previous: dict | None, force: bool) -> dict:
    url = f"{config.BASE_URL}/{lang}/{config.SECTION_PATH}"
    path = config.PAGES_DIR / f"{lang}.html"
    if not force and cached(previous, path):
        log.info("kept %s page", lang)
        return previous
    response = client.get(url)
    raw = response.content
    document = html.fromstring(raw)
    titles = document.xpath("//h2[contains(@class, 'main-content__title')]/text()")
    if not titles or b'"id":22' not in raw:
        raise ValueError(f"Unexpected CBA price-statistics page for {lang}")
    atomic_write(path, raw)
    record = {
        "lang": lang,
        "url": url,
        "title": titles[0].strip(),
        "fetched_at": utc_now(),
        "size_bytes": len(raw),
        "sha256": sha256_bytes(raw),
        "local_path": path.relative_to(config.ROOT).as_posix(),
    }
    log.info("collected %s page (%d bytes)", lang, len(raw))
    return record


def collect_file(client: Client, lang: str, ext: str, previous: dict | None, force: bool) -> dict:
    file_id = f"price_{lang}_{ext}"
    url = f"{config.BASE_URL}/{lang}/{config.SECTION_PATH}/export-all/"
    if ext != "xlsx":
        url += f"?extension={ext}"
    path = config.FILES_DIR / f"price_statistics_{lang}.{ext}"
    if not force and cached(previous, path):
        log.info("kept %s", file_id)
        return previous
    response = client.get(url)
    raw = response.content
    temporary = path.with_suffix(path.suffix + ".part")
    temporary.parent.mkdir(parents=True, exist_ok=True)
    temporary.write_bytes(raw)
    try:
        validate_export(temporary, ext)
        temporary.replace(path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    record = {
        "file_id": file_id,
        "lang": lang,
        "ext": ext,
        "url": url,
        "original_filename": disposition_filename(response.headers.get("Content-Disposition")),
        "media_type": response.headers.get("Content-Type"),
        "fetched_at": utc_now(),
        "size_bytes": len(raw),
        "sha256": sha256_bytes(raw),
        "local_path": path.relative_to(config.ROOT).as_posix(),
    }
    log.info("collected %s (%d bytes)", file_id, len(raw))
    return record


def collect(force: bool = False) -> None:
    old_pages = {record["lang"]: record for record in read_json(config.CATALOG_DIR / "pages.json", [])}
    old_files = {record["file_id"]: record for record in read_json(config.CATALOG_DIR / "files.json", [])}
    client = Client()
    pages = [collect_page(client, lang, old_pages.get(lang), force) for lang in config.LANGS]
    write_json(config.CATALOG_DIR / "pages.json", pages)
    files = []
    for lang in config.LANGS:
        for ext in config.EXPORT_EXTENSIONS:
            file_id = f"price_{lang}_{ext}"
            files.append(collect_file(client, lang, ext, old_files.get(file_id), force))
            write_json(config.CATALOG_DIR / "files.json", files + [record for key, record in old_files.items()
                                                                   if key not in {item["file_id"] for item in files}])
    write_json(config.CATALOG_DIR / "files.json", files)
    write_json(config.CATALOG_DIR / "manifest.json", {
        "collected_at": utc_now(),
        "source": f"{config.BASE_URL}/en/{config.SECTION_PATH}",
        "pages": len(pages),
        "files": len(files),
        "bytes": sum(record["size_bytes"] for record in pages + files),
        "sha256": {record["file_id"]: record["sha256"] for record in files},
    })
    log.info("Collected %d pages and %d complete exports", len(pages), len(files))
