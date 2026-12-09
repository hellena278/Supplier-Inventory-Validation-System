from collections import defaultdict
from difflib import SequenceMatcher
import re
from typing import Dict, List, Set, Tuple
import config
from supplier_checks.issues import ValidationIssue


def _normalize_name(name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", "", name.lower())
    cleaned = re.sub(r"\b(sdn|bhd|ltd|co|corp|inc|pte|llc)\b", "", cleaned)
    return " ".join(cleaned.split())


def check_duplicate_ids(records: List[Dict[str, str]]) -> List[ValidationIssue]:
    issues: List[ValidationIssue] = []
    by_id: Dict[str, List[Dict[str, str]]] = defaultdict(list)

    for row in records:
        sid = row.get("supplier_id", "").strip().upper()
        if sid and sid.lower() not in config.EMPTY_PLACEHOLDERS:
            by_id[sid].append(row)

    for sid, group in by_id.items():
        if len(group) < 2:
            continue
        signatures = {
            tuple((k, v.strip()) for k, v in r.items() if k != "_source_row") for r in group
        }
        if len(signatures) == 1:
            # Exact copies: keep first row, reject repeats
            for dup in group[1:]:
                issues.append(
                    ValidationIssue(int(dup["_source_row"]), sid, "ERROR", "DUPLICATE_ID_EXACT", "Exact duplicate of an earlier row.")
                )
        else:
            # Conflicting data under same ID: reject ALL rows for human resolution
            for conflict in group:
                issues.append(
                    ValidationIssue(
                        int(conflict["_source_row"]), sid, "ERROR", "DUPLICATE_ID_CONFLICT", f"Conflicting details found for ID {sid}."
                    )
                )
    return issues


def check_duplicate_names(
    records: List[Dict[str, str]], rejected_rows: Set[int]
) -> Tuple[List[ValidationIssue], List[Dict[str, str]]]:
    issues: List[ValidationIssue] = []
    pairs: List[Dict[str, str]] = []

    # Exclude already-rejected records so human reviewers don't waste time on broken rows
    usable = [r for r in records if int(r["_source_row"]) not in rejected_rows]

    for i in range(len(usable)):
        for j in range(i + 1, len(usable)):
            r1, r2 = usable[i], usable[j]
            n1 = _normalize_name(r1.get("supplier_name", ""))
            n2 = _normalize_name(r2.get("supplier_name", ""))
            if not n1 or not n2:
                continue
            score = SequenceMatcher(None, n1, n2).ratio()
            if score >= config.NAME_SIMILARITY_THRESHOLD:
                conf = "HIGH" if score >= 0.95 else "MEDIUM"
                for r in (r1, r2):
                    issues.append(
                        ValidationIssue(
                            int(r["_source_row"]),
                            r.get("supplier_id", "").strip(),
                            "WARNING",
                            "POTENTIAL_DUPLICATE_NAME",
                            f"Name resembles '{r2['supplier_name'] if r is r1 else r1['supplier_name']}' ({score:.2f}).",
                        )
                    )
                pairs.append(
                    {
                        "confidence": conf,
                        "similarity_score": f"{score:.2f}",
                        "row_1": r1["_source_row"],
                        "id_1": r1["supplier_id"].strip(),
                        "name_1": r1["supplier_name"].strip(),
                        "country_1": r1["country"].strip(),
                        "row_2": r2["_source_row"],
                        "id_2": r2["supplier_id"].strip(),
                        "name_2": r2["supplier_name"].strip(),
                        "country_2": r2["country"].strip(),
                        "review_decision": "",
                        "reviewer_notes": "",
                    }
                )
    return issues, pairs
