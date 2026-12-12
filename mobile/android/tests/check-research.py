"""Verify the research directory and scores in the deliverable APK without a device."""

import argparse
import json
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile


def adjusted(p, n):
    assert 0 <= p <= 100 and n >= 10
    return p + (50 - p) / n


def check(apk: Path):
    with ZipFile(apk) as archive:
        data = json.loads(archive.read("assets/snapshot.json"), parse_float=Decimal)
    board = data["endpoints"]["/market-pe"]
    assert board["method"] == "peer-midpoint-1000-v2" and board["scale"] == 1000
    assert board["formal"] is False
    assert board["trade_day"] == data["metadata"]["quote_trade_day"]
    rows = board["entries"]
    catalog = {company["id"]: company for company in data["directory"]}
    assert len(catalog) == len(data["directory"]) == board["universe_size"]
    scored = {row["security"] for row in rows}
    assert len(scored) == len(rows) == board["ranked"]
    missing = {symbol for symbol, company in catalog.items() if company["unscored_reason"]}
    assert scored.isdisjoint(missing) and scored | missing == set(catalog)
    assert sum(board["exclusions"].values()) == len(missing)
    assert rows == sorted(rows, key=lambda row: (-row["score"], row["security"]))
    ranks = {}
    for index, row in enumerate(rows, 1):
        score = row["score"]
        assert row["rank"] == ranks.setdefault(score, index)
        assert row["reason"].strip() and not catalog[row["security"]]["st"]
        quality = adjusted(Decimal(row["peer_percentile"]), row["peer_count"])
        value = adjusted(Decimal(row["low_pe_percentile"]), row["valuation_peers"])
        assert round(quality, 2) == row["quality_percentile"]
        assert round(value, 2) == row["value_percentile"]
        assert round(6 * quality + 4 * value, 2) == score, row["security"]
        inputs = row["earnings_inputs"]
        assert len(inputs) == len(board["earnings"]) and len(inputs) in (1, 3)
        assert all(item["disclosed"] < board["trade_day"] for item in inputs)
        profits = [Decimal(item["parent_net_income_cny"]) for item in inputs]
        ttm = profits[0] if len(profits) == 1 else profits[0] + profits[1] - profits[2]
        assert ttm == Decimal(row["net_income_ttm_cny"]) > 0
        assert Decimal(row["market_cap_cny"]) / ttm == Decimal(row["pe_ttm"])
    print(
        board["trade_day"],
        len(catalog),
        "securities,",
        len(rows),
        "scores,",
        len(ranks),
        "distinct scores,",
        len(missing),
        "unscored with reasons",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    check(parser.parse_args().apk)
