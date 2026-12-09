from pathlib import Path

# Folder paths
BASE_DIR = Path(__file__).resolve().parent
RAW_DATA_PATH = BASE_DIR / "data" / "raw" / "suppliers_raw.csv"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
EXPECTED_DIR = BASE_DIR / "data" / "expected"

# Mandatory columns that cannot be blank or placeholders
REQUIRED_FIELDS = [
    "supplier_id",
    "supplier_name",
    "contact_email",
    "country",
    "category",
    "payment_terms_days",
    "status",
]

# Values treated as "empty"
EMPTY_PLACEHOLDERS = {"", "n/a", "na", "none", "null", "tbd", "-"}

# Hardened business rules (fixes the QA audit loopholes!)
ID_PATTERN = r"^SUP-[0-9]{4}$"
ALLOWED_STATUSES = {"Active", "Pending", "Inactive"}
MIN_PAYMENT_TERMS_DAYS = 1
MAX_PAYMENT_TERMS_DAYS = 180
NAME_SIMILARITY_THRESHOLD = 0.90


# --- PHASE 2: INVENTORY & PRODUCT CATALOG SETTINGS ---
RAW_PRODUCTS_PATH = BASE_DIR / "data" / "raw" / "products_raw.csv"
ERP_CATALOG_PATH = BASE_DIR / "data" / "raw" / "erp_catalog.csv"
PROCESSED_PRODUCTS_DIR = BASE_DIR / "data" / "processed"

REQUIRED_PRODUCT_FIELDS = [
    "sku",
    "supplier_id",
    "product_name",
    "unit",
    "unit_price",
    "currency",
    "stock_qty",
]

UNIT_MAPPING = {
    "ea": "EA", "each": "EA", "pc": "EA", "pcs": "EA", "piece": "EA", "pieces": "EA",
    "kg": "KG", "kgs": "KG", "kilogram": "KG",
    "box": "BOX", "boxes": "BOX",
    "ltr": "LTR", "liter": "LTR", "litres": "LTR",
}

ALLOWED_CURRENCIES = {"MYR", "USD", "SGD"}
PRICE_VARIANCE_THRESHOLD = 0.15
