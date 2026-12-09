# Supplier & Inventory Data Onboarding Automation System

> **How does a single `"banana"` in a payment-terms column—or a silent `+36%` vendor price hike—slip past basic spreadsheet checks and corrupt an entire ERP database?**
>
> Most onboarding workflows fail at one of two extremes: either they blindly auto-correct risky business discrepancies, or they bury procurement teams in hundreds of manual Excel rows. This **3-Phase Master Data Quality & Governance Engine** solves both—locking raw vendor files with cryptographic SHA-256 fingerprints, safely standardising harmless formatting (`"pcs"` → `EA`, `"RM 12.50"` → `12.50 MYR`), and routing high-risk exceptions into human-in-the-loop review queues before SAP/Oracle import.

---

## End-to-End Algorithmic Workflow

```mermaid
flowchart TD
    %% Step 0: Raw Intake
    A([START: Raw Intake CSVs<br/>suppliers_raw.csv • products_raw.csv • erp_catalog.csv]) --> B{SHA-256 Hash<br/>& UTF-8 Valid?}
    B -- No / Tampered --> ERR0[/HALT: Audit or Encoding Error/]
    B -- Yes --> P1_STRUCT

    %% Phase 1: Supplier Gatekeeper
    subgraph PHASE1 [PHASE 1: SUPPLIER MASTER GATEKEEPER]
        P1_STRUCT{Exact 9 Columns<br/>& Non-Blank Row?}
        P1_STRUCT -- No --> P1_REJ[REJECTED: suppliers_rejected.csv]
        P1_STRUCT -- Yes --> P1_RULES{Valid ASCII ID SUP-XXXX,<br/>Required Fields, Email,<br/>Terms 1-180d & Status?}
        P1_RULES -- No --> P1_REJ
        P1_RULES -- Yes --> P1_DUPID{Duplicate<br/>Supplier ID?}
        P1_DUPID -- Conflict / 2nd+ Copy --> P1_REJ
        P1_DUPID -- Unique / 1st Copy --> P1_NAME{Fuzzy Name Match<br/>>= 0.90 Similarity?}
        P1_NAME -- Yes --> P1_REV[NEEDS REVIEW: suppliers_needs_review.csv]
        P1_NAME -- No --> P1_VAL([VALID: suppliers_valid.csv])
    end

    %% Phase 2: Product & Price Gatekeeper
    P1_VAL ==> P2_FK
    subgraph PHASE2 [PHASE 2: PRODUCT & INVENTORY GATEKEEPER]
        P2_FK{supplier_id in<br/>suppliers_valid.csv?}
        P2_FK -- No --> P2_REJ[REJECTED: products_rejected.csv]
        P2_FK -- Yes --> P2_CLEAN[Auto-Standardise:<br/>'pcs'->EA, 'RM 12.50'->12.50 MYR]
        P2_CLEAN --> P2_SANITY{Valid Unit, Price > 0,<br/>Currency & Stock >= 0?}
        P2_SANITY -- No --> P2_REJ
        P2_SANITY -- Yes --> P2_ERP{SKU in ERP Catalog<br/>& Price Variance <= 15%?}
        P2_ERP -- New SKU / >15% Diff --> P2_REV[NEEDS REVIEW: products_needs_review.csv]
        P2_ERP -- Match <= 15% --> P2_VAL([ERP READY: products_erp_ready.csv])
    end

    %% Phase 3: Consolidation & Audit
    P1_VAL --> P3_MERGE
    P2_VAL --> P3_MERGE
    P1_REV -. "If Manager = APPROVE" .-> P3_MERGE
    P2_REV -. "If Buyer = APPROVE" .-> P3_MERGE

    subgraph PHASE3 [PHASE 3: ERP CONSOLIDATION & AUDIT]
        P3_MERGE[Merge Auto-Validated +<br/>Human-Approved Records] --> P3_OUT([EXPORT FINAL ERP PACKAGE:<br/>final_erp_suppliers.csv<br/>final_erp_inventory.csv<br/>audit_report.md])
    end
```

---

## Why This Matters (Business Problem & Governance Design)

When onboarding regional suppliers and SKU catalogs, incoming CSV/Excel files routinely contain missing fields, malformed IDs, duplicate vendor profiles, inconsistent measurement units, and unapproved price changes.

Instead of mutating raw source files or relying on brittle manual inspection, this pipeline enforces **strict separation between safe automation and human governance**:

* **Tamper-Proof Audit Integrity:** Raw intake files (`data/raw/`) are locked read-only (`chmod`) and fingerprinted with **SHA-256 hashes**—halting execution immediately if a single character is altered.
* **Safe Auto-Standardisation Only:** Automatically normalises harmless formatting differences (`"pcs"`/`"pieces"` → `EA`, `"kgs"` → `KG`, `"RM 12.50"` → `12.50 MYR`) without guessing missing business values.
* **Human-in-the-Loop Exception Triage:** Flags near-duplicate company names (`>= 90%` similarity), brand-new SKUs, and `>15%` ERP price variances into structured review queues rather than silently merging or overwriting master records.
* **Zero-Data-Loss Reconciliation:** Enforces explicit `RuntimeError` row-count guards (surviving `python -O`) so every input record is accounted for across `VALID`, `NEEDS_REVIEW`, and `REJECTED` outputs.

---

## Architecture & 3-Phase Pipeline Overview

| Phase | Script / Module | Core Responsibility | Key Outputs |
| :--- | :--- | :--- | :--- |
| **Phase 1: Supplier Gatekeeper** | `scripts/01_generate_synthetic_data.py`<br>`scripts/02_run_validation.py`<br>`supplier_checks/` | Validates UTF-8 structure & column counts, enforces ASCII `SUP-[0-9]{4}` IDs, checks business-sense rules (email, payment terms `1–180` days, allowed statuses), deduplicates exact copies, and flags `>= 90%` similar company names. | `suppliers_valid.csv`<br>`suppliers_needs_review.csv`<br>`suppliers_rejected.csv`<br>`potential_duplicate_names.csv`<br>`validation_summary.json` |
| **Phase 2: Product & Price Gatekeeper** | `scripts/03_generate_product_data.py`<br>`scripts/04_run_product_validation.py`<br>`product_checks/` | Enforces foreign-key approval against Phase 1 `suppliers_valid.csv`, auto-standardises units & currencies, blocks negative stock/prices, and flags `>15%` price variances or new SKUs against `erp_catalog.csv`. | `products_erp_ready.csv`<br>`products_needs_review.csv`<br>`products_rejected.csv`<br>`product_validation_summary.json` |
| **Phase 3: ERP Consolidation & Audit** | `scripts/05_consolidate_erp_master.py` | Promotes human-approved review decisions (`APPROVE` / `APPROVE_FIRST` / `KEEP_BOTH`), holds unapproved exceptions safely back, and compiles final SAP/Oracle-ready master tables plus a timestamped governance report. | `data/final_erp/final_erp_suppliers.csv`<br>`data/final_erp/final_erp_inventory.csv`<br>`data/final_erp/audit_report.md` |
| **Automated QA Suite** | `tests/` (`21` unit & integration tests) | Verifies comma-shift protection, non-ASCII digit rejection, encoding checks, currency inference, human-review promotion, and `-O` flag reconciliation in `<0.1s`. | `Ran 21 tests ... OK` |

---

## Quick Start

```bash
# 1. Generate read-only sample supplier data & run Phase 1 validation
python3 scripts/01_generate_synthetic_data.py
python3 scripts/02_run_validation.py

# 2. Generate sample ERP catalog + incoming product sheet & run Phase 2 validation
python3 scripts/03_generate_product_data.py
python3 scripts/04_run_product_validation.py

# 3. Consolidate approved records into final ERP import files & audit report
python3 scripts/05_consolidate_erp_master.py

# 4. Run all 21 automated unit & integration tests
python3 -m unittest discover -s tests -t . -v
```

---

## How to Use (Standard Run & Human-in-the-Loop Approval)

### 1. Run the Automated Pipeline
Drop incoming vendor and catalog files into `data/raw/` (or use scripts `01` & `03` to generate sample data) and run:
```bash
python3 scripts/02_run_validation.py          # Phase 1: Validate & triage suppliers
python3 scripts/04_run_product_validation.py  # Phase 2: Standardise units/currency & flag price risks
python3 scripts/05_consolidate_erp_master.py  # Phase 3: Build final ERP import files & audit report
```

### 2. Review & Approve Flagged Exceptions (Optional Human Sign-Off)
Only **two files** inside `data/processed/` ever require human governance:
1. **`data/processed/potential_duplicate_names.csv`** *(Duplicate Company Name Check)*:
   - Open the file and enter **`APPROVE_FIRST`** (merge duplicate) or **`KEEP_BOTH`** (keep separate vendors) in the `review_decision` column.
2. **`data/processed/products_needs_review.csv`** *(>15% Price Variance or New SKU Check)*:
   - Add a `review_decision` column and enter **`APPROVE`** on items signed off by a procurement buyer.

### 3. Re-Run Consolidation
Run `python3 scripts/05_consolidate_erp_master.py` again—approved rows are automatically promoted into `data/final_erp/final_erp_suppliers.csv` and `final_erp_inventory.csv` tagged as `HUMAN_REVIEW_APPROVED`.


## Project Structure

```text
├── config.py                         # Centralised rule book (thresholds, unit maps, allowed statuses)
├── supplier_checks/                  # Phase 1 modular validation package
│   ├── loader.py                     # Strict UTF-8 reader & comma-shift structural firewall
│   ├── missing_fields.py             # Required vs. optional completeness & placeholder checks
│   ├── id_format.py                  # Strict ASCII SUP-XXXX primary-key validation
│   ├── field_values.py               # Email syntax, payment-term bounds & status checks
│   ├── duplicates.py                 # Exact/conflict ID deduplication & fuzzy name matching
│   ├── issues.py                     # Standardised ValidationIssue audit dataclass
│   └── pipeline.py                   # 3-pile triage orchestrator & SHA-256 summary writer
├── product_checks/                   # Phase 2 product & pricing gatekeeper
│   └── validator.py                  # Vendor foreign-key check, unit/currency cleaner & ERP price check
├── scripts/                          # Runnable CLI entry points (01 through 05)
├── tests/                            # 21 automated unit & integration tests across all 3 phases
└── data/
    ├── raw/                          # Read-only source files + .sha256 fingerprints
    ├── processed/                    # Triaged VALID, NEEDS_REVIEW, REJECTED & issue logs
    └── final_erp/                    # Final ERP upload CSVs + Executive Markdown Audit Report
```
