import csv
import hashlib
import json
from pathlib import Path
from typing import Dict, List

import config
from supplier_checks.duplicates import check_duplicate_ids, check_duplicate_names
from supplier_checks.field_values import check_field_values
from supplier_checks.id_format import check_id_format
from supplier_checks.issues import ValidationIssue
from supplier_checks.loader import EXPECTED_HEADERS, load_raw_suppliers
from supplier_checks.missing_fields import check_missing_fields


def compute_sha256(file_path: Path) -> str:
    """Computes a cryptographic SHA-256 fingerprint of the raw file."""
    return hashlib.sha256(file_path.read_bytes()).hexdigest()


def _write_csv(file_path: Path, fieldnames: List[str], rows: List[Dict[str, str]]) -> None:
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with file_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def run_validation_pipeline(
    raw_path: Path = config.RAW_DATA_PATH,
    output_dir: Path = config.PROCESSED_DIR,
) -> Dict[str, object]:
    """Runs all quality checks, sorts records into 3 piles, and writes audit reports."""
    records, structural_issues = load_raw_suppliers(raw_path)

    # 1. Run hard error checks
    error_issues: List[ValidationIssue] = list(structural_issues)
    error_issues.extend(check_missing_fields(records))
    error_issues.extend(check_id_format(records))
    error_issues.extend(check_field_values(records))
    error_issues.extend(check_duplicate_ids(records))

    rejected_rows = {issue.source_row for issue in error_issues if issue.severity == "ERROR"}

    # 2. Run fuzzy duplicate-name warning check ONLY on non-rejected rows
    warning_issues, duplicate_pairs = check_duplicate_names(records, rejected_rows)
    review_rows = {issue.source_row for issue in warning_issues}

    all_issues = sorted(
        error_issues + warning_issues,
        key=lambda x: (x.source_row, 0 if x.severity == "ERROR" else 1, x.rule),
    )

    # 3. Sort parsed records into 3 mutually exclusive piles
    valid_records: List[Dict[str, str]] = []
    review_records: List[Dict[str, str]] = []
    rejected_records: List[Dict[str, str]] = []

    reasons_by_row: Dict[int, List[str]] = {}
    for issue in all_issues:
        reasons_by_row.setdefault(issue.source_row, []).append(f"[{issue.rule}] {issue.detail}")

    for row in records:
        src_row = int(row["_source_row"])
        clean_row = {"source_row": str(src_row), **{k: row[k] for k in EXPECTED_HEADERS}}

        if src_row in rejected_rows:
            clean_row["rejection_reasons"] = " | ".join(reasons_by_row.get(src_row, []))
            rejected_records.append(clean_row)
        elif src_row in review_rows:
            clean_row["review_reasons"] = " | ".join(reasons_by_row.get(src_row, []))
            review_records.append(clean_row)
        else:
            valid_records.append(clean_row)

    # 4. Explicit reconciliation guard (survives python -O unlike assert)
    total_sorted = len(valid_records) + len(review_records) + len(rejected_records)
    if total_sorted != len(records):
        raise RuntimeError(
            f"Reconciliation mismatch: parsed {len(records)} rows, but sorted {total_sorted}."
        )

    # 5. Write output CSVs & JSON summary
    base_cols = ["source_row"] + EXPECTED_HEADERS
    _write_csv(output_dir / "suppliers_valid.csv", base_cols, valid_records)
    _write_csv(output_dir / "suppliers_needs_review.csv", base_cols + ["review_reasons"], review_records)
    _write_csv(output_dir / "suppliers_rejected.csv", base_cols + ["rejection_reasons"], rejected_records)

    issue_rows = [
        {
            "source_row": str(i.source_row),
            "supplier_id": i.supplier_id,
            "severity": i.severity,
            "rule": i.rule,
            "detail": i.detail,
        }
        for i in all_issues
    ]
    _write_csv(
        output_dir / "validation_issues.csv",
        ["source_row", "supplier_id", "severity", "rule", "detail"],
        issue_rows,
    )

    pair_cols = [
        "confidence", "similarity_score",
        "row_1", "id_1", "name_1", "country_1",
        "row_2", "id_2", "name_2", "country_2",
        "review_decision", "reviewer_notes",
    ]
    _write_csv(output_dir / "potential_duplicate_names.csv", pair_cols, duplicate_pairs)

    summary = {
        "raw_file": str(raw_path.name),
        "raw_sha256": compute_sha256(raw_path),
        "parsed_records": len(records),
        "structural_row_errors": len(structural_issues),
        "valid_count": len(valid_records),
        "needs_review_count": len(review_records),
        "rejected_count": len(rejected_records),
        "total_issues": len(all_issues),
        "duplicate_name_pairs": len(duplicate_pairs),
    }
    (output_dir / "validation_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    return summary
