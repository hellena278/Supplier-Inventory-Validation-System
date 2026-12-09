# Supplier & Inventory Data Onboarding Automation System

# Supplier & Inventory Data Onboarding Automation System

[![Automated QA Tests](https://github.com)](https://github.com)

> **What happens when a supplier types `"banana"` for payment terms—or quietly raises prices by `+36%`—inside a messy Excel upload?**
>
> Most teams either clean files blindly (letting costly errors slip into SAP/Oracle) or spend hours checking rows manually. This **3-Phase Python Validation Gatekeeper** stops both: it auto-fixes harmless formatting (`"pcs"` → `EA`, `"RM 12.50"` → `12.50 MYR`), blocks broken rows with a tamper-proof audit lock, and flags risky price jumps or duplicate vendors for human approval before ERP import.

---
## Sample Pipeline Output (Live Audit Snapshot)

Below is an actual reconciliation snapshot generated from a sample run (`data/final_erp/audit_report.md`):

### 1. Phase 1 & Phase 2 Reconciliation Summary

| Pipeline Stage | Total Parsed | Auto-Approved (`ERP Ready`) | Held for Human Review | Rejected (`Hard Errors`) |
| :--- | :---: | :---: | :---: | :---: |
| **Phase 1: Supplier Onboarding** | 18 | 7 | 4 *(2 similar name pairs)* | 7 |
| **Phase 2: Product & Pricing** | 9 | 4 | 2 *(+36.1% price hike & new SKU)* | 3 |

### 2. Real Exceptions Caught Automatically
* **Blocked Unapproved Vendor (`[UNAPPROVED_SUPPLIER]`):** Rejected `SKU-1001` submitted by `SUP-0016` because `SUP-0016` failed Phase 1 onboarding (`payment_terms_days = "banana"`).
* **Safe Auto-Standardisation (`products_erp_ready.csv`):** Converted `"pieces"` + `"RM 12.50"` → **`EA`** + **`12.50 MYR`**, and `"pcs"` + `"$45.00"` → **`EA`** + **`45.00 USD`**.
* **Price Spike & New SKU Triage (`products_needs_review.csv`):** Flagged `SKU-1005` (`24.50 MYR` vs. ERP master `18.00 MYR`, **`+36.1%` variance > 15%**) and unfamiliar `SKU-9999` for procurement buyer sign-off.
* **Duplicate Company Name Governance (`potential_duplicate_names.csv`):** Quarantined `Pacific Steel Works Sdn Bhd` (`SUP-0009`) vs. `PACIFIC STEEL WORKS SDN. BHD.` (`SUP-0010`) (`1.00` similarity) for human approval instead of silently merging records.

*(Full generated audit logs and ERP-ready CSVs are available in [`data/final_erp/audit_report.md`](data/final_erp/audit_report.md).)*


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

