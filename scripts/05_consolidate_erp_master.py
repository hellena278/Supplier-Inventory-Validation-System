import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Set

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import config
from supplier_checks.loader import EXPECTED_HEADERS


def _read_csv(path: Path) -> List[Dict[str, str]]:
    if not path.exists():
        raise FileNotFoundError(f"Required input missing: {path}. Run Phase 1 and Phase 2 first.")
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _write_csv(path: Path, fieldnames: List[str], rows: List[Dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def consolidate_erp_master(
    processed_dir: Path = config.PROCESSED_DIR,
    final_dir: Path = config.BASE_DIR / "data" / "final_erp",
) -> Dict[str, object]:
    """Merges auto-approved records with human-approved review decisions into final ERP import files."""
    # 1. Load Phase 1 & Phase 2 outputs
    valid_suppliers = _read_csv(processed_dir / "suppliers_valid.csv")
    review_suppliers = _read_csv(processed_dir / "suppliers_needs_review.csv")
    dup_pairs = _read_csv(processed_dir / "potential_duplicate_names.csv")
    sup_summary = json.loads((processed_dir / "validation_summary.json").read_text(encoding="utf-8"))

    ready_products = _read_csv(processed_dir / "products_erp_ready.csv")
    review_products = _read_csv(processed_dir / "products_needs_review.csv")
    prod_summary = json.loads((processed_dir / "product_validation_summary.json").read_text(encoding="utf-8"))

    # 2. Promote human-approved duplicate supplier pairs (review_decision == APPROVE_FIRST or KEEP_BOTH)
    approved_sup_ids: Set[str] = set()
    for pair in dup_pairs:
        decision = pair.get("review_decision", "").strip().upper()
        if decision in {"APPROVE", "APPROVE_FIRST", "MERGE_KEEP_FIRST"}:
            approved_sup_ids.add(pair["id_1"].strip().upper())
        elif decision == "KEEP_BOTH":
            approved_sup_ids.add(pair["id_1"].strip().upper())
            approved_sup_ids.add(pair["id_2"].strip().upper())

    promoted_suppliers: List[Dict[str, str]] = []
    for row in review_suppliers:
        if row["supplier_id"].strip().upper() in approved_sup_ids:
            clean = {k: row[k] for k in EXPECTED_HEADERS}
            clean["approval_source"] = "HUMAN_REVIEW_APPROVED"
            promoted_suppliers.append(clean)

    final_suppliers: List[Dict[str, str]] = []
    for row in valid_suppliers:
        clean = {k: row[k] for k in EXPECTED_HEADERS}
        clean["approval_source"] = "AUTO_VALIDATED"
        final_suppliers.append(clean)
    final_suppliers.extend(promoted_suppliers)

    final_sup_ids = {r["supplier_id"].strip().upper() for r in final_suppliers}

    # 3. Promote human-approved products (if optional 'review_decision' == APPROVE and supplier is approved)
    prod_cols = ["sku", "supplier_id", "product_name", "standard_unit", "standard_price", "standard_currency", "stock_qty"]
    promoted_products: List[Dict[str, str]] = []
    for row in review_products:
        decision = row.get("review_decision", "").strip().upper()
        if decision == "APPROVE" and row["supplier_id"].strip().upper() in final_sup_ids:
            clean = {k: row[k] for k in prod_cols}
            clean["approval_source"] = "HUMAN_REVIEW_APPROVED"
            promoted_products.append(clean)

    final_products: List[Dict[str, str]] = []
    for row in ready_products:
        if row["supplier_id"].strip().upper() in final_sup_ids:
            clean = {k: row[k] for k in prod_cols}
            clean["approval_source"] = "AUTO_VALIDATED"
            final_products.append(clean)
    final_products.extend(promoted_products)

    # 4. Write Final ERP Master CSVs
    _write_csv(final_dir / "final_erp_suppliers.csv", EXPECTED_HEADERS + ["approval_source"], final_suppliers)
    _write_csv(final_dir / "final_erp_inventory.csv", prod_cols + ["approval_source"], final_products)

    # 5. Write Executive Markdown Audit Report
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    held_suppliers = len(review_suppliers) - len(promoted_suppliers)
    held_products = len(review_products) - len(promoted_products)

    report = f"""# Master Data Onboarding & ERP Consolidation Audit Report
**Generated:** {timestamp}

## 1. Cryptographic Source Integrity (SHA-256)
- **Supplier Raw File (`{sup_summary['raw_file']}`):** `{sup_summary['raw_sha256']}`
- **Product Raw File (`{prod_summary['raw_products_file']}`):** `{prod_summary['raw_products_sha256']}`

## 2. Phase 1 — Supplier Onboarding Summary

| Metric | Count |
| :--- | :---: |
| Total Parsed Supplier Records | {sup_summary['parsed_records']} |
| Auto-Validated (`suppliers_valid.csv`) | {sup_summary['valid_count']} |
| Promoted from Human Review | {len(promoted_suppliers)} |
| Held Pending Human Review | {held_suppliers} |
| Rejected (Hard Errors / Conflicts) | {sup_summary['rejected_count']} |
| **Final ERP-Ready Suppliers** | **{len(final_suppliers)}** |

## 3. Phase 2 — Product & Inventory Summary

| Metric | Count |
| :--- | :---: |
| Total Parsed Product Lines | {prod_summary['parsed_products']} |
| Auto-Standardised (`products_erp_ready.csv`) | {prod_summary['erp_ready_count']} |
| Promoted from Buyer Review | {len(promoted_products)} |
| Held Pending Buyer Review (>15% Price / New SKU) | {held_products} |
| Rejected (Unapproved Vendor / Bad Unit / Qty) | {prod_summary['rejected_count']} |
| **Final ERP-Ready Inventory SKUs** | **{len(final_products)}** |

## 4. ERP Import Files Generated
- `data/final_erp/final_erp_suppliers.csv` ({len(final_suppliers)} records)
- `data/final_erp/final_erp_inventory.csv` ({len(final_products)} records)
"""
    (final_dir / "audit_report.md").write_text(report, encoding="utf-8")

    return {
        "final_erp_suppliers": len(final_suppliers),
        "held_suppliers_pending_review": held_suppliers,
        "final_erp_inventory": len(final_products),
        "held_products_pending_review": held_products,
        "audit_report": str(final_dir / "audit_report.md"),
    }


if __name__ == "__main__":
    result = consolidate_erp_master()
    print("\n=== PHASE 3: FINAL ERP CONSOLIDATION COMPLETE ===")
    print(json.dumps(result, indent=2))
