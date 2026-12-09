import csv
import os
import stat
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import config
from supplier_checks.loader import EXPECTED_HEADERS
from supplier_checks.pipeline import compute_sha256


def generate_synthetic_suppliers() -> None:
    raw_path = config.RAW_DATA_PATH
    if raw_path.exists():
        raise FileExistsError(
            f"Refusing to overwrite existing raw audit file: {raw_path}."
        )

    raw_path.parent.mkdir(parents=True, exist_ok=True)

    rows = [
        ["SUP-0001", "Klang Valley Precision Sdn Bhd", "procurement@kvprecision.com.my", "+603-5510-2211", "Malaysia", "Machining", "30", "Active", "2025-01-10"],
        ["SUP-0002", "Penang Semiconductor Packaging Bhd", "sales@penangsemi.com.my", "+604-642-8890", "Malaysia", "Electronics", "45", "Active", "2025-01-12"],
        ["SUP-0003", "Johor Industrial Fasteners Sdn Bhd", "orders@jifasteners.my", "+607-355-1900", "Malaysia", "Hardware", "30", "Active", "2025-01-15"],
        ["SUP-0004", "Selangor Polymer & Resins Sdn Bhd", "info@selangorpolymer.com.my", "+603-7804-4410", "Malaysia", "Chemicals", "60", "Active", "2025-01-18"],
        ["SUP-0005", "Straits Logistics & Cold Chain Pte Ltd", "ops@straitslogistics.sg", "+65-6789-3320", "Singapore", "Logistics", "30", "Active", "2025-01-20"],
        ["SUP-0006", "East Coast Marine Engineering Sdn Bhd", "admin@ecmarine.com.my", "+609-858-7712", "Malaysia", "Fabrication", "45", "Pending", "2025-02-01"],
        ["SUP-0007", "Chonburi Auto Stampings Co Ltd", "export@chonburistamp.co.th", "+66-38-214-900", "Thailand", "Automotive", "60", "Active", "2025-02-04"],
        ["SUP-0008", "Batam Circuit Assemblies PT", "sales@batamcircuit.co.id", "+62-778-451-200", "Indonesia", "Electronics", "30", "Active", "2025-02-07"],
        ["SUP-0009", "Pacific Steel Works Sdn Bhd", "quotes@pacificsteel.com.my", "+603-3341-9900", "Malaysia", "Raw Metals", "30", "Active", "2025-02-10"],
        ["SUP-0010", "PACIFIC STEEL WORKS SDN. BHD.", "billing@pacificsteel.com.my", "+603-3341-9905", "Malaysia", "Raw Metals", "45", "Active", "2025-02-11"],
        ["SUP-0011", "Borneo Timber & Packaging Sdn Bhd", "sales@borneotimber.my", "+6082-441-120", "Malaysia", "Packaging", "30", "Active", "2025-02-14"],
        ["SUP-0012", "Borneo Timber and Packaging Sdn Bhd", "info@borneotimber.my", "+6082-441-125", "Malaysia", "Packaging", "30", "Pending", "2025-02-15"],
        ["SUP-0013", "Apex Rubber Seals Sdn Bhd", "", "+603-6157-8821", "Malaysia", "Seals", "30", "Active", "2025-02-18"],
        ["SUP-0014", "Melaka Copper Tubes Sdn Bhd", "sales@melakacopper.my", "", "N/A", "Raw Metals", "30", "Active", "2025-02-19"],
        ["SUP0015", "Ipoh Ceramic Insulators Sdn Bhd", "sales@ipohceramic.my", "+605-548-9012", "Malaysia", "Ceramics", "30", "Active", "2025-02-20"],
        ["SUP-0016", "Perak Valve & Pump Works", "not-an-email", "+605-241-3344", "Malaysia", "Hardware", "banana", "Dead", "2025-02-21"],
        ["SUP-0001", "Klang Valley Precision Sdn Bhd", "procurement@kvprecision.com.my", "+603-5510-2211", "Malaysia", "Machining", "30", "Active", "2025-01-10"],
        ["SUP-0002", "Penang Semiconductor (Branch 2)", "branch2@penangsemi.com.my", "+604-642-8899", "Malaysia", "Electronics", "30", "Active", "2025-02-22"],
    ]

    with raw_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(EXPECTED_HEADERS)
        writer.writerows(rows)

    os.chmod(raw_path, stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
    fp_path = raw_path.parent / "suppliers_raw.sha256"
    fp_path.write_text(compute_sha256(raw_path), encoding="utf-8")
    print(f"✓ Created {len(rows)} records at {raw_path}")


if __name__ == "__main__":
    generate_synthetic_suppliers()
