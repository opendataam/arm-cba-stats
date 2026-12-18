"""Release files: the verified snapshot, the raw sources and their checksums, staged in data/release/."""

import logging
import shutil
import subprocess
import zipfile
from pathlib import Path

import duckdb

from . import __version__, config
from .docs import counts
from .utils import read_json, sha256_file, utc_now, write_json

log = logging.getLogger(__name__)

NAME = "arm_cba_stats"
PARQUET_ZIP = f"{NAME}-parquet.zip"
RAW_ZIP = f"{NAME}-raw.zip"
# A fixed timestamp and member order make equal inputs give byte-identical archives on Windows and Linux.
ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)
STORED_SUFFIXES = {".xlsx", ".docx", ".zip", ".gz", ".zst", ".parquet", ".png", ".jpg", ".jpeg"}
CONTENTS = {
    config.ZSTD_PATH.name: "The DuckDB database compressed with ZStandard; restore it with `zstd -d`",
    PARQUET_ZIP: "Every table and view as Parquet, with `manifest.json` (schemas, row counts, checksums)",
    RAW_ZIP: "Archived HTML pages, original source files and catalogues for a rebuild",
    "release.json": "Tag, commit, source dates, counts, quality checks and checksums",
}


def write_zip(destination: Path, members: list[tuple[Path, str]], stored: bool = False) -> int:
    """Write files under their archive names in name order and verify the archive; returns the number of members."""
    temporary = destination.with_name(destination.name + ".tmp")
    temporary.unlink(missing_ok=True)
    with zipfile.ZipFile(temporary, "w", allowZip64=True) as archive:
        for path, name in sorted(members, key=lambda member: member[1]):
            info = zipfile.ZipInfo(name, ZIP_TIMESTAMP)
            info.external_attr = 0o644 << 16
            info.compress_type = (zipfile.ZIP_STORED if stored or path.suffix.lower() in STORED_SUFFIXES
                                  else zipfile.ZIP_DEFLATED)
            large = path.stat().st_size >= zipfile.ZIP64_LIMIT
            with path.open("rb") as source, archive.open(info, "w", force_zip64=large) as target:
                shutil.copyfileobj(source, target, 1024 * 1024)
    with zipfile.ZipFile(temporary) as archive:
        broken = archive.testzip()
        names = archive.namelist()
    if broken is not None or sorted(names) != sorted(name for _, name in members):
        temporary.unlink()
        raise ValueError(f"ZIP validation failed for {destination.name}: {broken or 'unexpected members'}")
    temporary.replace(destination)
    return len(names)


def verify_snapshot(database: Path, compressed: Path, parquet_dir: Path) -> dict:
    """Return the snapshot manifest if it describes the current database, its compressed copy and every Parquet file."""
    manifest = read_json(parquet_dir / "manifest.json")
    if not manifest or "duckdb" not in manifest:
        raise FileNotFoundError(f"{parquet_dir / 'manifest.json'} is missing; run make snapshot")
    for path in (database, compressed):
        if not path.exists():
            raise FileNotFoundError(f"{path} is missing; run make build and make snapshot")
    stale = "the snapshot was not taken from the current database; run make snapshot"
    if sha256_file(database) != manifest["duckdb"]["sha256"]:
        raise ValueError(f"{database.name}: {stale}")
    if sha256_file(compressed) != manifest["duckdb"]["compressed_sha256"]:
        raise ValueError(f"{compressed.name}: {stale}")
    expected = {item["file"]: item["sha256"] for item in manifest["objects"]}
    present = {path.name for path in parquet_dir.glob("*.parquet")}
    if present != set(expected):
        raise ValueError(f"Parquet files differ from the manifest (missing {sorted(set(expected) - present)}, "
                         f"extra {sorted(present - set(expected))}); run make snapshot")
    for name, digest in sorted(expected.items()):
        if sha256_file(parquet_dir / name) != digest:
            raise ValueError(f"{name}: {stale}")
    return manifest


def quality_summary(connection) -> dict:
    """Count quality checks by status; a failed check blocks the release."""
    failed = [row[0] for row in connection.execute(
        "SELECT check_name FROM qc_summary WHERE status = 'ERROR' ORDER BY check_name").fetchall()]
    if failed:
        raise ValueError(f"Quality checks fail: {', '.join(failed)}; see make qc")
    return dict(connection.execute("SELECT status, count(*) FROM qc_summary GROUP BY status ORDER BY status").fetchall())


def git_commit(root: Path) -> str:
    """The commit of a clean working tree: release files must be reproducible from a tagged commit."""
    def git(*args) -> str:
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout.strip()

    if git("status", "--porcelain"):
        raise RuntimeError("The working tree has uncommitted changes; commit them before make release")
    return git("rev-parse", "HEAD")


def default_tag(catalog_dir: Path) -> str:
    """data- and the date the portal was catalogued."""
    collection = read_json(catalog_dir / "collection.json", {})
    if not collection.get("catalogued_at"):
        raise FileNotFoundError(f"{catalog_dir / 'collection.json'} has no catalogue date; run make catalog")
    return "data-" + collection["catalogued_at"][:10]


def raw_members(data_dir: Path) -> list[tuple[Path, str]]:
    """Archived pages, source files and catalogues under their paths in the repository."""
    paths = sorted(path for base in (data_dir / "raw", data_dir / "catalog") if base.exists()
                   for path in base.rglob("*") if path.is_file())
    if not paths:
        raise FileNotFoundError("Raw sources are missing; run make catalog and make fetch first")
    return [(path, "data/" + path.relative_to(data_dir).as_posix()) for path in paths]


def describe(path: Path) -> dict:
    return {"file": path.name, "size_bytes": path.stat().st_size, "sha256": sha256_file(path)}


def size_label(size: int) -> str:
    return f"{size / 1024 ** 2:.1f} MiB" if size >= 1024 ** 2 else f"{size / 1024:.1f} KiB"


def notes(info: dict) -> str:
    """Release description in Markdown."""
    c, checks, source = info["counts"], info["quality_checks"], info["source"]
    rows = "\n".join(f"| `{asset['file']}` | {CONTENTS.get(asset['file'], '')} | {size_label(asset['size_bytes'])} "
                     f"| `{asset['sha256']}` |" for asset in info["assets"])
    return f"""# Central Bank of Armenia statistics: {info['tag']}

Snapshot of the [CBA statistics portal]({source['url']}) catalogued on {source['catalogued_at'][:10]} and downloaded \
on {source['downloaded_at'][:10]}, built from commit `{info['git_commit'][:12]}`.

- {c['pages']} HTML pages and {c['files']} downloaded files ({c['exports']} complete exports and {c['documents']} \
linked documents);
- {c['observations']:,} analytical observations in {c['series']:,} series, {c['cells']:,} preserved workbook cells, \
{c['pdf_pages']:,} extracted PDF pages and {c['word_units']:,} DOC/DOCX text units;
- quality checks: {checks.get('OK', 0)} OK, {checks.get('WARN', 0)} WARN, {checks.get('ERROR', 0)} ERROR; the warnings \
describe the source data and are explained in [Data quality]({info['repository']}/blob/{info['tag']}/docs/en/data_quality.md).

## Files

| File | Contents | Size | SHA-256 |
|---|---|---|---|
{rows}

Check the downloads with `sha256sum -c SHA256SUMS` and restore the database with `zstd -d {config.ZSTD_PATH.name}`. \
[README]({info['repository']}/blob/{info['tag']}/README.md) shows how to query it.

Data source: Central Bank of Armenia, <https://www.cba.am>. Source-data rights remain with the original publishers.
"""


def replace_directory(building: Path, destination: Path) -> None:
    if destination.exists():
        shutil.rmtree(destination)
    building.replace(destination)


def release(tag: str | None = None) -> None:
    commit = git_commit(config.ROOT)
    tag = tag or default_tag(config.CATALOG_DIR)
    manifest = verify_snapshot(config.DUCKDB_PATH, config.ZSTD_PATH, config.PARQUET_DIR)
    connection = duckdb.connect(str(config.DUCKDB_PATH), read_only=True)
    try:
        checks = quality_summary(connection)
        figures = counts(connection)
    finally:
        connection.close()
    building = config.RELEASE_DIR.with_name(config.RELEASE_DIR.name + ".building")
    if building.exists():
        shutil.rmtree(building)
    building.mkdir(parents=True)
    compressed = building / config.ZSTD_PATH.name
    shutil.copyfile(config.ZSTD_PATH, compressed)
    if sha256_file(compressed) != manifest["duckdb"]["compressed_sha256"]:
        raise ValueError(f"Copy of {compressed.name} differs from the snapshot")
    parquet = [(path, f"parquet/{path.name}") for path in sorted(config.PARQUET_DIR.glob("*.parquet"))]
    parquet.append((config.PARQUET_DIR / "manifest.json", "parquet/manifest.json"))
    write_zip(building / PARQUET_ZIP, parquet, stored=True)
    raw = raw_members(config.DATA_DIR)
    write_zip(building / RAW_ZIP, raw)
    collection = read_json(config.CATALOG_DIR / "collection.json", {})
    fetched = read_json(config.CATALOG_DIR / "fetch_summary.json", {})
    info = {
        "tag": tag, "created_at": utc_now(), "git_commit": commit, "version": __version__,
        "repository": config.REPOSITORY_URL,
        "source": {"url": collection.get("source_url"), "catalogued_at": collection.get("catalogued_at"),
                   "downloaded_at": fetched.get("finished_at")},
        "database": {"file": config.DUCKDB_PATH.name, "size_bytes": manifest["duckdb"]["size_bytes"],
                     "sha256": manifest["duckdb"]["sha256"]},
        "counts": figures, "quality_checks": checks, "raw_files": len(raw),
        "assets": [describe(building / name) for name in (config.ZSTD_PATH.name, PARQUET_ZIP, RAW_ZIP)],
    }
    write_json(building / "release.json", info)
    checksums = info["assets"] + [describe(building / "release.json")]
    (building / "SHA256SUMS").write_text("".join(f"{item['sha256']}  {item['file']}\n" for item in checksums),
                                         encoding="utf-8", newline="\n")
    (building / "RELEASE_NOTES.md").write_text(notes({**info, "assets": checksums}), encoding="utf-8", newline="\n")
    replace_directory(building, config.RELEASE_DIR)
    files = " ".join(f"data/release/{item['file']}" for item in checksums) + " data/release/SHA256SUMS"
    log.info("Staged release %s of commit %s in %s", tag, commit[:12], config.RELEASE_DIR)
    log.info("Tag the commit as %s and publish: gh release create %s %s --notes-file data/release/RELEASE_NOTES.md",
             tag, tag, files)
