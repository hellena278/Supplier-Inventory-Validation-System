import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import config
from supplier_checks.pipeline import compute_sha256, run_validation_pipeline


def main() -> None:
    raw_path = config.RAW_DATA_PATH
    fp_path = raw_path.parent / "suppliers_raw.sha256"

    # 1. Audit Safeguard: Verify raw file was never altered
    if fp_path.exists():
        expected_hash = fp_path.read_text(encoding="utf-8").strip()
        actual_hash = compute_sha256(raw_path)
        if expected_hash != actual_hash:
            raise RuntimeError("AUDIT FAILURE: Raw supplier file hash does not match saved fingerprint!")

    # 2. Run the validation & sorting pipeline
    summary = run_validation_pipeline(raw_path=raw_path, output_dir=config.PROCESSED_DIR)

    print("\n=== SUPPLIER ONBOARDING VALIDATION COMPLETE ===")
    print(json.dumps(summary, indent=2))
    print(f"\n✓ Output files saved in: {config.PROCESSED_DIR}\n")


if __name__ == "__main__":
    main()
