"""Synthetic quotes only. Never call an external data service."""

from datetime import date, datetime

import pytest
from app.core.config import Settings
from app.providers import ths_quotes as ths
from app.providers.base import FetchError
from pydantic import SecretStr

DAY = date(2026, 12, 11)
STAMP = datetime(2026, 12, 11, 10)
SYMBOLS = ["SZ.002452", "SH.600519", "BJ.920002"]


def sample():
    return {
        "errorcode": 0,
        "tables": [
            {"thscode": code, "time": ["2026-12-11"], "table": {ths.CLOSE: ["12.56"], ths.SHARES: [1000000]}}
            for code in ["002452.SZ", "600519.SH", "920002.BJ"]
        ],
    }


def test_ifind_requires_explicit_free_permission_and_token(monkeypatch):
    monkeypatch.setattr(ths, "post", lambda *_: pytest.fail("unauthorized request"))
    for allowed, token in [(True, ""), (False, "fake")]:
        config = Settings(ifind_free_confirmed=allowed, ifind_refresh_token=SecretStr(token))
        with pytest.raises(FetchError):
            ths.read_ifind(config, DAY, "close", SYMBOLS)


def test_ifind_mocked_daily_preserves_precision(monkeypatch):
    config = Settings(ifind_free_confirmed=True, ifind_refresh_token=SecretStr("dummy"))

    def response(client, config, path, headers, body):
        if path == "get_access_token":
            return {"data": {"access_token": "test-only"}}
        assert path == "date_sequence" and headers == {"access_token": "test-only"}
        assert body["codes"] == "002452.SZ,600519.SH,920002.BJ"
        assert body["startdate"] == body["enddate"] == "20261211"
        return sample()

    monkeypatch.setattr(ths, "post", response)
    rows, details = ths.read_ifind(config, DAY, "close", SYMBOLS)
    assert details["precision"] == "day"
    assert all(row.capital == 12560000 and row.stamp is None for row in rows)
    assert [row.security for row in rows] == SYMBOLS
    assert "test-only" not in repr(rows)


@pytest.mark.parametrize("bad", ["duplicate", "missing", "date", "price", "shares", "exchange"])
def test_bad_ifind_batch(bad):
    payload = sample()
    first = payload["tables"][0]
    if bad == "duplicate":
        payload["tables"].append(first)
    elif bad == "missing":
        payload["tables"].pop()
    elif bad == "date":
        first["time"] = ["2026-12-10"]
    elif bad == "price":
        first["table"][ths.CLOSE] = [None]
    elif bad == "shares":
        first["table"][ths.SHARES] = ["1.2"]
    else:
        first["thscode"] = "002452.SH"
    with pytest.raises(ValueError):
        ths.parse_daily(payload, SYMBOLS, DAY, STAMP)


@pytest.mark.parametrize("bad", ["absent", "wrong_day", "preclose", "future", "duplicate", "partial", "unit"])
def test_file_rejects_unusable_quotes(bad, tmp_path, monkeypatch):
    monkeypatch.setattr(ths, "utc_now", lambda: STAMP)
    config = Settings(data_dir=tmp_path)
    path = tmp_path / "ths" / "2026-12-11-close.csv"
    path.parent.mkdir()
    header = ",".join(ths.COLUMNS)
    row = "002452,2026-12-11 15:00:00,12,300000"
    text = header + "\n" + row
    if bad == "wrong_day":
        text = text.replace("12-11", "12-10")
    elif bad == "preclose":
        text = text.replace("15:", "14:")
    elif bad == "future":
        text = text.replace("15:", "19:")
    elif bad == "duplicate":
        text += "\n" + row
    elif bad == "unit":
        text = text.replace("市值(元)", "市值(万元)")
    if bad != "absent":
        path.write_text(text, encoding="utf-8-sig")
    with pytest.raises((FetchError, ValueError)):
        ths.read_export(config, DAY, "close", SYMBOLS if bad == "partial" else SYMBOLS[:1])
