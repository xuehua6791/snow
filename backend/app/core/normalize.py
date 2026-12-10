import re
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

SECURITY = re.compile(r"(?:(SH|SZ|BJ)[.:-]?)?([0-9]{6})(?:[.:-](SH|SZ|BJ))?", re.I)
UNITS = {
    "CNY": 1,
    "万元": 10_000,
    "亿元": 100_000_000,
    "shares": 1,
    "万股": 10_000,
    "percent": Decimal("0.01"),
    "ratio": 1,
    "multiple": 1,
    "CNY/share": 1,
}


def security_id(value: str) -> str:
    match = SECURITY.fullmatch(value.strip())
    if not match:
        raise ValueError("证券代码应为六位数字，可带 SH、SZ 或 BJ")
    prefix, code, suffix = match.groups()
    if code.startswith(("60", "68")):
        exchange = "SH"
    elif code.startswith(("00", "30")):
        exchange = "SZ"
    elif code.startswith(("4", "8", "92")):
        exchange = "BJ"
    else:
        raise ValueError("未识别的 A 股代码")
    if any(part and part.upper() != exchange for part in (prefix, suffix)):
        raise ValueError("证券代码与交易所不符")
    return f"{exchange}.{code}"


def parse_date(value: object) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if len(text) == 8 and text.isascii() and text.isdigit():
        return datetime.strptime(text, "%Y%m%d").date()
    return datetime.fromisoformat(text).date()


def number(value: object, unit: str = "ratio") -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip().replace(",", "")
    if text in {"", "-", "--", "—", "不适用"}:
        return None
    if text.endswith("%"):
        if unit != "percent":
            raise ValueError("百分号与原始单位不符")
        text = text[:-1]
    try:
        result = Decimal(text) * UNITS[unit]
    except InvalidOperation as exc:
        raise ValueError("无法解析数值") from exc
    return result if result.is_finite() else None


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)
