from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace

from app.services import backtest


def test_backtest_requires_point_in_time_board(monkeypatch):
    monkeypatch.setattr(backtest, "saved_boards", lambda *_: [])
    result = backtest.replay(None, date(2026, 1, 1), date(2026, 1, 31), 1, "reference", 0)
    assert result["status"] == "insufficient_point_in_time_coverage"
    assert not result["formal"]


def test_backtest_uses_later_execution_and_cannot_drop_unpriced_holdings(monkeypatch):
    signal = date(2026, 1, 4)
    entry = date(2026, 1, 5)
    end = date(2026, 1, 7)
    board = SimpleNamespace(id="snapshot", as_of=signal, payload={"entries": [{"security": "fixture"}]})
    prices = {
        "reference": {signal: Decimal(8), entry: Decimal(10), end: Decimal(11)},
        "fixture": {signal: Decimal(20), entry: Decimal(100), end: Decimal(90)},
    }
    monkeypatch.setattr(backtest, "saved_boards", lambda *_: [board])
    monkeypatch.setattr(backtest, "closes", lambda _, identity, *_dates: prices[identity])
    result = backtest.replay(None, signal, end, 1, "reference", 0)
    assert result["periods"][0]["entry"] == entry
    assert result["total_return"] == -0.10
    assert result["benchmark_return"] == 0.10
    prices["fixture"].pop(end)
    result = backtest.replay(None, signal, end, 1, "reference", 0)
    assert result["status"] == "unpriced_holdings" and "total_return" not in result


def test_historical_replay_excludes_later_recreated_boards():
    signal = date(2026, 12, 11)
    live = SimpleNamespace(as_of=signal, created_utc=datetime(2026, 12, 11, 15, 59))
    late = SimpleNamespace(as_of=signal, created_utc=datetime(2026, 12, 11, 16))
    session = SimpleNamespace(scalars=lambda _: [late, live])
    assert backtest.saved_boards(session, signal, date(2026, 12, 12)) == [live]
