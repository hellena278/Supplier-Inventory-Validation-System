import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import config
from product_checks.validator import run_product_validation_pipeline
from supplier_checks.pipeline import compute_sha256


def main() -> None:
    prod_path = config.RAW_PRODUCTS_PATH
    fp_path = prod_path.parent / "products_raw.sha256"

    if fp_path.exists():
        if fp_path.read_text(encoding="utf-8").strip() != compute_sha256(prod_path):
            raise RuntimeError("AUDIT FAILURE: Raw product file hash does not match saved fingerprint!")

    summary = run_product_validation_pipeline()
    print("\n=== PHASE 2: PRODUCT & INVENTORY VALIDATION COMPLETE ===")
    print(json.dumps(summary, indent=2))
    print(f"\n✓ Output files saved in: {config.PROCESSED_PRODUCTS_DIR}\n")


if __name__ == "__main__":
    main()
