from dataclasses import dataclass
from datetime import date

from app.core.normalize import number, parse_date
from app.providers.base import Call

FORMAT_VERSION = 1

FIELDS = {
    "income": {
        "revenue": "OPERATE_INCOME",
        "cost": "OPERATE_COST",
        "net_income": "NETPROFIT",
        "parent_net_income": "PARENT_NETPROFIT",
        "adjusted_parent_profit": "DEDUCT_PARENT_NETPROFIT",
        "pretax": "TOTAL_PROFIT",
        "income_tax": "INCOME_TAX",
        "interest_expense": "FE_INTEREST_EXPENSE",
    },
    "balance": {
        "assets": "TOTAL_ASSETS",
        "liability": "TOTAL_LIABILITIES",
        "equity": "TOTAL_EQUITY",
        "parent_equity": "TOTAL_PARENT_EQUITY",
        "current_assets": "TOTAL_CURRENT_ASSETS",
        "current_liability": "TOTAL_CURRENT_LIAB",
        "cash": "MONETARYFUNDS",
        "goodwill": "GOODWILL",
        "short_loans": "SHORT_LOAN",
        "long_loans": "LONG_LOAN",
        "bonds": "BOND_PAYABLE",
        "lease_liability": "LEASE_LIAB",
        "current_noncurrent_liab": "NONCURRENT_LIAB_1YEAR",
    },
    "cashflow": {"operating_cash": "NETCASH_OPERATE", "capex": "CONSTRUCT_LONG_ASSET"},
    "indicators": {
        "source_roe_weighted": "ROEJQ",
        "source_gross_margin": "XSMLL",
        "source_net_margin": "XSJLL",
        "source_debt_asset_ratio": "ZCFZL",
    },
}
PROFILE = {
    "name": "A股简称",
    "company_name": "公司名称",
    "listed_on": "上市日期",
    "market": "所属市场",
    "industry": "所属行业",
    "principal_business": "主营业务",
}
PRICE = {field: field for field in ("open", "high", "low", "close", "volume", "amount")}


@dataclass(frozen=True)
class Row:
    key: str
    period: date | None
    disclosed: date | None
    upstream_updated: date | None
    kind: str
    raw: dict
    values: dict
    quality: str = "validated"


def field(raw: dict, key: str, original: str, standard: str) -> dict:
    value = number(raw.get(key), original)
    return {
        "value": str(value) if value is not None else None,
        "original_field": key,
        "original_unit": original,
        "unit": standard,
    }


def required_date(raw: dict, key: str) -> date:
    result = parse_date(raw.get(key))
    if result is None:
        raise ValueError(f"缺少日期字段 {key}")
    return result


def statement(call: Call, raw: dict) -> Row:
    period = required_date(raw, "REPORT_DATE")
    disclosed = parse_date(raw.get("NOTICE_DATE"))
    updated = parse_date(raw.get("UPDATE_DATE"))
    labels = {
        "年报": (12, 31, "annual"),
        "中报": (6, 30, "cumulative"),
        "半年报": (6, 30, "cumulative"),
        "一季报": (3, 31, "cumulative"),
        "三季报": (9, 30, "cumulative"),
    }
    label = labels.get(raw.get("REPORT_TYPE"))
    kind = label[2] if label and (period.month, period.day) == label[:2] else "unknown"
    if call.dataset == "balance" and kind != "unknown":
        kind = "point_in_time"
    if raw.get("CURRENCY") != "CNY":
        raise ValueError("未知或非人民币财报")
    original, standard = ("percent", "ratio") if call.dataset == "indicators" else ("CNY", "CNY")
    values = {key: field(raw, source, original, standard) for key, source in FIELDS[call.dataset].items()}
    if disclosed and disclosed < period:
        disclosed = None
    quality = (
        "incomplete"
        if kind == "unknown" or not disclosed or any(item["value"] is None for item in values.values())
        else "validated"
    )
    return Row(period.isoformat(), period, disclosed, updated, kind, raw, values, quality)


def normalize(call: Call, raw: dict) -> Row:
    dataset = call.dataset
    if dataset in FIELDS:
        return statement(call, raw)
    if dataset == "profile":
        if not raw.get("A股简称"):
            raise ValueError("公司简称缺失")
        allow = set(PROFILE.values()) | {"A股代码"}
        selected = {key: value for key, value in raw.items() if key in allow}
        values = {key: selected.get(source) for key, source in PROFILE.items()}
        values["status"] = None
        return Row("profile", None, None, None, "snapshot", selected, values, "incomplete")
    if dataset == "price":
        period = required_date(raw, "date")
        values = {
            key: field(
                raw,
                source,
                "shares" if key == "volume" else "CNY" if key == "amount" else "CNY/share",
                "shares" if key == "volume" else "CNY" if key == "amount" else "CNY/share",
            )
            for key, source in PRICE.items()
        }
        values["adjustment"] = call.variant
        quotes = [number(values[key]["value"]) for key in ("open", "high", "low", "close")]
        if any(value is None or value <= 0 for value in quotes):
            raise ValueError("行情价格缺失或非正数")
        opening, high, low, close = quotes
        if high < max(opening, close, low) or low > min(opening, close):
            raise ValueError("行情高低价不一致")
        return Row(f"{period}:{call.variant}", period, None, None, "daily", raw, values)
    if dataset == "valuation":
        period = required_date(raw, "date")
        unit = "亿元" if call.variant == "market_cap" else "multiple"
        standard = "CNY" if call.variant == "market_cap" else "multiple"
        value = field(raw, "value", unit, standard)
        return Row(
            f"{period}:{call.variant}",
            period,
            None,
            None,
            "daily",
            raw,
            {call.variant: value},
            "validated" if value["value"] is not None else "incomplete",
        )
    if dataset == "dividend":
        disclosed = required_date(raw, "实施方案公告日期")
        ex_date = parse_date(raw.get("除权日"))
        values = {
            "report_label": raw.get("报告时间"),
            "ex_date": ex_date.isoformat() if ex_date else None,
            "distribution": raw.get("实施方案分红说明"),
            "cash_per_ten_shares": {
                "value": str(number(raw.get("派息比例")))
                if number(raw.get("派息比例")) is not None
                else None,
                "original_field": "派息比例",
                "original_unit": "CNY/10 shares",
                "unit": "CNY/10 shares",
            },
        }
        key = f"{disclosed}:{ex_date}:{raw.get('分红类型')}:{raw.get('报告时间')}"
        return Row(key, ex_date, disclosed, None, "event", raw, values)
    if dataset == "disclosure":
        disclosed = required_date(raw, "公告日期")
        url = raw.get("网址")
        if not url or not raw.get("公告标题"):
            raise ValueError("公告标识缺失")
        return Row(
            url,
            None,
            disclosed,
            None,
            "event",
            raw,
            {"title": raw["公告标题"], "category": raw.get("公告类型"), "url": url},
        )
    raise ValueError(f"未知数据类别 {dataset}")


def industry_from(profile: Row) -> Row | None:
    name = profile.values.get("industry")
    if not name:
        return None
    return Row(
        "cninfo-industry",
        None,
        None,
        None,
        "snapshot",
        {"所属行业": name},
        {"classification": name, "scheme": "巨潮公司概况所属行业"},
    )
