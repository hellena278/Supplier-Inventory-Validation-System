import csv
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from product_checks.validator import EXPECTED_PRODUCT_HEADERS, run_product_validation_pipeline
from supplier_checks.loader import EXPECTED_HEADERS
from supplier_checks.pipeline import run_validation_pipeline

# Load scripts/05_consolidate_erp_master.py dynamically
spec = importlib.util.spec_from_file_location(
    "consolidate_mod", ROOT_DIR / "scripts" / "05_consolidate_erp_master.py"
)
consolidate_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(consolidate_mod)


class TestErpConsolidationPhase3(unittest.TestCase):

    def _run_full_pipeline_fixture(self, tmp_dir: str):
        base = Path(tmp_dir)
        raw_sup = base / "suppliers_raw.csv"
        with raw_sup.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(EXPECTED_HEADERS)
            w.writerow(["SUP-0001", "Klang Precision Sdn Bhd", "ops@klang.my", "", "Malaysia", "Machining", "30", "Active", ""])
            w.writerow(["SUP-0009", "Pacific Steel Works Sdn Bhd", "a@psteel.my", "", "Malaysia", "Metals", "30", "Active", ""])
            w.writerow(["SUP-0010", "PACIFIC STEEL WORKS SDN. BHD.", "b@psteel.my", "", "Malaysia", "Metals", "30", "Active", ""])

        erp_cat = base / "erp_catalog.csv"
        with erp_cat.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["sku", "erp_price", "erp_currency"])
            w.writerow(["SKU-1001", "10.00", "MYR"])
            w.writerow(["SKU-1005", "18.00", "MYR"])

        raw_prod = base / "products_raw.csv"
        with raw_prod.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(EXPECTED_PRODUCT_HEADERS)
            w.writerow(["SKU-1001", "SUP-0001", "Steel Shaft", "pcs", "10.00", "MYR", "50"])
            w.writerow(["SKU-1005", "SUP-0001", "Epoxy Resin", "ltr", "25.00", "MYR", "20"])  # +38.9% price hike -> review

        proc_dir = base / "processed"
        final_dir = base / "final_erp"
        run_validation_pipeline(raw_path=raw_sup, output_dir=proc_dir)
        run_product_validation_pipeline(
            raw_products_path=raw_prod,
            valid_suppliers_path=proc_dir / "suppliers_valid.csv",
            erp_catalog_path=erp_cat,
            output_dir=proc_dir,
        )
        return proc_dir, final_dir

    def test_unapproved_review_items_are_safely_held_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc_dir, final_dir = self._run_full_pipeline_fixture(tmp)
            res = consolidate_mod.consolidate_erp_master(processed_dir=proc_dir, final_dir=final_dir)
            self.assertEqual(res["final_erp_suppliers"], 1)
            self.assertEqual(res["held_suppliers_pending_review"], 2)
            self.assertEqual(res["final_erp_inventory"], 1)
            self.assertEqual(res["held_products_pending_review"], 1)
            self.assertTrue((final_dir / "audit_report.md").exists())

    def test_human_approved_supplier_pair_promotes_to_final_erp(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc_dir, final_dir = self._run_full_pipeline_fixture(tmp)
            pairs_path = proc_dir / "potential_duplicate_names.csv"
            rows = list(csv.DictReader(pairs_path.open("r", encoding="utf-8")))
            rows[0]["review_decision"] = "APPROVE_FIRST"
            with pairs_path.open("w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                w.writeheader()
                w.writerows(rows)

            res = consolidate_mod.consolidate_erp_master(processed_dir=proc_dir, final_dir=final_dir)
            self.assertEqual(res["final_erp_suppliers"], 2)
            self.assertEqual(res["held_suppliers_pending_review"], 1)

            final_sups = list(csv.DictReader((final_dir / "final_erp_suppliers.csv").open("r", encoding="utf-8")))
            sources = {r["supplier_id"]: r["approval_source"] for r in final_sups}
            self.assertEqual(sources["SUP-0001"], "AUTO_VALIDATED")
            self.assertEqual(sources["SUP-0009"], "HUMAN_REVIEW_APPROVED")

    def test_human_approved_product_promotes_to_final_erp_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc_dir, final_dir = self._run_full_pipeline_fixture(tmp)
            rev_prod_path = proc_dir / "products_needs_review.csv"
            rows = list(csv.DictReader(rev_prod_path.open("r", encoding="utf-8")))
            rows[0]["review_decision"] = "APPROVE"
            with rev_prod_path.open("w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                w.writeheader()
                w.writerows(rows)

            res = consolidate_mod.consolidate_erp_master(processed_dir=proc_dir, final_dir=final_dir)
            self.assertEqual(res["final_erp_inventory"], 2)
            self.assertEqual(res["held_products_pending_review"], 0)


if __name__ == "__main__":
    unittest.main()
