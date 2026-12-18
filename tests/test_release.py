"""Release packaging on synthetic files: archives, snapshot verification, quality gate and notes."""

import json
import os
import zipfile

import duckdb
import pytest

from arm_cba_stats.release import default_tag, notes, quality_summary, raw_members, verify_snapshot, write_zip
from arm_cba_stats.utils import sha256_file


def test_zip_is_byte_identical_for_equal_inputs(tmp_path):
    (tmp_path / "b.csv").write_text("b,1\n" * 100, encoding="utf-8")
    (tmp_path / "a.xlsx").write_bytes(b"PK workbook bytes")
    members = [(tmp_path / "b.csv", "data/b.csv"), (tmp_path / "a.xlsx", "data/a.xlsx")]
    first = tmp_path / "first.zip"
    write_zip(first, members)
    os.utime(tmp_path / "b.csv", (1_000_000_000, 1_000_000_000))
    second = tmp_path / "second.zip"
    assert write_zip(second, list(reversed(members))) == 2
    assert first.read_bytes() == second.read_bytes()
    with zipfile.ZipFile(first) as archive:
        assert archive.namelist() == ["data/a.xlsx", "data/b.csv"]
        assert archive.getinfo("data/a.xlsx").compress_type == zipfile.ZIP_STORED
        assert archive.getinfo("data/b.csv").compress_type == zipfile.ZIP_DEFLATED
        assert archive.read("data/b.csv") == (tmp_path / "b.csv").read_bytes()
    assert not (tmp_path / "first.zip.tmp").exists()


def test_stored_zip_does_not_compress(tmp_path):
    (tmp_path / "manifest.json").write_text("{}" * 100, encoding="utf-8")
    write_zip(tmp_path / "parquet.zip", [(tmp_path / "manifest.json", "parquet/manifest.json")], stored=True)
    with zipfile.ZipFile(tmp_path / "parquet.zip") as archive:
        assert archive.getinfo("parquet/manifest.json").compress_type == zipfile.ZIP_STORED


def snapshot(tmp_path):
    database, compressed, parquet_dir = tmp_path / "db.duckdb", tmp_path / "db.duckdb.zst", tmp_path / "parquet"
    database.write_bytes(b"database")
    compressed.write_bytes(b"compressed")
    parquet_dir.mkdir()
    (parquet_dir / "main__t.parquet").write_bytes(b"table")
    manifest = {
        "objects": [{"file": "main__t.parquet", "sha256": sha256_file(parquet_dir / "main__t.parquet")}],
        "duckdb": {"sha256": sha256_file(database), "compressed_sha256": sha256_file(compressed)},
    }
    (parquet_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return database, compressed, parquet_dir


def test_snapshot_of_the_current_database_is_accepted(tmp_path):
    database, compressed, parquet_dir = snapshot(tmp_path)
    assert verify_snapshot(database, compressed, parquet_dir)["objects"][0]["file"] == "main__t.parquet"


@pytest.mark.parametrize("change", ["database", "compressed", "parquet", "extra"])
def test_stale_snapshot_is_rejected(tmp_path, change):
    database, compressed, parquet_dir = snapshot(tmp_path)
    if change == "database":
        database.write_bytes(b"rebuilt database")
    elif change == "compressed":
        compressed.write_bytes(b"other")
    elif change == "parquet":
        (parquet_dir / "main__t.parquet").write_bytes(b"other table")
    else:
        (parquet_dir / "main__u.parquet").write_bytes(b"table not in the manifest")
    with pytest.raises(ValueError, match="make snapshot"):
        verify_snapshot(database, compressed, parquet_dir)


def test_missing_snapshot_is_reported(tmp_path):
    with pytest.raises(FileNotFoundError, match="make snapshot"):
        verify_snapshot(tmp_path / "db.duckdb", tmp_path / "db.duckdb.zst", tmp_path / "parquet")


def test_failed_quality_check_blocks_the_release():
    connection = duckdb.connect()
    connection.execute("CREATE TABLE qc_summary (check_name VARCHAR, status VARCHAR, details VARCHAR)")
    connection.execute("INSERT INTO qc_summary VALUES ('a', 'OK', ''), ('b', 'WARN', ''), ('c', 'WARN', '')")
    assert quality_summary(connection) == {"OK": 1, "WARN": 2}
    connection.execute("INSERT INTO qc_summary VALUES ('broken_check', 'ERROR', '')")
    with pytest.raises(ValueError, match="broken_check"):
        quality_summary(connection)


def test_default_tag_is_the_catalogue_date(tmp_path):
    (tmp_path / "collection.json").write_text('{"catalogued_at": "2026-12-10T11:34:52+00:00"}', encoding="utf-8")
    assert default_tag(tmp_path) == "data-2026-12-10"
    with pytest.raises(FileNotFoundError):
        default_tag(tmp_path / "missing")


def test_raw_members_keep_repository_paths(tmp_path):
    (tmp_path / "raw" / "files").mkdir(parents=True)
    (tmp_path / "raw" / "files" / "x.pdf").write_bytes(b"%PDF")
    (tmp_path / "catalog").mkdir()
    (tmp_path / "catalog" / "files.json").write_text("[]", encoding="utf-8")
    (tmp_path / "parquet").mkdir()
    (tmp_path / "parquet" / "t.parquet").write_bytes(b"not a source")
    assert [name for _, name in raw_members(tmp_path)] == ["data/catalog/files.json", "data/raw/files/x.pdf"]
    with pytest.raises(FileNotFoundError):
        raw_members(tmp_path / "empty")


def test_notes_name_every_asset_and_the_commit():
    info = {
        "tag": "data-2026-12-10", "git_commit": "0123456789abcdef", "repository": "https://github.com/o/r",
        "source": {"url": "https://www.cba.am/en/statistics", "catalogued_at": "2026-12-10T11:34:52+00:00",
                   "downloaded_at": "2026-12-10T11:35:51+00:00"},
        "counts": {"pages": 3, "files": 4, "exports": 2, "documents": 2, "observations": 12345, "series": 6,
                   "cells": 7, "pdf_pages": 8, "word_units": 9},
        "quality_checks": {"OK": 30, "WARN": 2},
        "assets": [{"file": name, "size_bytes": 2 * 1024 ** 2, "sha256": "f" * 64}
                   for name in ("arm_cba_stats.duckdb.zst", "arm_cba_stats-parquet.zip", "release.json")],
    }
    text = notes(info)
    assert text.startswith("# Central Bank of Armenia statistics: data-2026-12-10\n")
    assert "commit `0123456789ab`" in text and "12,345 analytical observations" in text
    assert "30 OK, 2 WARN, 0 ERROR" in text and "/blob/data-2026-12-10/docs/en/data_quality.md" in text
    assert all(f"| `{name}` |" in text for name in ("arm_cba_stats.duckdb.zst", "arm_cba_stats-parquet.zip",
                                                     "release.json"))
    assert "2.0 MiB" in text
