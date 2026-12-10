import logging
import shutil

import duckdb

from . import config
from .utils import read_json, sha256_file, utc_now, write_json

log = logging.getLogger(__name__)
PROJECTS = ("arm-cba-pricemon", "arm-cba-propmon")
COPY_ITEMS = ("src", "scripts", "sql", "data", "docs", "pyproject.toml", "Makefile", ".gitignore")


def restore_database(data_dir) -> None:
    compressed = list(data_dir.glob("*.duckdb.zst"))
    if len(compressed) == 1:
        import pyzstd

        target = compressed[0].with_suffix("")
        temporary = target.with_suffix(".restoring.duckdb")
        with pyzstd.ZstdFile(compressed[0], "rb") as source, temporary.open("wb") as destination:
            while block := source.read(1024 * 1024):
                destination.write(block)
        temporary.replace(target)
        return
    manifest_path = data_dir / "parquet" / "manifest.json"
    manifest = read_json(manifest_path, {})
    if not manifest:
        raise FileNotFoundError(f"No DuckDB, ZStandard snapshot or Parquet manifest in {data_dir}")
    target = data_dir / (manifest.get("database") or manifest.get("source_database"))
    temporary = target.with_suffix(".restoring.duckdb")
    connection = duckdb.connect(str(temporary))
    objects = manifest.get("objects", [])
    for record in objects:
        if record.get("kind") != "table" and record.get("type") != "BASE TABLE":
            continue
        name = record["name"].replace('"', '""')
        parquet = data_dir / "parquet" / record["file"]
        connection.execute(f'CREATE TABLE "{name}" AS SELECT * FROM read_parquet(?)', [str(parquet)])
    connection.close()
    temporary.replace(target)


def integrate() -> None:
    parent = config.ROOT.parent
    manifest = []
    for project in PROJECTS:
        source = parent / project
        destination = config.VENDOR_DIR / project
        if not source.exists() and not (destination / "data").exists():
            raise FileNotFoundError(f"Neither sibling project nor vendored snapshot found: {source}")
        for item in COPY_ITEMS if source.exists() else ():
            source_path = source / item
            if not source_path.exists():
                continue
            destination_path = destination / item
            destination_path.parent.mkdir(parents=True, exist_ok=True)
            if source_path.is_dir():
                shutil.copytree(source_path, destination_path, dirs_exist_ok=True,
                                ignore=shutil.ignore_patterns("__pycache__", ".ipynb_checkpoints"))
            else:
                shutil.copy2(source_path, destination_path)
        if source.exists():
            for readme in source.glob("README*.md"):
                shutil.copy2(readme, destination / readme.name)
        databases = list((destination / "data").glob("*.duckdb"))
        if not databases:
            restore_database(destination / "data")
            databases = list((destination / "data").glob("*.duckdb"))
        if len(databases) != 1:
            raise RuntimeError(f"Expected one integrated DuckDB in {project}, found {databases}")
        db_path = databases[0]
        connection = duckdb.connect(str(db_path), read_only=True)
        errors = connection.execute("SELECT check_name, details FROM qc_summary WHERE status = 'ERROR'").fetchall()
        tables = connection.execute(
            "SELECT table_name, estimated_size FROM duckdb_tables() ORDER BY table_name"
        ).fetchall()
        connection.close()
        if errors:
            raise RuntimeError(f"Integrated project {project} has failed quality checks: {errors}")
        record = {
            "project": project, "source_path": str(source), "integrated_path": str(destination),
            "database": str(db_path.relative_to(config.ROOT)).replace("\\", "/"),
            "database_sha256": sha256_file(db_path), "integrated_at": utc_now(),
            "tables": {name: rows for name, rows in tables}, "qc_errors": errors,
        }
        manifest.append(record)
        log.info("Integrated %s: %d tables", project, len(tables))
    write_json(config.CATALOG_DIR / "integrations.json", manifest)
