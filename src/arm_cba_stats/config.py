from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PAGES_DIR = RAW_DIR / "pages"
FILES_DIR = RAW_DIR / "files"
CATALOG_DIR = DATA_DIR / "catalog"
TRANSLATIONS_DIR = DATA_DIR / "translations"
SQL_DIR = ROOT / "sql"
DOCS_DIR = ROOT / "docs"
VENDOR_DIR = ROOT / "vendor"
DUCKDB_PATH = DATA_DIR / "arm_cba_stats.duckdb"
ZSTD_PATH = DATA_DIR / "arm_cba_stats.duckdb.zst"
PARQUET_DIR = DATA_DIR / "parquet"
RELEASE_DIR = DATA_DIR / "release"
REPOSITORY_URL = "https://github.com/opendataam/arm-cba-stats"

BASE_URL = "https://www.cba.am"
LANGS = ("en", "hy")
EXPORT_EXTENSIONS = ("xlsx", "json", "xml")
USER_AGENT = "arm-cba-stats-collector/0.1 (open data research; python-requests)"
HTTP_TIMEOUT = 180
HTTP_RETRIES = 4
HTTP_DELAY = 0.25

LM_STUDIO_URL = "http://127.0.0.1:1234/v1"
LM_STUDIO_MODEL = "translategemma-12b-it"
