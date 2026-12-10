"""Compare the North New Building Materials 2025 official report against the live API."""

import argparse
import hashlib
import json
from decimal import Decimal
from pathlib import Path
from urllib.request import urlopen

D = Decimal
PDF = "https://static.cninfo.com.cn/finalpage/2026-03-26/1225031937.PDF"
# Consolidated statements and section 2, PDF pages listed in the accompanying report.
OFFICIAL = {
    ("income", "2025-12-31", "revenue"): D("25280261918.22"),
    ("income", "2024-12-31", "revenue"): D("25821124419.48"),
    ("income", "2025-12-31", "cost"): D("17995772075.36"),
    ("income", "2025-12-31", "net_income"): D("2998657111.67"),
    ("income", "2025-12-31", "parent_net_income"): D("2906380291.66"),
    ("income", "2025-12-31", "adjusted_parent_profit"): D("2780278381.68"),
    ("income", "2024-12-31", "adjusted_parent_profit"): D("3558011644.29"),
    ("cashflow", "2025-12-31", "operating_cash"): D("4203945682.37"),
    ("cashflow", "2025-12-31", "capex"): D("1192476186.32"),
    ("balance", "2025-12-31", "assets"): D("36088073943.54"),
    ("balance", "2024-12-31", "assets"): D("35139481982.58"),
    ("balance", "2025-12-31", "parent_equity"): D("27165145887.83"),
    ("balance", "2024-12-31", "parent_equity"): D("25672937208.31"),
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", required=True, type=Path, help="已核对的官方 PDF")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--base", default="http://127.0.0.1:3000")
    args = parser.parse_args()
    with urlopen(args.base + "/api/v1/securities/000786/metrics?period=2025-12-31", timeout=10) as response:
        report = json.load(response)
    inputs = {(row["dataset"], row["period"]): row for row in report["inputs"]}
    sample = []
    for (dataset, period, field), official in OFFICIAL.items():
        row = inputs[(dataset, period)]
        cell = row["values"][field]
        value = D(cell["value"]) if cell["value"] is not None else None
        sample.append(
            {
                "security": "SZ.000786",
                "dataset": dataset,
                "period": period,
                "field": field,
                "source": row["source"],
                "disclosed": row["disclosed"],
                "retrieved_utc": row["retrieved_utc"],
                "revision": row["revision"],
                "raw_field": cell["original_field"],
                "unit": cell["unit"],
                "ingested": str(value) if value is not None else None,
                "official": str(official),
                "difference": str(value - official) if value is not None else None,
                "verified": value is not None and abs(value - official) <= D("0.01"),
            }
        )
    expected = {
        "roe": D("2906380291.66") / ((D("27165145887.83") + D("25672937208.31")) / 2),
        "roa": D("2998657111.67") / ((D("36088073943.54") + D("35139481982.58")) / 2),
        "gross_margin": 1 - D("17995772075.36") / D("25280261918.22"),
        "net_margin": D("2998657111.67") / D("25280261918.22"),
        "revenue_growth": D("25280261918.22") / D("25821124419.48") - 1,
        "adjusted_profit_growth": D("2780278381.68") / D("3558011644.29") - 1,
        "operating_cash_to_profit": D("4203945682.37") / D("2998657111.67"),
        "fcf": D("4203945682.37") - D("1192476186.32"),
    }
    metrics = {}
    for key, value in expected.items():
        actual = D(report["metrics"][key]["value"])
        tolerance = D("0.01") if key == "fcf" else D("0.000000001")
        metrics[key] = {
            "expected": str(value),
            "actual": str(actual),
            "tolerance": str(tolerance),
            "verified": abs(actual - value) <= tolerance,
        }
    result = {
        "official_pdf": PDF,
        "sha256": hashlib.sha256(args.pdf.read_bytes()).hexdigest(),
        "inputs": sample,
        "metrics": metrics,
    }
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return int(
        not all(row["verified"] for row in sample) or not all(row["verified"] for row in metrics.values())
    )


if __name__ == "__main__":
    raise SystemExit(main())
