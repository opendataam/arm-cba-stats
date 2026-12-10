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
DUCKDB_PATH = DATA_DIR / "arm_cba_propmon.duckdb"
ZSTD_PATH = DATA_DIR / "arm_cba_propmon.duckdb.zst"
PARQUET_DIR = DATA_DIR / "parquet"

BASE_URL = "https://www.cba.am"
SECTION_ID = 277
METHODOLOGY_SECTION_ID = 225
LANGS = ("en", "hy")
CALC_TYPES = (1, 5, 7, 15, 22)
ORIGINAL_URL = "https://www.cba.am/en/statistics/residential-property-price-index/2777"

USER_AGENT = "arm-cba-propmon-collector/0.1 (open data research; python-requests)"
HTTP_TIMEOUT = 120
HTTP_RETRIES = 4
HTTP_DELAY = 0.35

LM_STUDIO_URL = "http://127.0.0.1:1234/v1"
LM_STUDIO_MODEL = "translategemma-12b-it"
