import logging
import re
from urllib.parse import unquote, urljoin

from lxml import html

from . import config
from .http import Client
from .utils import clean_text, read_json, sha256_bytes, utc_now, write_json

log = logging.getLogger(__name__)


def page_url(lang: str, section_id: int, slug: str) -> str:
    return f"{config.BASE_URL}/{lang}/statistics/{slug}/{section_id}"


def period_from_text(value: str) -> tuple[int | None, int | None]:
    match = re.search(r"\b(20\d{2})Q([1-4])\b", value, re.IGNORECASE)
    if match:
        return int(match.group(1)), int(match.group(2))
    match = re.search(r"\b(20\d{2})\D{1,20}([1-4])(?:-\w+|\s*[-–])", value)
    if match:
        return int(match.group(1)), int(match.group(2))
    return None, None


def file_record(lang: str, url: str, title: str) -> dict | None:
    decoded = unquote(url)
    if "/file_manager/" not in decoded:
        return None
    is_methodology = "rppi methodology description" in decoded.casefold()
    is_report = "rppi report" in decoded.casefold() or "ԲԱԳԳԻ տեղեկանք" in decoded
    if not (is_methodology or is_report):
        return None
    year, quarter = period_from_text(f"{decoded} {title}")
    document_key = "methodology" if is_methodology else f"rppi_{year}q{quarter}"
    kind = "methodology" if is_methodology else "quarterly_report"
    file_id = f"{document_key}_{lang}"
    return {
        "file_id": file_id,
        "document_key": document_key,
        "source_lang": lang,
        "file_kind": kind,
        "format": "pdf",
        "period_year": year,
        "period_quarter": quarter,
        "title": clean_text(title),
        "url": url,
        "original_filename": decoded.rsplit("/", 1)[-1],
        "size_bytes": None,
        "sha256": None,
        "downloaded_at": None,
        "local_path": f"data/raw/files/{file_id}.pdf",
    }


def catalog(client: Client | None = None) -> list[dict]:
    client = client or Client()
    config.PAGES_DIR.mkdir(parents=True, exist_ok=True)
    pages = []
    files = {}
    fetched_at = utc_now()
    for lang in config.LANGS:
        definitions = (
            ("main", config.SECTION_ID, "residential-property-price-index"),
            ("methodology", config.METHODOLOGY_SECTION_ID, "real-sector"),
        )
        for page_kind, section_id, slug in definitions:
            url = page_url(lang, section_id, slug)
            response = client.get(url)
            raw = response.content
            path = config.PAGES_DIR / f"{page_kind}_{lang}.html"
            path.write_bytes(raw)
            tree = html.fromstring(raw)
            title_node = tree.xpath("//h2[contains(@class, 'main-content__title')]")
            title = clean_text(title_node[0].text_content()) if title_node else clean_text(tree.xpath("string(//title)"))
            pages.append({
                "page_id": f"{page_kind}_{lang}",
                "lang": lang,
                "page_kind": page_kind,
                "section_id": section_id,
                "url": url,
                "requested_url": config.ORIGINAL_URL if page_kind == "main" and lang == "en" else url,
                "title": title,
                "fetched_at": fetched_at,
                "sha256": sha256_bytes(raw),
                "local_path": str(path.relative_to(config.ROOT)).replace("\\", "/"),
            })
            for anchor in tree.xpath("//a[@href]"):
                url = urljoin(config.BASE_URL, anchor.get("href"))
                record = file_record(lang, url, clean_text(anchor.text_content()))
                if record:
                    files[record["file_id"]] = record
        for extension in ("xlsx", "json", "xml"):
            file_id = f"export_all_{lang}_{extension}"
            files[file_id] = {
                "file_id": file_id,
                "document_key": "export_all",
                "source_lang": lang,
                "file_kind": "data_export",
                "format": extension,
                "period_year": None,
                "period_quarter": None,
                "title": f"Complete RPPI export ({extension})",
                "url": f"{page_url(lang, config.SECTION_ID, 'residential-property-price-index')}/export-all/?extension={extension}",
                "original_filename": f"rppi_export_all_{lang}.{extension}",
                "size_bytes": None,
                "sha256": None,
                "downloaded_at": None,
                "local_path": f"data/raw/files/{file_id}.{extension}",
            }
    expected = {f"export_all_{lang}_{ext}" for lang in config.LANGS for ext in ("xlsx", "json", "xml")}
    expected.update({f"methodology_{lang}" for lang in config.LANGS})
    if len([key for key in files if key.startswith("rppi_")]) < 2:
        raise RuntimeError("No paired quarterly reports discovered")
    missing = expected - files.keys()
    if missing:
        raise RuntimeError(f"Catalogue is incomplete: {sorted(missing)}")
    write_json(config.CATALOG_DIR / "pages.json", pages)
    previous = {record["file_id"]: record for record in read_json(config.CATALOG_DIR / "files.json", [])}
    for record in files.values():
        old = previous.get(record["file_id"])
        if old and record["file_kind"] != "data_export" and old.get("url") == record["url"]:
            for field in ("size_bytes", "sha256", "downloaded_at"):
                record[field] = old.get(field)
    result = sorted(files.values(), key=lambda record: record["file_id"])
    write_json(config.CATALOG_DIR / "files.json", result)
    write_json(config.CATALOG_DIR / "collection.json", {
        "source_name": "Central Bank of Armenia",
        "original_url": config.ORIGINAL_URL,
        "resolved_section_id": config.SECTION_ID,
        "catalogued_at": fetched_at,
        "languages": list(config.LANGS),
        "calculation_types": list(config.CALC_TYPES),
        "file_count": len(result),
    })
    log.info("Catalogued %d pages and %d files", len(pages), len(result))
    return result
