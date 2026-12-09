import csv
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from supplier_checks.duplicates import check_duplicate_ids, check_duplicate_names
from supplier_checks.field_values import check_field_values
from supplier_checks.id_format import check_id_format
from supplier_checks.loader import EXPECTED_HEADERS, load_raw_suppliers
from supplier_checks.missing_fields import check_missing_fields
from supplier_checks.pipeline import run_validation_pipeline


def _make_row(row_num: int, **overrides) -> dict:
    base = {
        "supplier_id": "SUP-0001",
        "supplier_name": "Klang Valley Precision Sdn Bhd",
        "contact_email": "ops@kvprecision.com.my",
        "phone": "+603-5510-2211",
        "country": "Malaysia",
        "category": "Machining",
        "payment_terms_days": "30",
        "status": "Active",
        "onboarded_date": "2025-01-10",
        "_source_row": str(row_num),
    }
    base.update(overrides)
    return base


class TestSupplierValidationEngine(unittest.TestCase):

    def test_extra_comma_row_rejected_as_malformed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "raw.csv"
            p.write_text(
                ",".join(EXPECTED_HEADERS) + "\n"
                + "SUP-0001,Acme,Corp,a@b.com,123,Malaysia,Parts,30,Active,2025-01-01\n",
                encoding="utf-8",
            )
            records, issues = load_raw_suppliers(p)
            self.assertEqual(len(records), 0)
            self.assertEqual(len(issues), 1)
            self.assertEqual(issues[0].rule, "MALFORMED_ROW")

    def test_short_row_not_silently_padded(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "raw.csv"
            p.write_text(
                ",".join(EXPECTED_HEADERS) + "\n"
                + "SUP-0001,Acme Corp,a@b.com\n",
                encoding="utf-8",
            )
            records, issues = load_raw_suppliers(p)
            self.assertEqual(len(records), 0)
            self.assertEqual(issues[0].rule, "MALFORMED_ROW")

    def test_blank_line_reported_and_excel_row_numbers_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "raw.csv"
            p.write_text(
                ",".join(EXPECTED_HEADERS) + "\n"
                + "\n"
                + "SUP-0002,Penang Semi Bhd,sales@penangsemi.my,,Malaysia,Electronics,30,Active,2025-01-10\n",
                encoding="utf-8",
            )
            records, issues = load_raw_suppliers(p)
            self.assertEqual(issues[0].rule, "BLANK_ROW")
            self.assertEqual(issues[0].source_row, 2)
            self.assertEqual(records[0]["_source_row"], "3")

    def test_non_utf8_encoding_raises_clear_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad_encoding.csv"
            p.write_bytes(b"supplier_id,supplier_name\nSUP-0001,Caf\xe9 Supplies\n")
            with self.assertRaises(ValueError):
                load_raw_suppliers(p)

    def test_header_case_mismatch_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad_header.csv"
            bad_headers = ["Supplier_ID"] + EXPECTED_HEADERS[1:]
            p.write_text(",".join(bad_headers) + "\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_raw_suppliers(p)

    def test_empty_file_header_only_runs_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "empty.csv"
            out = Path(tmp) / "processed"
            raw.write_text(",".join(EXPECTED_HEADERS) + "\n", encoding="utf-8")
            summary = run_validation_pipeline(raw_path=raw, output_dir=out)
            self.assertEqual(summary["parsed_records"], 0)
            self.assertEqual(summary["valid_count"], 0)

    def test_non_ascii_digits_rejected_in_supplier_id(self):
        rows = [
            _make_row(2, supplier_id="SUP-٠٠٠١"),
            _make_row(3, supplier_id="SUP-000１"),
            _make_row(4, supplier_id="SUP-000²"),
            _make_row(5, supplier_id=" SUP-0005 "),
        ]
        issues = check_id_format(rows)
        self.assertEqual(len(issues), 4)
        self.assertTrue(all(i.rule == "INVALID_ID" for i in issues))

    def test_field_value_sense_checks(self):
        rows = [
            _make_row(2, payment_terms_days="banana"),
            _make_row(3, payment_terms_days="-30"),
            _make_row(4, payment_terms_days="0"),
            _make_row(5, status="Dead"),
            _make_row(6, contact_email="not-an-email"),
        ]
        issues = check_field_values(rows)
        rules = [i.rule for i in issues]
        self.assertEqual(rules, ["INVALID_TERMS", "INVALID_TERMS", "INVALID_TERMS", "INVALID_STATUS", "INVALID_EMAIL"])

    def test_missing_fields_catches_placeholders_and_allows_optional(self):
        rows = [
            _make_row(2, phone="", onboarded_date=""),        # Optional fields -> 0 issues
            _make_row(3, country="N/A", category="  "),       # Required fields -> 2 issues
        ]
        issues = check_missing_fields(rows)
        self.assertEqual(len(issues), 2)

    def test_duplicate_ids_exact_vs_conflict(self):
        rows = [
            _make_row(2, supplier_id="SUP-0010"),
            _make_row(3, supplier_id="SUP-0010"),  # Exact duplicate -> only row 3 rejected
            _make_row(4, supplier_id="SUP-0020", supplier_name="Company A"),
            _make_row(5, supplier_id="SUP-0020", supplier_name="Company B"),  # Conflict -> both 4 & 5 rejected
        ]
        issues = check_duplicate_ids(rows)
        rejected_rows = sorted(i.source_row for i in issues)
        self.assertEqual(rejected_rows, [3, 4, 5])

    def test_rejected_records_excluded_from_duplicate_name_review(self):
        rows = [
            _make_row(2, supplier_id="SUP-0030", supplier_name="Pacific Steel Works Sdn Bhd"),
            _make_row(3, supplier_id="SUP-0031", supplier_name="PACIFIC STEEL WORKS SDN. BHD.", contact_email=""),
        ]
        # Row 3 is already rejected (missing email), so it should NOT clutter human name review
        issues, pairs = check_duplicate_names(rows, rejected_rows={3})
        self.assertEqual(len(issues), 0)
        self.assertEqual(len(pairs), 0)

    def test_end_to_end_pipeline_under_python_optimize_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw.csv"
            out = Path(tmp) / "out"
            with raw.open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(EXPECTED_HEADERS)
                w.writerow(["SUP-0001", "Alpha Sdn Bhd", "a@alpha.my", "", "Malaysia", "Parts", "30", "Active", ""])
                w.writerow(["SUP-0002", "Alpha Sdn. Bhd.", "b@alpha.my", "", "Malaysia", "Parts", "30", "Active", ""])
                w.writerow(["SUP-0003", "Broken Co", "bad-email", "", "Malaysia", "Parts", "banana", "Dead", ""])

            cmd = [
                sys.executable, "-O", "-c",
                f"from pathlib import Path; from supplier_checks.pipeline import run_validation_pipeline; "
                f"s = run_validation_pipeline(Path(r'{raw}'), Path(r'{out}')); "
                f"assert s['valid_count'] + s['needs_review_count'] + s['rejected_count'] == 3"
            ]
            res = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, msg=res.stderr)


if __name__ == "__main__":
    unittest.main()
