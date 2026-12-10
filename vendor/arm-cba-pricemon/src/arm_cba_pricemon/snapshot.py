import logging
import shutil

import duckdb

from . import config
from .utils import sha256_file, utc_now, write_json

log = logging.getLogger(__name__)


def create_snapshot() -> None:
    if not config.DUCKDB_PATH.exists():
        raise FileNotFoundError("Build the database first")
    temporary = config.DATA_DIR / "parquet.building"
    previous = config.DATA_DIR / "parquet.previous"
    if temporary.exists():
        shutil.rmtree(temporary)
    if previous.exists():
        shutil.rmtree(previous)
    temporary.mkdir(parents=True)
    connection = duckdb.connect(str(config.DUCKDB_PATH), read_only=True)
    objects = connection.execute("""
        SELECT table_name, 'table' AS kind FROM duckdb_tables() WHERE schema_name = 'main'
        UNION ALL
        SELECT view_name, 'view' FROM duckdb_views() WHERE schema_name = 'main' AND NOT internal
        ORDER BY 1
    """).fetchall()
    manifest = {"created_at": utc_now(), "database": config.DUCKDB_PATH.name,
                "database_sha256": sha256_file(config.DUCKDB_PATH), "objects": []}
    try:
        for name, kind in objects:
            path = temporary / f"{name}.parquet"
            connection.execute(f"COPY (SELECT * FROM \"{name}\") TO ? (FORMAT PARQUET, COMPRESSION ZSTD)", [str(path)])
            differences = connection.execute("""
                SELECT count(*) FROM (
                    (SELECT * FROM read_parquet(?) EXCEPT ALL SELECT * FROM main.""" + f'"{name}"' + """)
                    UNION ALL
                    (SELECT * FROM main.""" + f'"{name}"' + """ EXCEPT ALL SELECT * FROM read_parquet(?))
                ) differences
            """, [str(path), str(path)]).fetchone()[0]
            if differences:
                raise ValueError(f"Parquet verification failed for {name}: {differences} differences")
            count = connection.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0]
            manifest["objects"].append({"name": name, "kind": kind, "rows": count,
                                        "file": path.name, "size_bytes": path.stat().st_size,
                                        "sha256": sha256_file(path)})
    finally:
        connection.close()
    write_json(temporary / "manifest.json", manifest)
    if config.PARQUET_DIR.exists():
        config.PARQUET_DIR.replace(previous)
    temporary.replace(config.PARQUET_DIR)
    if previous.exists():
        shutil.rmtree(previous)
    log.info("Exported and verified %d Parquet objects", len(objects))
