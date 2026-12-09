import re
from typing import Dict, List
import config
from supplier_checks.issues import ValidationIssue

ASCII_ID_REGEX = re.compile(config.ID_PATTERN, re.ASCII)


def check_id_format(records: List[Dict[str, str]]) -> List[ValidationIssue]:
    issues: List[ValidationIssue] = []
    for row in records:
        excel_row = int(row["_source_row"])
        raw_id = row.get("supplier_id", "")
        stripped_id = raw_id.strip()
        if stripped_id.lower() in config.EMPTY_PLACEHOLDERS:
            continue  # Already caught by missing_fields

        if raw_id != stripped_id:
            issues.append(ValidationIssue(excel_row, stripped_id, "ERROR", "INVALID_ID", "Supplier ID has extra spaces."))
        elif not ASCII_ID_REGEX.match(stripped_id):
            issues.append(
                ValidationIssue(
                    excel_row, stripped_id, "ERROR", "INVALID_ID", "ID must be 'SUP-' followed by 4 standard ASCII digits (0-9)."
                )
            )
    return issues
