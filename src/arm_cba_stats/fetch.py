import json
import logging
import zipfile

from lxml import etree

from . import config
from .http import Client
from .utils import read_json, relative_path, sha256_bytes, utc_now, write_json
from .xlsx import validate_xlsx

log = logging.getLogger(__name__)


def validate_file(path, extension: str) -> None:
    if extension == "xlsx":
        validate_xlsx(path)
    elif extension == "json":
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(payload, (dict, list)):
            raise ValueError("Unexpected JSON root")
    elif extension == "xml":
        etree.fromstring(path.read_bytes())
    elif extension == "pdf":
        if not path.read_bytes().startswith(b"%PDF"):
            raise ValueError("Response is not a PDF")
    elif extension == "xls":
        if not path.read_bytes().startswith(bytes.fromhex("D0CF11E0A1B11AE1")):
            raise ValueError("Response is not an OLE XLS workbook")
    elif extension == "zip" and not zipfile.is_zipfile(path):
        raise ValueError("Response is not a ZIP archive")


def cached(record: dict) -> bool:
    path = config.ROOT / record["local_path"]
    return bool(
        record.get("status") == "ok" and path.exists() and record.get("sha256")
        and record.get("size_bytes") == path.stat().st_size
    )


def fetch() -> None:
    records = read_json(config.CATALOG_DIR / "files.json", [])
    previous = {record["file_id"]: record for record in records}
    client = Client()
    result = []
    failures = []
    for index, old in enumerate(records, 1):
        record = dict(old)
        path = config.ROOT / record["local_path"]
        if cached(record):
            log.info("Kept %d/%d %s", index, len(records), record["file_id"])
            result.append(record)
            continue
        log.info("GET %d/%d %s", index, len(records), record["url"])
        try:
            response = client.get(record["url"])
            raw = response.content
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(path.suffix + ".part")
            temporary.write_bytes(raw)
            validate_file(temporary, record["format"])
            temporary.replace(path)
            record.update(
                size_bytes=len(raw), sha256=sha256_bytes(raw), downloaded_at=utc_now(),
                media_type=response.headers.get("Content-Type"), local_path=relative_path(path),
                status="ok", error=None,
            )
        except (RuntimeError, OSError, ValueError) as error:
            path.with_suffix(path.suffix + ".part").unlink(missing_ok=True)
            record.update(status="error", error=str(error), downloaded_at=utc_now())
            failures.append({"file_id": record["file_id"], "url": record["url"], "error": str(error)})
            log.error("Download failed for %s: %s", record["file_id"], error)
        result.append(record)
        previous[record["file_id"]] = record
        write_json(config.CATALOG_DIR / "files.json", sorted(previous.values(), key=lambda row: row["file_id"]))
    write_json(config.CATALOG_DIR / "fetch_summary.json", {
        "finished_at": utc_now(), "files": len(result),
        "downloaded": len([row for row in result if row["status"] == "ok"]),
        "bytes": sum(row.get("size_bytes") or 0 for row in result), "failures": failures,
    })
    log.info("Fetched %d/%d files; %d failures", len(result) - len(failures), len(result), len(failures))
