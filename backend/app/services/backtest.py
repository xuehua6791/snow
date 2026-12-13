"""Exploratory price-return checks using saved, as-of-eligible ranking snapshots."""

from datetime import date, timedelta
from decimal import Decimal

from app.models import MarketBoard
from app.repositories.observations import latest_rows
from app.services.ratings import numeric, observed_cutoff
from sqlalchemy import select
from sqlalchemy.orm import Session

D = Decimal
METHODOLOGY = "unadjusted_price_returns_diagnostic"


def closes(session: Session, identity: str, start: date, end: date) -> dict[date, Decimal]:
    output = {}
    for row in latest_rows(
        session,
        identity,
        ("price",),
        period_start=start,
        period_before=end + timedelta(days=1),
        observed_before=observed_cutoff(),
    ):
        amount = numeric(row, "close")
        if amount is not None and amount > 0 and row.values.get("adjustment") == "unadjusted":
            output.setdefault(row.period, amount)
    return output


def saved_boards(session: Session, start: date, end: date) -> list[MarketBoard]:
    available = session.scalars(
        select(MarketBoard)
        .where(
            MarketBoard.publishable.is_(True),
            MarketBoard.as_of >= start,
            MarketBoard.as_of < end,
        )
        .order_by(MarketBoard.as_of, MarketBoard.created_utc, MarketBoard.id)
    )
    result = {}
    for board in available:
        next_midnight = observed_cutoff(board.as_of + timedelta(days=1))
        if board.created_utc >= next_midnight:
            continue
        result.setdefault(board.as_of, board)
    return list(result.values())


def replay(session: Session, start: date, end: date, size: int, benchmark: str, fee_bps: int) -> dict:
    boards = saved_boards(session, start, end)
    base = {
        "methodology": METHODOLOGY,
        "formal": False,
        "start": start,
        "end": end,
        "available_snapshots": len(boards),
        "benchmark": benchmark,
        "fee_bps_per_side": fee_bps,
    }
    if not boards:
        return {**base, "status": "insufficient_point_in_time_coverage", "periods": []}
    if any(len(board.payload["entries"]) < size for board in boards):
        return {**base, "status": "insufficient_ranked_securities", "periods": []}
    fee = D(fee_bps) / 10_000
    benchmark_prices = closes(session, benchmark, start, end)
    benchmark_days = sorted(benchmark_prices)
    if len(benchmark_days) < 2:
        return {**base, "status": "insufficient_benchmark_data", "periods": []}
    wealth = D(1)
    benchmark_wealth = D(1)
    peak = D(1)
    drawdown = D(0)
    periods = []
    for index, board in enumerate(boards):
        selected = [entry["security"] for entry in board.payload["entries"][:size]]
        entry = next((day for day in benchmark_days if day > board.as_of), None)
        next_board = boards[index + 1] if index + 1 < len(boards) else None
        target = next((day for day in benchmark_days if day > next_board.as_of), None) if next_board else None
        exit_day = target or benchmark_days[-1]
        if entry is None or entry >= exit_day:
            continue
        start_values = {}
        end_values = {}
        missing = []
        for identity in selected:
            prices = closes(session, identity, entry, exit_day)
            if entry not in prices or exit_day not in prices:
                missing.append(identity)
                continue
            start_values[identity], end_values[identity] = prices[entry], prices[exit_day]
        if missing:
            return {**base, "status": "unpriced_holdings", "missing": missing, "periods": periods}
        gross = sum(end_values[key] / start_values[key] for key in selected) / len(selected)
        step = gross * (1 - fee) ** 2
        baseline = benchmark_prices[exit_day] / benchmark_prices[entry]
        wealth *= step
        benchmark_wealth *= baseline
        peak = max(peak, wealth)
        drawdown = min(drawdown, wealth / peak - 1)
        periods.append(
            {
                "signal_date": board.as_of,
                "entry": entry,
                "exit": exit_day,
                "board_id": board.id,
                "securities": selected,
                "return": float(step - 1),
                "benchmark_return": float(baseline - 1),
            }
        )
    if not periods:
        return {**base, "status": "insufficient_future_prices", "periods": []}
    return {
        **base,
        "status": "exploratory",
        "periods": periods,
        "total_return": float(wealth - 1),
        "benchmark_return": float(benchmark_wealth - 1),
        "rebalance_drawdown": float(drawdown),
        "limitations": [
            "unadjusted",
            "no_dividend_reinvestment",
            "close_execution_assumption",
            "drawdown_at_rebalances_only",
            "no_verified_delisting_return_series",
        ],
    }
