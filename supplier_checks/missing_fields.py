from typing import Dict, List
import config
from supplier_checks.issues import ValidationIssue


def check_missing_fields(records: List[Dict[str, str]]) -> List[ValidationIssue]:
    issues: List[ValidationIssue] = []
    for row in records:
        excel_row = int(row["_source_row"])
        sup_id = row.get("supplier_id", "").strip()
        for field in config.REQUIRED_FIELDS:
            val = row.get(field, "").strip().lower()
            if val in config.EMPTY_PLACEHOLDERS:
                issues.append(
                    ValidationIssue(
                        excel_row, sup_id, "ERROR", "MISSING_FIELD", f"Required field '{field}' is blank or placeholder."
                    )
                )
    return issues
