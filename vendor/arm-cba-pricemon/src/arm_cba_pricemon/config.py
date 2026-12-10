from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PAGES_DIR = RAW_DIR / "pages"
API_DIR = RAW_DIR / "api"
FILES_DIR = RAW_DIR / "files"
CATALOG_DIR = DATA_DIR / "catalog"
TRANSLATIONS_DIR = DATA_DIR / "translations"
SQL_DIR = ROOT / "sql"
DOCS_DIR = ROOT / "docs"
DUCKDB_PATH = DATA_DIR / "arm_cba_pricemon.duckdb"
PARQUET_DIR = DATA_DIR / "parquet"

BASE_URL = "https://www.cba.am"
SECTION_PATH = "statistics/price-statistics/27"
LANGS = ("en", "hy")
EXPORT_EXTENSIONS = ("xlsx", "json", "xml")
CALC_TYPES = (5, 7, 6, 15)

USER_AGENT = "arm-cba-pricemon/0.1 (open data research; python-requests)"
HTTP_TIMEOUT = 120
HTTP_RETRIES = 4
HTTP_DELAY = 0.25

LM_STUDIO_URL = "http://127.0.0.1:1234/v1/chat/completions"
TRANSLATION_MODEL = "translategemma-12b-it"
TRANSLATION_PROMPT_VERSION = "professional_price_stats_v2"
