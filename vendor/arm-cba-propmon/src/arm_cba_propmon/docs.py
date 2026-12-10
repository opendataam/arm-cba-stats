import logging

import duckdb

from . import config
from .prose import ProseTranslator

log = logging.getLogger(__name__)


def markdown_table(headers, rows):
    def cell(value):
        return str(value if value is not None else "").replace("|", "\\|").replace("\n", " ")

    lines = ["| " + " | ".join(cell(value) for value in headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(cell(value) for value in row) + " |")
    return "\n".join(lines)


def generate_inventory(connection) -> str:
    files = connection.execute("""
        SELECT file_id, source_lang, file_kind, format,
               COALESCE(period_year || 'Q' || period_quarter, '—'), size_bytes, left(sha256, 12), url
        FROM meta_file ORDER BY file_kind, file_id
    """).fetchall()
    series = connection.execute("""
        SELECT series_id, series_kind, geography_code, label_en, first_period, last_period, observation_count
        FROM v_series ORDER BY series_kind, series_id
    """).fetchall()
    checks = connection.execute("SELECT check_name, status, details FROM qc_summary ORDER BY check_name").fetchall()
    return f"""# Source and data inventory

## Files

{markdown_table(('File ID', 'Language', 'Kind', 'Format', 'Period', 'Bytes', 'SHA-256 prefix', 'URL'), files)}

## Indicators

{markdown_table(('Series ID', 'Kind', 'Geography', 'Official English label', 'First', 'Last', 'Observations'), series)}

## Quality checks

{markdown_table(('Check', 'Status', 'Details'), checks)}
"""


def generate_dictionary(connection) -> str:
    objects = connection.execute("""
        SELECT table_name, 'BASE TABLE' AS table_type, comment FROM duckdb_tables() WHERE schema_name = 'main' AND NOT internal
        UNION ALL
        SELECT view_name, 'VIEW', comment FROM duckdb_views() WHERE schema_name = 'main' AND NOT internal
        ORDER BY table_type, table_name
    """).fetchall()
    sections = ["# Data dictionary\n", "Generated from DuckDB catalog comments after the final build.\n"]
    for name, object_type, comment in objects:
        columns = connection.execute("""
            SELECT column_name, data_type, is_nullable, comment
            FROM duckdb_columns()
            WHERE schema_name = 'main' AND table_name = ?
            ORDER BY column_index
        """, [name]).fetchall()
        sections.append(f"## `{name}`\n\nType: `{object_type}`. {comment or ''}\n")
        sections.append(markdown_table(("Column", "Type", "Nullable", "Description"), columns) + "\n")
    return "\n".join(sections)


def generate_docs() -> None:
    connection = duckdb.connect(str(config.DUCKDB_PATH), read_only=True)
    (config.DOCS_DIR / "en" / "inventory.md").write_text(generate_inventory(connection), encoding="utf-8")
    dictionary = generate_dictionary(connection)
    connection.close()
    (config.DOCS_DIR / "en" / "data_dictionary.md").write_text(dictionary, encoding="utf-8")
    (config.DOCS_DIR / "data_dictionary.md").write_text(dictionary, encoding="utf-8")
    translator = ProseTranslator()
    for lang in ("hy", "ru"):
        root_readme = config.ROOT / f"README.{lang}.md"
        root_readme.write_text(translator.markdown((config.ROOT / "README.md").read_text(encoding="utf-8"), lang), encoding="utf-8")
        target_dir = config.DOCS_DIR / lang
        target_dir.mkdir(parents=True, exist_ok=True)
        for source in sorted((config.DOCS_DIR / "en").glob("*.md")):
            target = target_dir / source.name
            target.write_text(translator.markdown(source.read_text(encoding="utf-8"), lang), encoding="utf-8")
            log.info("Localized %s", target.relative_to(config.ROOT))
