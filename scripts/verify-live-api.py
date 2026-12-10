"""Smoke test the four real research samples over the running HTTP API."""

import argparse
import json
from urllib.request import urlopen

SAMPLES = {"000786": "北新建材", "600206": "有研新材", "603960": "克来机电", "600103": "青山纸业"}
EXPECTED = {
    "profile",
    "industry",
    "price",
    "income",
    "balance",
    "cashflow",
    "indicators",
    "valuation",
    "dividend",
    "disclosure",
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:3000")
    args = parser.parse_args()

    def get(path):
        with urlopen(args.base + "/api/v1" + path, timeout=10) as response:
            return json.load(response)

    assert get("/health")["database_revision"] == "0001"
    for code, name in SAMPLES.items():
        path = f"/securities/{code}"
        profile = get(path)
        reports = get(path + "/statements")
        metrics = get(path + "/metrics?period=2025-12-31")
        quality = get(path + "/quality")
        market = get(path + "/market?days=30")
        updates = get(path + "/updates")
        assert profile["name"] == name
        assert len(updates) == 11 and all(item["last_success_utc"] for item in updates)
        assert EXPECTED == set(quality["datasets_present"]) and not quality["datasets_missing"]
        assert all(
            len(
                {
                    row["period"]
                    for row in reports
                    if row["dataset"] == dataset and row["period"].endswith("-12-31")
                }
            )
            == 5
            for dataset in ("income", "balance", "cashflow")
        )
        assert {"price", "valuation", "dividend", "disclosure", "indicators"} <= {
            item["dataset"] for item in market
        }
        assert all(item["disclosed"] and item["retrieved_utc"] for item in metrics["inputs"])
        assert metrics["metrics"]["fcf"]["status"] == "ok"
        assert get(path + "/statements?as_of=2025-12-31") == []
        print(
            json.dumps(
                {
                    "code": code,
                    "name": name,
                    "latest_report": max(row["period"] for row in reports),
                    "statement_rows": len(reports),
                    "dataset_count": len(quality["datasets_present"]),
                    "2025_metrics_ok": sum(v["status"] == "ok" for v in metrics["metrics"].values()),
                    "last_failures_visible": sum(bool(item["last_failure_reason"]) for item in updates),
                },
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    main()
