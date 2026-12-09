import csv
import json
import re
from pathlib import Path
from typing import Dict, List, Set, Tuple

import config
from supplier_checks.issues import ValidationIssue
from supplier_checks.pipeline import compute_sha256

EXPECTED_PRODUCT_HEADERS = [
    "sku",
    "supplier_id",
    "product_name",
    "unit",
    "unit_price",
    "currency",
    "stock_qty",
]


def _load_valid_supplier_ids(valid_suppliers_path: Path) -> Set[str]:
    if not valid_suppliers_path.exists():
        raise FileNotFoundError(
            f"Phase 1 output missing: {valid_suppliers_path}. Run Phase 1 (02_run_validation.py) first."
        )
    with valid_suppliers_path.open("r", encoding="utf-8", newline="") as f:
        return {row["supplier_id"].strip().upper() for row in csv.DictReader(f) if row.get("supplier_id")}


def _load_erp_catalog(erp_path: Path) -> Dict[str, Tuple[float, str]]:
    """Loads existing ERP master catalog: {SKU: (erp_price, erp_currency)}."""
    if not erp_path.exists():
        return {}
    catalog: Dict[str, Tuple[float, str]] = {}
    with erp_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            sku = row["sku"].strip().upper()
            catalog[sku] = (float(row["erp_price"]), row["erp_currency"].strip().upper())
    return catalog


def _parse_clean_price(raw_price: str, raw_currency: str) -> Tuple[float, str]:
    """Safely strips currency prefixes like 'RM 12.50' or '$45.00' into (float, ISO_CURRENCY)."""
    text = raw_price.strip()
    curr = raw_currency.strip().upper()

    if text.upper().startswith("RM"):
        curr = curr or "MYR"
        text = text[2:].strip()
    elif text.startswith("$"):
        curr = curr or "USD"
        text = text[1:].strip()

    cleaned_num = re.sub(r"[, ]+", "", text)
    return float(cleaned_num), curr


def _write_csv(path: Path, fieldnames: List[str], rows: List[Dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def run_product_validation_pipeline(
    raw_products_path: Path = config.RAW_PRODUCTS_PATH,
    valid_suppliers_path: Path = config.PROCESSED_DIR / "suppliers_valid.csv",
    erp_catalog_path: Path = config.ERP_CATALOG_PATH,
    output_dir: Path = config.PROCESSED_PRODUCTS_DIR,
) -> Dict[str, object]:
    valid_suppliers = _load_valid_supplier_ids(valid_suppliers_path)
    erp_catalog = _load_erp_catalog(erp_catalog_path)

    raw_text = raw_products_path.read_text(encoding="utf-8")
    reader = csv.reader(raw_text.splitlines())
    header = next(reader, None)
    if header != EXPECTED_PRODUCT_HEADERS:
        raise ValueError(f"Product header mismatch. Expected {EXPECTED_PRODUCT_HEADERS}, got {header}")

    valid_rows: List[Dict[str, str]] = []
    review_rows: List[Dict[str, str]] = []
    rejected_rows: List[Dict[str, str]] = []
    issues: List[ValidationIssue] = []
    parsed_count = 0

    for excel_row, row in enumerate(reader, start=2):
        if not row or all(c.strip() == "" for c in row):
            issues.append(ValidationIssue(excel_row, "", "ERROR", "BLANK_ROW", "Blank line in product CSV."))
            continue
        if len(row) != len(EXPECTED_PRODUCT_HEADERS):
            issues.append(ValidationIssue(excel_row, row[0].strip(), "ERROR", "MALFORMED_ROW", "Column count mismatch."))
            continue

        parsed_count += 1
        rec = dict(zip(EXPECTED_PRODUCT_HEADERS, row))
        sku = rec["sku"].strip().upper()
        sup_id = rec["supplier_id"].strip().upper()
        prod_name = rec["product_name"].strip()

        row_errors: List[str] = []
        row_warnings: List[str] = []

        # 1. Missing required fields (allow currency to be inferred from RM/$ prefix in unit_price)
        for field in config.REQUIRED_PRODUCT_FIELDS:
            if field == "currency" and (rec["unit_price"].strip().upper().startswith("RM") or rec["unit_price"].strip().startswith("$")):
                continue
            if rec[field].strip().lower() in config.EMPTY_PLACEHOLDERS:
                row_errors.append(f"[MISSING_FIELD] '{field}' is blank.")

        # 2. Foreign-Key check against Phase 1 approved suppliers
        if sup_id and sup_id not in valid_suppliers:
            row_errors.append(f"[UNAPPROVED_SUPPLIER] '{sup_id}' is not in Phase 1 suppliers_valid.csv.")

        # 3. Safe auto-standardisation: Measurement Unit ("pcs" -> "EA")
        raw_unit = rec["unit"].strip().lower()
        clean_unit = config.UNIT_MAPPING.get(raw_unit, "")
        if raw_unit and not clean_unit:
            row_errors.append(f"[INVALID_UNIT] Unknown measurement unit '{rec['unit'].strip()}'.")

        # 4. Safe auto-standardisation: Price & Currency ("RM 12.50" -> 12.50 MYR)
        clean_price = 0.0
        clean_curr = ""
        if rec["unit_price"].strip().lower() not in config.EMPTY_PLACEHOLDERS:
            try:
                clean_price, clean_curr = _parse_clean_price(rec["unit_price"], rec["currency"])
                if clean_price <= 0:
                    row_errors.append(f"[INVALID_PRICE] Price must be > 0, got {clean_price}.")
                if clean_curr not in config.ALLOWED_CURRENCIES:
                    row_errors.append(f"[INVALID_CURRENCY] Currency '{clean_curr}' not in {sorted(config.ALLOWED_CURRENCIES)}.")
            except ValueError:
                row_errors.append(f"[INVALID_PRICE] Cannot parse price '{rec['unit_price']}'.")

        # 5. Stock / Inventory Quantity check
        clean_qty = 0
        if rec["stock_qty"].strip().lower() not in config.EMPTY_PLACEHOLDERS:
            try:
                clean_qty = int(rec["stock_qty"].strip())
                if clean_qty < 0:
                    row_errors.append(f"[NEGATIVE_STOCK] Stock qty cannot be negative ({clean_qty}).")
            except ValueError:
                row_errors.append(f"[INVALID_STOCK] Stock qty '{rec['stock_qty']}' must be a whole integer.")

        # 6. ERP Master Price Conflict & New SKU check (only if no hard errors)
        if not row_errors:
            if sku not in erp_catalog:
                row_warnings.append(f"[NEW_SKU] SKU '{sku}' not found in ERP master catalog; buyer approval required.")
            else:
                erp_price, erp_curr = erp_catalog[sku]
                if clean_curr != erp_curr:
                    row_warnings.append(f"[CURRENCY_CONFLICT] Submitted {clean_curr} vs ERP master {erp_curr}.")
                elif erp_price > 0:
                    variance = abs(clean_price - erp_price) / erp_price
                    if variance > config.PRICE_VARIANCE_THRESHOLD:
                        pct = variance * 100
                        row_warnings.append(
                            f"[PRICE_VARIANCE] Submitted {clean_price:.2f} vs ERP {erp_price:.2f} ({pct:.1f}% diff > 15%)."
                        )

        # Route into 3 piles
        if row_errors:
            for msg in row_errors:
                issues.append(ValidationIssue(excel_row, sup_id, "ERROR", "PRODUCT_ERROR", msg))
            rejected_rows.append(
                {
                    "source_row": str(excel_row),
                    **rec,
                    "rejection_reasons": " | ".join(row_errors),
                }
            )
        elif row_warnings:
            for msg in row_warnings:
                issues.append(ValidationIssue(excel_row, sup_id, "WARNING", "PRODUCT_REVIEW", msg))
            review_rows.append(
                {
                    "source_row": str(excel_row),
                    "sku": sku,
                    "supplier_id": sup_id,
                    "product_name": prod_name,
                    "standard_unit": clean_unit,
                    "standard_price": f"{clean_price:.2f}",
                    "standard_currency": clean_curr,
                    "stock_qty": str(clean_qty),
                    "review_reasons": " | ".join(row_warnings),
                }
            )
        else:
            valid_rows.append(
                {
                    "source_row": str(excel_row),
                    "sku": sku,
                    "supplier_id": sup_id,
                    "product_name": prod_name,
                    "standard_unit": clean_unit,
                    "standard_price": f"{clean_price:.2f}",
                    "standard_currency": clean_curr,
                    "stock_qty": str(clean_qty),
                }
            )

    if len(valid_rows) + len(review_rows) + len(rejected_rows) != parsed_count:
        raise RuntimeError("Product reconciliation mismatch!")

    clean_cols = ["source_row", "sku", "supplier_id", "product_name", "standard_unit", "standard_price", "standard_currency", "stock_qty"]
    _write_csv(output_dir / "products_erp_ready.csv", clean_cols, valid_rows)
    _write_csv(output_dir / "products_needs_review.csv", clean_cols + ["review_reasons"], review_rows)
    _write_csv(output_dir / "products_rejected.csv", ["source_row"] + EXPECTED_PRODUCT_HEADERS + ["rejection_reasons"], rejected_rows)
    _write_csv(
        output_dir / "product_validation_issues.csv",
        ["source_row", "supplier_id", "severity", "rule", "detail"],
        [{"source_row": str(i.source_row), "supplier_id": i.supplier_id, "severity": i.severity, "rule": i.rule, "detail": i.detail} for i in issues],
    )

    summary = {
        "raw_products_file": raw_products_path.name,
        "raw_products_sha256": compute_sha256(raw_products_path),
        "parsed_products": parsed_count,
        "erp_ready_count": len(valid_rows),
        "needs_review_count": len(review_rows),
        "rejected_count": len(rejected_rows),
        "total_product_issues": len(issues),
    }
    (output_dir / "product_validation_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
