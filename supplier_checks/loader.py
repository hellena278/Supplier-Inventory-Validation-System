import csv
from pathlib import Path
from typing import Dict, List, Tuple
from supplier_checks.issues import ValidationIssue

EXPECTED_HEADERS = [
    "supplier_id",
    "supplier_name",
    "contact_email",
    "phone",
    "country",
    "category",
    "payment_terms_days",
    "status",
    "onboarded_date",
]


def load_raw_suppliers(file_path: Path) -> Tuple[List[Dict[str, str]], List[ValidationIssue]]:
    """Reads raw CSV safely as strings without modifying values, catching structural row errors."""
    records: List[Dict[str, str]] = []
    structural_issues: List[ValidationIssue] = []

    try:
        raw_text = file_path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"File encoding error (must be valid UTF-8): {exc}") from exc

    lines = raw_text.splitlines()
    if not lines:
        return records, structural_issues

    reader = csv.reader(lines)
    header = next(reader, None)
    if header != EXPECTED_HEADERS:
        raise ValueError(f"Header mismatch. Expected {EXPECTED_HEADERS}, got {header}")

    for excel_row, row in enumerate(reader, start=2):
        # Catch blank lines clearly while keeping Excel row numbering accurate
        if not row or all(cell.strip() == "" for cell in row):
            structural_issues.append(
                ValidationIssue(excel_row, "", "ERROR", "BLANK_ROW", "Blank line in CSV file.")
            )
            continue

        # Catch extra or missing commas so columns never silently shift left
        if len(row) != len(EXPECTED_HEADERS):
            structural_issues.append(
                ValidationIssue(
                    excel_row,
                    row[0].strip() if row else "",
                    "ERROR",
                    "MALFORMED_ROW",
                    f"Expected {len(EXPECTED_HEADERS)} columns, found {len(row)} (check extra/missing commas).",
                )
            )
            continue

        record = dict(zip(EXPECTED_HEADERS, row))
        record["_source_row"] = str(excel_row)
        records.append(record)

    return records, structural_issues
