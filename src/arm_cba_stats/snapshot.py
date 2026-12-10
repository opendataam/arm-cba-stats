import hashlib
import logging

import duckdb
import pyzstd

from . import config
from .utils import sha256_file, write_json

log = logging.getLogger(__name__)


def snapshot() -> None:
    temporary_dir = config.DATA_DIR / "parquet.building"
    temporary_dir.mkdir(parents=True, exist_ok=True)
    for path in temporary_dir.glob("*.parquet"):
        path.unlink()
    connection = duckdb.connect(str(config.DUCKDB_PATH), read_only=True)
    objects = connection.execute("""
        SELECT schema_name, table_name, 'BASE TABLE' AS object_type FROM duckdb_tables() WHERE NOT internal
        UNION ALL
        SELECT schema_name, view_name, 'VIEW' FROM duckdb_views() WHERE NOT internal
        ORDER BY object_type, schema_name, table_name
    """).fetchall()
    manifest = {"source_database": config.DUCKDB_PATH.name, "objects": []}
    for schema, name, object_type in objects:
        qualified = f'"{schema}"."{name}"'
        object_name = f"{schema}__{name}"
        output = temporary_dir / f"{object_name}.parquet"
        connection.execute(f"COPY (SELECT * FROM {qualified}) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)", [str(output)])
        left, right = connection.execute(f"""
            SELECT
                (SELECT count(*) FROM (SELECT * FROM {qualified} EXCEPT ALL SELECT * FROM read_parquet(?))),
                (SELECT count(*) FROM (SELECT * FROM read_parquet(?) EXCEPT ALL SELECT * FROM {qualified}))
        """, [str(output), str(output)]).fetchone()
        if left or right:
            raise RuntimeError(f"Parquet verification failed for {qualified}: {left=}, {right=}")
        count = connection.execute(f"SELECT count(*) FROM {qualified}").fetchone()[0]
        columns = [row[1:3] for row in connection.execute(f"DESCRIBE {qualified}").fetchall()]
        manifest["objects"].append({
            "schema": schema, "name": name, "type": object_type, "row_count": count,
            "columns": columns, "file": output.name, "size_bytes": output.stat().st_size,
            "sha256": sha256_file(output),
        })
    source_size = config.DUCKDB_PATH.stat().st_size
    temporary_zstd = config.ZSTD_PATH.with_suffix(".zst.tmp")
    with config.DUCKDB_PATH.open("rb") as source, temporary_zstd.open("wb") as target:
        compressor = pyzstd.ZstdCompressor(19)
        while block := source.read(1024 * 1024):
            target.write(compressor.compress(block))
        target.write(compressor.flush())
    with pyzstd.ZstdFile(temporary_zstd, "rb") as source:
        digest = hashlib.sha256()
        while block := source.read(1024 * 1024):
            digest.update(block)
    if digest.hexdigest() != sha256_file(config.DUCKDB_PATH):
        raise RuntimeError("ZStandard round-trip verification failed")
    connection.close()
    if config.PARQUET_DIR.exists():
        for path in config.PARQUET_DIR.glob("*.parquet"):
            path.unlink()
    config.PARQUET_DIR.mkdir(parents=True, exist_ok=True)
    for path in temporary_dir.glob("*.parquet"):
        path.replace(config.PARQUET_DIR / path.name)
    temporary_dir.rmdir()
    temporary_zstd.replace(config.ZSTD_PATH)
    manifest["duckdb"] = {
        "size_bytes": source_size, "sha256": sha256_file(config.DUCKDB_PATH),
        "compressed_file": config.ZSTD_PATH.name, "compressed_size_bytes": config.ZSTD_PATH.stat().st_size,
        "compressed_sha256": sha256_file(config.ZSTD_PATH), "compression": "zstd-19",
    }
    write_json(config.PARQUET_DIR / "manifest.json", manifest)
    log.info("Exported %d verified Parquet objects and %s", len(objects), config.ZSTD_PATH.name)
