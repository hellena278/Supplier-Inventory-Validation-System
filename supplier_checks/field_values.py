import re
from typing import Dict, List
import config
from supplier_checks.issues import ValidationIssue

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def check_field_values(records: List[Dict[str, str]]) -> List[ValidationIssue]:
    issues: List[ValidationIssue] = []
    for row in records:
        excel_row = int(row["_source_row"])
        sup_id = row.get("supplier_id", "").strip()

        email = row.get("contact_email", "").strip()
        if email.lower() not in config.EMPTY_PLACEHOLDERS and not EMAIL_REGEX.match(email):
            issues.append(ValidationIssue(excel_row, sup_id, "ERROR", "INVALID_EMAIL", f"Invalid email format: '{email}'."))

        terms = row.get("payment_terms_days", "").strip()
        if terms.lower() not in config.EMPTY_PLACEHOLDERS:
            try:
                days = int(terms)
                if not (config.MIN_PAYMENT_TERMS_DAYS <= days <= config.MAX_PAYMENT_TERMS_DAYS):
                    issues.append(
                        ValidationIssue(excel_row, sup_id, "ERROR", "INVALID_TERMS", f"Payment terms '{terms}' must be 1–180 days.")
                    )
            except ValueError:
                issues.append(
                    ValidationIssue(excel_row, sup_id, "ERROR", "INVALID_TERMS", f"Payment terms '{terms}' is not a valid number.")
                )

        status = row.get("status", "").strip()
        if status.lower() not in config.EMPTY_PLACEHOLDERS and status not in config.ALLOWED_STATUSES:
            issues.append(
                ValidationIssue(
                    excel_row, sup_id, "ERROR", "INVALID_STATUS", f"Status '{status}' must be one of {sorted(config.ALLOWED_STATUSES)}."
                )
            )
    return issues
