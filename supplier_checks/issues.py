from dataclasses import dataclass


@dataclass(frozen=True)
class ValidationIssue:
    source_row: int
    supplier_id: str
    severity: str       # "ERROR" (Rejected) or "WARNING" (Needs Review)
    rule: str
    detail: str
