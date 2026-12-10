import logging

import duckdb

from . import config

log = logging.getLogger(__name__)
PREFIXES = [("meta_", "Metadata and provenance"), ("dim_", "Dimensions"), ("price_", "Canonical observations"),
            ("observation_", "Source lineage"), ("raw_", "Lossless source cells"), ("source_", "Source text"),
            ("translation", "Translations"), ("qc_", "Data quality"), ("v_", "Views")]
TEXT = {
    "en": {"title": "Source inventory", "generated": "Generated from DuckDB by the docs command; do not edit manually.",
           "summary": "The snapshot contains **{files} complete exports** ({size:.1f} MiB), two HTML pages and **{observations:,} canonical observations**. Every observation has six value-level source records.",
           "headers": ["file", "language", "format", "size, KiB", "observations", "SHA-256", "source"]},
    "hy": {"title": "Աղբյուրների ցանկ", "generated": "Ստեղծված է DuckDB-ից docs հրամանով․ ձեռքով մի խմբագրեք։",
           "summary": "Պահոցը ներառում է **{files} ամբողջական արտահանում** ({size:.1f} ՄԲ), երկու HTML էջ և **{observations:,} հիմնական դիտարկում**։ Յուրաքանչյուր դիտարկում ունի աղբյուրների վեց գրառում։",
           "headers": ["ֆայլ", "լեզու", "ձևաչափ", "չափ, ԿԲ", "դիտարկումներ", "SHA-256", "աղբյուր"]},
    "ru": {"title": "Перечень источников", "generated": "Создано из DuckDB командой docs; не редактировать вручную.",
           "summary": "Снимок содержит **{files} полных выгрузок** ({size:.1f} МиБ), две HTML-страницы и **{observations:,} нормализованных наблюдений**. Для каждого наблюдения сохранены шесть исходных представлений.",
           "headers": ["файл", "язык", "формат", "размер, КиБ", "наблюдения", "SHA-256", "источник"]},
}


def md(value) -> str:
    return "" if value is None else str(value).replace("|", "\\|").replace("\n", " ")


def row(values) -> str:
    return "| " + " | ".join(md(value) for value in values) + " |"


def write_inventory(connection) -> None:
    files = connection.execute("""
        SELECT f.file_id, f.lang, f.ext, round(f.size_bytes / 1024.0), f.sha256, f.url,
               (SELECT count(*) FROM observation_source s WHERE s.file_id = f.file_id) AS n
        FROM meta_file f ORDER BY f.lang, f.ext
    """).fetchall()
    observations = connection.execute("SELECT count(*) FROM price_observation").fetchone()[0]
    size = sum(record[3] or 0 for record in files) / 1024
    for lang, text in TEXT.items():
        lines = [f"# {text['title']}", "", text["generated"], "",
                 text["summary"].format(files=len(files), size=size, observations=observations), "",
                 row(text["headers"]), "|" + "---|" * len(text["headers"])]
        for file_id, source_lang, ext, kb, sha256, url, count in files:
            lines.append(row([file_id, source_lang, ext, kb, f"{count:,}", f"`{sha256}`", f"[CBA]({url})"]))
        path = config.DOCS_DIR / lang / "inventory.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_dictionary(connection) -> None:
    objects = connection.execute("""
        SELECT table_name, 'table', comment FROM duckdb_tables() WHERE schema_name = 'main'
        UNION ALL
        SELECT view_name, 'view', comment FROM duckdb_views() WHERE schema_name = 'main' AND NOT internal
        ORDER BY 1
    """).fetchall()
    columns = connection.execute("""
        SELECT table_name, column_name, data_type, comment
        FROM duckdb_columns() WHERE schema_name = 'main' ORDER BY table_name, column_index
    """).fetchall()
    by_table = {}
    for table, name, data_type, comment in columns:
        by_table.setdefault(table, []).append((name, data_type, comment))
    lines = ["# Data dictionary", "",
             "Generated from DuckDB catalog comments by the docs command; do not edit manually. Localized schema guides are in [Armenian](hy/database.md) and [Russian](ru/database.md).", ""]
    for prefix, title in PREFIXES:
        selected = [record for record in objects if record[0].startswith(prefix)]
        if not selected:
            continue
        lines.extend([f"## {title}", ""])
        for name, kind, comment in selected:
            count = connection.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0]
            lines.extend([f"### `{name}` ({kind}, {count:,} rows)", "", md(comment) or "No description.", "",
                          "| column | type | description |", "|---|---|---|"])
            for column, data_type, column_comment in by_table.get(name, []):
                lines.append(row([f"`{column}`", data_type, column_comment]))
            lines.append("")
    path = config.DOCS_DIR / "data_dictionary.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def generate() -> None:
    if not config.DUCKDB_PATH.exists():
        raise FileNotFoundError("Build the database first")
    connection = duckdb.connect(str(config.DUCKDB_PATH), read_only=True)
    write_inventory(connection)
    write_dictionary(connection)
    connection.close()
    log.info("Generated trilingual inventories and the data dictionary")
