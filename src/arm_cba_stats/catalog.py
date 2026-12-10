import logging
import re
from collections import deque
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlsplit, urlunsplit

from lxml import html

from . import config
from .http import Client
from .utils import clean_text, read_json, relative_path, sha256_bytes, stable_id, utc_now, write_json

log = logging.getLogger(__name__)
IMPORTED_SECTIONS = {"27": "pricemon", "277": "propmon"}
FILE_EXTENSIONS = {"pdf", "xlsx", "xls", "csv", "zip", "doc", "docx", "json", "xml", "txt"}
URL_FALLBACKS = {
    "https://www.cba.am/file_manager/Statistics_reports/ExtSector/PRESS_RELEASE_2025Q2.pdf":
        "https://old.cba.am/stat/stat_data_arm/PRESS_RELEASE_2025Q2.pdf",
}


def normalize_url(url: str) -> str:
    parsed = urlsplit(urljoin(config.BASE_URL, url))
    host = parsed.netloc.casefold()
    if host == "cba.am":
        host = "www.cba.am"
    path = re.sub(r"/{2,}", "/", quote(unquote(parsed.path or "/"), safe="/:@-._~!$&'()*+,;="))
    if path != "/":
        path = path.rstrip("/")
    query = urlencode(sorted(parse_qsl(parsed.query, keep_blank_values=True)))
    return urlunsplit(("https", host, path, query, ""))


def section_id(url: str) -> str | None:
    match = re.search(r"/(\d+)$", urlsplit(url).path)
    return match.group(1) if match else None


def statistics_url(url: str, lang: str) -> bool:
    parsed = urlsplit(url)
    path = unquote(parsed.path).casefold()
    return (
        parsed.netloc == "www.cba.am"
        and path.startswith(f"/{lang}/statistics")
        and "/export-all" not in path
        and path.rsplit("/", 1)[-1].split(".")[-1] not in FILE_EXTENSIONS
    )


def file_extension(url: str) -> str | None:
    path = unquote(urlsplit(url).path)
    if "/file_manager/" not in path.casefold():
        return None
    candidate = path.rsplit("/", 1)[-1].rsplit(".", 1)
    if len(candidate) == 2 and candidate[-1].casefold() in FILE_EXTENSIONS:
        return candidate[-1].casefold()
    return "bin"


def page_identity(url: str, lang: str) -> tuple[str, str]:
    parsed = urlsplit(url)
    identifier = section_id(url)
    suffix = identifier or "root"
    if parsed.query:
        suffix += "_" + stable_id(parsed.query)[:8]
    return f"{suffix}_{lang}", identifier


def export_url(page_url: str, extension: str) -> str:
    return f"{page_url.rstrip('/')}/export-all/?extension={extension}"


def discover_language(lang: str, client: Client, refresh: bool = False) -> tuple[list[dict], dict[str, dict], list[dict], list[dict]]:
    root = f"{config.BASE_URL}/{lang}/statistics"
    queue = deque([(root, None, 0)])
    queued = {normalize_url(root)}
    visited = set()
    page_ids = set()
    pages = []
    files = {}
    file_pages = {}
    errors = []
    imported = []
    while queue:
        requested, parent_id, depth = queue.popleft()
        url = normalize_url(requested)
        if url in visited:
            continue
        visited.add(url)
        page_id, identifier = page_identity(url, lang)
        if page_id in page_ids:
            page_id = f"{page_id}_{stable_id(url)[:8]}"
        page_ids.add(page_id)
        if identifier in IMPORTED_SECTIONS:
            imported.append({"page_id": page_id, "section_id": identifier, "url": url,
                             "integration": IMPORTED_SECTIONS[identifier]})
            continue
        log.info("[%s] page %d (%d queued): %s", lang, len(pages) + 1, len(queue), url)
        path = config.PAGES_DIR / f"{page_id}.html"
        try:
            if path.exists() and not refresh:
                raw = path.read_bytes()
            else:
                response = client.get(url)
                raw = response.content
                if "html" not in response.headers.get("Content-Type", "html").casefold():
                    raise ValueError(f"Unexpected media type {response.headers.get('Content-Type')}")
            document = html.fromstring(raw)
        except (RuntimeError, OSError, ValueError) as error:
            errors.append({"url": url, "lang": lang, "error": str(error), "fetched_at": utc_now()})
            log.error("Page failed: %s: %s", url, error)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        title = clean_text(document.xpath("string(//h2[contains(@class, 'main-content__title')])"))
        title = title or clean_text(document.xpath("string(//title)"))
        pages.append({
            "page_id": page_id, "section_id": int(identifier) if identifier else None,
            "lang": lang, "url": url, "requested_url": requested, "parent_page_id": parent_id,
            "depth": depth, "title": title, "fetched_at": utc_now(), "size_bytes": len(raw),
            "sha256": sha256_bytes(raw), "local_path": relative_path(path), "status": "ok",
        })
        has_export = False
        for anchor in document.xpath("//a[@href]"):
            href = normalize_url(anchor.get("href"))
            link_text = clean_text(anchor.text_content())
            classes = set((anchor.get("class") or "").split())
            if "export-all" in classes or "/export-all" in urlsplit(href).path:
                has_export = True
                continue
            extension = file_extension(href)
            if extension:
                file_id = stable_id("source", lang, href)
                record = files.get(file_id)
                if record is None:
                    record = {
                        "file_id": file_id, "section_id": int(identifier) if identifier else None,
                        "lang": lang, "file_kind": "linked_document", "format": extension,
                        "title": link_text, "url": URL_FALLBACKS.get(href, href), "requested_url": href,
                        "original_filename": unquote(urlsplit(href).path).rsplit("/", 1)[-1],
                        "size_bytes": None, "sha256": None, "downloaded_at": None,
                        "local_path": f"data/raw/files/{file_id}.{extension}", "status": "pending", "error": None,
                    }
                    files[file_id] = record
                file_pages.setdefault(file_id, set()).add(page_id)
                continue
            if statistics_url(href, lang) and href not in visited and href not in queued:
                _child_id, child_identifier = page_identity(href, lang)
                if child_identifier not in IMPORTED_SECTIONS:
                    queue.append((href, page_id, depth + 1))
                    queued.add(href)
        if has_export:
            for extension in config.EXPORT_EXTENSIONS:
                file_id = f"export_{identifier or 'root'}_{lang}_{extension}"
                files[file_id] = {
                    "file_id": file_id, "section_id": int(identifier) if identifier else None,
                    "lang": lang, "file_kind": "data_export", "format": extension,
                    "title": f"{title} — complete {extension.upper()} export", "url": export_url(url, extension),
                    "requested_url": export_url(url, extension),
                    "original_filename": None, "size_bytes": None, "sha256": None, "downloaded_at": None,
                    "local_path": f"data/raw/files/{file_id}.{extension}", "status": "pending", "error": None,
                }
                file_pages.setdefault(file_id, set()).add(page_id)
    relations = [{"file_id": file_id, "page_id": page_id}
                 for file_id, page_ids in file_pages.items() for page_id in sorted(page_ids)]
    for record in imported:
        pages.append({**record, "lang": lang, "status": "integrated_externally"})
    return pages, files, relations, errors


def catalog(refresh: bool = False) -> list[dict]:
    previous_files = {row["file_id"]: row for row in read_json(config.CATALOG_DIR / "files.json", [])}
    previous_by_url = {normalize_url(row["url"]): row for row in previous_files.values()}
    client = Client()
    all_pages = []
    all_files = {}
    all_relations = []
    all_errors = []
    for lang in config.LANGS:
        pages, files, relations, errors = discover_language(lang, client, refresh=refresh)
        all_pages.extend(pages)
        all_files.update(files)
        all_relations.extend(relations)
        all_errors.extend(errors)
        write_json(config.CATALOG_DIR / f"pages_{lang}.json", pages)
    for record in all_files.values():
        old = previous_files.get(record["file_id"]) or previous_by_url.get(normalize_url(record["url"]))
        if old and old.get("status") == "ok":
            record["local_path"] = old["local_path"]
        if old and not refresh:
            if old.get("status") == "ok":
                for field in ("size_bytes", "sha256", "downloaded_at", "media_type", "status", "error"):
                    record[field] = old.get(field)
            elif old.get("status") == "error" and old.get("url") == record["url"]:
                for field in ("downloaded_at", "status", "error"):
                    record[field] = old.get(field)
    result = sorted(all_files.values(), key=lambda row: row["file_id"])
    write_json(config.CATALOG_DIR / "pages.json", sorted(all_pages, key=lambda row: row["page_id"]))
    write_json(config.CATALOG_DIR / "files.json", result)
    for lang in config.LANGS:
        write_json(config.CATALOG_DIR / f"files_{lang}.json", [row for row in result if row["lang"] == lang])
    write_json(config.CATALOG_DIR / "file_pages.json", sorted(all_relations, key=lambda row: (row["file_id"], row["page_id"])))
    write_json(config.CATALOG_DIR / "collection.json", {
        "source_name": "Central Bank of Armenia", "source_url": f"{config.BASE_URL}/en/statistics",
        "catalogued_at": utc_now(), "languages": list(config.LANGS),
        "integrated_sections": IMPORTED_SECTIONS,
        "page_count": len([row for row in all_pages if row.get("status") != "integrated_externally"]),
        "file_count": len(result), "data_export_count": len([row for row in result if row["file_kind"] == "data_export"]),
        "linked_document_count": len([row for row in result if row["file_kind"] == "linked_document"]),
        "errors": all_errors,
    })
    log.info("Catalogued %d pages, %d files and %d errors", len(all_pages), len(result), len(all_errors))
    return result
