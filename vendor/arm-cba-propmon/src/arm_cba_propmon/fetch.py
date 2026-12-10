import json
import logging
import zipfile
from pathlib import Path

from lxml import etree

from . import config
from .http import Client
from .utils import read_json, sha256_bytes, utc_now, write_json

log = logging.getLogger(__name__)


def validate_file(path: Path, extension: str) -> None:
    if extension == "xlsx":
        if not zipfile.is_zipfile(path):
            raise ValueError(f"{path} is not an XLSX/ZIP file")
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            if "xl/workbook.xml" not in names or "[Content_Types].xml" not in names:
                raise ValueError(f"{path} lacks required XLSX members")
            bad_member = archive.testzip()
            if bad_member:
                raise ValueError(f"Corrupt XLSX member in {path}: {bad_member}")
    elif extension == "pdf":
        if not path.read_bytes().startswith(b"%PDF-"):
            raise ValueError(f"{path} is not a PDF file")
    elif extension == "json":
        json.loads(path.read_text(encoding="utf-8-sig"))
    elif extension == "xml":
        etree.parse(str(path))


def download_all(client: Client | None = None) -> list[dict]:
    client = client or Client()
    files = read_json(config.CATALOG_DIR / "files.json", [])
    if not files:
        raise RuntimeError("The file catalogue is empty; run catalog first")
    config.FILES_DIR.mkdir(parents=True, exist_ok=True)
    for index, record in enumerate(files, 1):
        path = config.ROOT / record["local_path"]
        if path.exists() and record.get("sha256"):
            validate_file(path, record["format"])
            log.info("[%d/%d] kept %s", index, len(files), path.name)
            continue
        response = client.get(record["url"])
        raw = response.content
        temporary = path.with_suffix(path.suffix + ".part")
        temporary.write_bytes(raw)
        try:
            validate_file(temporary, record["format"])
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        temporary.replace(path)
        record.update(size_bytes=len(raw), sha256=sha256_bytes(raw), downloaded_at=utc_now())
        write_json(config.CATALOG_DIR / "files.json", files)
        log.info("[%d/%d] downloaded %s (%d bytes)", index, len(files), path.name, len(raw))
    return files
