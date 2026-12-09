import csv
import os
import stat
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import config
from product_checks.validator import EXPECTED_PRODUCT_HEADERS
from supplier_checks.pipeline import compute_sha256


def generate_product_datasets() -> None:
    erp_path = config.ERP_CATALOG_PATH
    prod_path = config.RAW_PRODUCTS_PATH

    if erp_path.exists() or prod_path.exists():
        raise FileExistsError("Refusing to overwrite existing Phase 2 raw audit files.")

    erp_path.parent.mkdir(parents=True, exist_ok=True)

    # 1. Existing internal ERP Master Catalog (SKU, agreed price, currency)
    erp_rows = [
        ["SKU-1001", "12.50", "MYR"],
        ["SKU-1002", "85.00", "MYR"],
        ["SKU-1003", "4.20", "MYR"],
        ["SKU-1004", "45.00", "USD"],
        ["SKU-1005", "18.00", "MYR"],
    ]
    with erp_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sku", "erp_price", "erp_currency"])
        w.writerows(erp_rows)

    # 2. Incoming Supplier Product Submissions (mix of clean, auto-standardisable, review & rejected)
    product_rows = [
        # Clean & safe auto-standardisation -> ERP_READY
        ["SKU-1001", "SUP-0001", "CNC Machined Steel Shaft", "pcs", "RM 12.50", "", "250"],
        ["SKU-1002", "SUP-0002", "IC Leadframe Tray 300mm", "boxes", "88.00", "MYR", "120"],
        ["SKU-1003", "SUP-0003", "M8 Stainless Hex Bolt", "pieces", "4.20", "myr", "1500"],
        ["SKU-1004", "SUP-0005", "Cold-Chain Insulated Liner", "ea", "$45.00", "", "80"],

        # Business risk flags -> NEEDS_REVIEW
        ["SKU-1005", "SUP-0004", "Industrial Epoxy Resin 5L", "ltr", "24.50", "MYR", "60"],   # +36% price hike (>15%)
        ["SKU-9999", "SUP-0006", "Custom Marine Brass Valve", "ea", "140.00", "MYR", "15"],   # New SKU not in ERP

        # Hard errors -> REJECTED
        ["SKU-1001", "SUP-0016", "Counterfeit Valve Kit", "pcs", "10.00", "MYR", "50"],       # Unapproved vendor (SUP-0016 failed Phase 1)
        ["SKU-1002", "SUP-0001", "Sensor Bracket", "buckets", "15.00", "MYR", "30"],          # Unknown unit 'buckets'
        ["SKU-1003", "SUP-0002", "Copper Wire Spool", "kg", "-12.00", "MYR", "-5"],           # Negative price & negative stock
    ]
    with prod_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(EXPECTED_PRODUCT_HEADERS)
        w.writerows(product_rows)

    for p in (erp_path, prod_path):
        os.chmod(p, stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)

    (prod_path.parent / "products_raw.sha256").write_text(compute_sha256(prod_path), encoding="utf-8")
    print(f"✓ Created {len(erp_rows)} ERP master items & {len(product_rows)} incoming supplier products.")


if __name__ == "__main__":
    generate_product_datasets()
