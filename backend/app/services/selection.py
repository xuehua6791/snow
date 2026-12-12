"""Offline research screens at export time. Not backtest signals or orders."""

from datetime import date
from decimal import Decimal, InvalidOperation

from app.models import Observation, QuoteCapture, QuoteCaptureItem
from sqlalchemy import select

D = Decimal


def number(raw):
    try:
        n = D(str(raw))
        return n if n.is_finite() else None
    except InvalidOperation:
        return None


def momentum(session, board):
    """Compare linked, same-source prices on one day only, never a previous close."""
    capture = board["captures"]
    day = date.fromisoformat(board["trade_day"])
    morning = session.scalar(
        select(QuoteCapture)
        .where(
            QuoteCapture.source_id == capture["source"],
            QuoteCapture.mode == "intraday",
            QuoteCapture.scope == "universe",
            QuoteCapture.trade_day == day,
        )
        .order_by(QuoteCapture.finished_utc.desc(), QuoteCapture.id)
        .limit(1)
    )
    if not morning:
        return {}, None
    prices = {}
    for batch, symbol, data in session.execute(
        select(QuoteCaptureItem.capture_id, Observation.security_id, Observation.values)
        .join(Observation, Observation.id == QuoteCaptureItem.observation_id)
        .where(
            QuoteCaptureItem.capture_id.in_([morning.id, capture["id"]]),
            Observation.source_id == capture["source"],
            Observation.period == day,
            Observation.security_id == QuoteCaptureItem.security_id,
            Observation.quality == "validated",
        )
    ):
        key = "last" if batch == morning.id else "close"
        stamp = data.get("quote_timestamp_shanghai")
        price = number(data.get(key, {}).get("value"))
        if stamp and stamp.startswith(day.isoformat()) and price and price > 0:
            prices.setdefault(symbol, {})[key] = (price, stamp[11:19])
    return prices, morning.id


def long_term(views, code, year):
    values = []
    for y in range(year - 2, year + 1):
        entry = views.get(f"/securities/{code}/metrics?period={y}-12-31", {})
        if not entry.get("annual") or entry.get("sector") != "general":
            return None
        cells = [entry["metrics"].get(k, {}) for k in ("roe", "fcf", "operating_cash_to_profit")]
        if any(c.get("status") != "ok" or number(c.get("value")) is None for c in cells):
            return None
        values.append([number(c["value"]) for c in cells])
    floor, cash, conversion = map(min, zip(*values))
    if floor < D("0.10") or cash <= 0 or conversion < D("0.7"):
        return None
    trend = " → ".join(f"{r[0]:.1%}" for r in values)
    return floor, f"三年 ROE  {trend}。自由现金流连续为正，经营现金流与净利润之比最低为 {conversion:.2f}。"


def growth(row):
    inputs = row["earnings_inputs"]
    if len(inputs) != 3:
        return None
    now, prior = [number(inputs[i]["parent_net_income_cny"]) for i in (0, 2)]
    if not now or now <= 0 or not prior or prior <= 0:
        return None
    return now / prior - 1


def select_stocks(board, directory, views, prices, morning_id):
    year = int(board["period"][:4]) - (not board["period"].endswith("12-31"))
    groups = [
        (
            "长期",
            "盈利耐力",
            "3 年以上",
            f"{year - 2}–{year} 年 ROE 均≥10%，自由现金流均为正，"
            "经营现金流与净利润之比均≥0.7。低市盈率分位≥40。按三年最低 ROE 排序。",
            "每年复核资本回报与现金流。若利润增长而现金流恶化，重新评估。",
        ),
        (
            "价值",
            "盈利与估值",
            "6–18 个月",
            "质量分位≥70，低市盈率分位≥80。按原研究分排序。",
            "低市盈率可能来自周期顶部或一次性收益，先核对扣非利润。",
        ),
        (
            "成长",
            "利润增长",
            "1–4 个季度",
            "累计归母净利同比增长 15%–80%，上年同期盈利，质量和低市盈率分位均≥50。按增速排序。",
            "同比增长可能来自低基数。复核收入、回款和下一季度利润。",
        ),
        (
            "短期",
            "日内走强",
            "1–5 个交易日",
            "同日盘中至收盘涨幅 1%–5%，质量和低市盈率分位均≥50。按区间涨幅排序。",
            "仅单日两次报价，缺成交量与多日趋势验证。需重新确认量价，防范冲高回落。",
        ),
    ]
    pools = [[] for _ in groups]
    members = {d["id"]: d for d in directory}
    for row in board["entries"]:
        code = row["security"]
        member = members.get(code)
        if not member or member["st"] or row.get("score") is None or board["mode"] != "close":
            continue
        rating = views.get("/ratings/" + member.get("rating_id", ""), {})
        if any(r["severity"] == "veto" for r in rating.get("risks", [])):
            continue
        quality, value = row["quality_percentile"], row["value_percentile"]
        if value >= 40 and rating.get("overall") is not None:
            annual = long_term(views, code, year)
            if annual:
                pools[0].append((annual[0], row, annual[1]))
        if quality >= 70 and value >= 80:
            pools[1].append(
                (row["score"], row, f"财务质量处于同行 {quality:g} 分位，低市盈率处于 {value:g} 分位。")
            )
        if min(quality, value) < 50:
            continue
        rate = growth(row)
        if rate and D(".15") <= rate <= D(".80"):
            pools[2].append(
                (
                    rate,
                    row,
                    f"截至 {board['period']}，累计归母净利润同比增长 {rate:.2%}，质量 {quality:g} 分位。",
                )
            )
        pair = prices.get(code, {})
        if "last" in pair and "close" in pair:
            start, stamp = pair["last"]
            end, final = pair["close"]
            change = end / start - 1
            if stamp < final and D(".01") <= change <= D(".05"):
                pools[3].append(
                    (
                        change,
                        row,
                        f"{stamp} 报 {start} 元，收盘 {end} 元，区间上涨 {change:.2%}。并非全天涨幅。",
                    )
                )
    result = []
    for i, (label, title, duration, rule, warning) in enumerate(groups):
        seen = set()
        picks = []
        for factor, row, why in sorted(pools[i], key=lambda x: (-x[0], -x[1]["score"], x[1]["security"])):
            if not row["industry"] or row["industry"] in seen:
                continue
            seen.add(row["industry"])
            badge = [
                f"最低 ROE {factor:.1%}",
                f"{factor:g} 分",
                f"同比 +{factor:.1%}",
                f"区间 +{factor:.2%}",
            ][i]
            picks.append({"security": row["security"], "why": why, "badge": badge, "factor": str(factor)})
            if len(picks) == 5:
                break
        result.append(
            dict(
                label=label,
                title=title,
                duration=duration,
                rule=rule,
                warning=warning,
                matched=len(pools[i]),
                picks=picks,
            )
        )
    return {
        "version": "research-picks-v1",
        "board_id": board["id"],
        "morning_id": morning_id,
        "groups": result,
    }
