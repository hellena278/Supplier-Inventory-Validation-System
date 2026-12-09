import csv
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from product_checks.validator import EXPECTED_PRODUCT_HEADERS, run_product_validation_pipeline


class TestProductValidationEngine(unittest.TestCase):

    def _setup_files(self, tmp_dir: str, valid_sup_ids, erp_rows, product_rows):
        base = Path(tmp_dir)
        valid_sup = base / "suppliers_valid.csv"
        with valid_sup.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["source_row", "supplier_id", "supplier_name"])
            for idx, sid in enumerate(valid_sup_ids, start=2):
                w.writerow([idx, sid, f"Supplier {sid}"])

        erp_path = base / "erp_catalog.csv"
        with erp_path.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["sku", "erp_price", "erp_currency"])
            w.writerows(erp_rows)

        prod_path = base / "products_raw.csv"
        with prod_path.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(EXPECTED_PRODUCT_HEADERS)
            w.writerows(product_rows)

        return prod_path, valid_sup, erp_path, base / "processed"

    def test_safe_unit_and_currency_auto_standardisation(self):
        with tempfile.TemporaryDirectory() as tmp:
            prod, sup, erp, out = self._setup_files(
                tmp,
                valid_sup_ids=["SUP-0001"],
                erp_rows=[["SKU-1001", "12.50", "MYR"]],
                product_rows=[["SKU-1001", "SUP-0001", "Steel Shaft", "pcs", "RM 12.50", "", "100"]],
            )
            summary = run_product_validation_pipeline(prod, sup, erp, out)
            self.assertEqual(summary["erp_ready_count"], 1)

            with (out / "products_erp_ready.csv").open("r", encoding="utf-8") as f:
                row = next(csv.DictReader(f))
            self.assertEqual(row["standard_unit"], "EA")
            self.assertEqual(row["standard_price"], "12.50")
            self.assertEqual(row["standard_currency"], "MYR")

    def test_unapproved_supplier_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            prod, sup, erp, out = self._setup_files(
                tmp,
                valid_sup_ids=["SUP-0001"],
                erp_rows=[["SKU-1001", "12.50", "MYR"]],
                product_rows=[["SKU-1001", "SUP-0016", "Valve Kit", "ea", "12.50", "MYR", "50"]],
            )
            summary = run_product_validation_pipeline(prod, sup, erp, out)
            self.assertEqual(summary["rejected_count"], 1)

    def test_price_variance_above_15_percent_flagged_for_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            prod, sup, erp, out = self._setup_files(
                tmp,
                valid_sup_ids=["SUP-0001"],
                erp_rows=[["SKU-1001", "100.00", "MYR"]],
                product_rows=[["SKU-1001", "SUP-0001", "Industrial Pump", "ea", "125.00", "MYR", "10"]],
            )
            summary = run_product_validation_pipeline(prod, sup, erp, out)
            self.assertEqual(summary["needs_review_count"], 1)

    def test_new_sku_not_in_erp_flagged_for_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            prod, sup, erp, out = self._setup_files(
                tmp,
                valid_sup_ids=["SUP-0001"],
                erp_rows=[],
                product_rows=[["SKU-9999", "SUP-0001", "New Brass Valve", "ea", "50.00", "MYR", "20"]],
            )
            summary = run_product_validation_pipeline(prod, sup, erp, out)
            self.assertEqual(summary["needs_review_count"], 1)

    def test_invalid_unit_negative_price_and_negative_stock_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            prod, sup, erp, out = self._setup_files(
                tmp,
                valid_sup_ids=["SUP-0001"],
                erp_rows=[["SKU-1001", "10.00", "MYR"]],
                product_rows=[
                    ["SKU-1001", "SUP-0001", "Bad Unit Item", "buckets", "10.00", "MYR", "10"],
                    ["SKU-1001", "SUP-0001", "Bad Price Item", "ea", "-5.00", "MYR", "10"],
                    ["SKU-1001", "SUP-0001", "Bad Stock Item", "ea", "10.00", "MYR", "-2"],
                ],
            )
            summary = run_product_validation_pipeline(prod, sup, erp, out)
            self.assertEqual(summary["rejected_count"], 3)

    def test_currency_conflict_with_erp_flagged_for_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            prod, sup, erp, out = self._setup_files(
                tmp,
                valid_sup_ids=["SUP-0001"],
                erp_rows=[["SKU-1001", "45.00", "USD"]],
                product_rows=[["SKU-1001", "SUP-0001", "Insulated Liner", "ea", "45.00", "MYR", "30"]],
            )
            summary = run_product_validation_pipeline(prod, sup, erp, out)
            self.assertEqual(summary["needs_review_count"], 1)


if __name__ == "__main__":
    unittest.main()
