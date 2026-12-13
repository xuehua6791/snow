"""Read-only Tonghuashun quotes. No login cookies or implicit provider fallback."""

import csv
import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from datetime import time as clock
from decimal import Decimal
from hashlib import sha256
from io import StringIO

import requests
from app.core.config import Settings
from app.core.normalize import security_id, utc_now
from app.providers.base import FetchError
from app.providers.tencent_quotes import SOURCE as TENCENT
from app.providers.tencent_quotes import TZ, Quote

FILE = "ths-export:paired-cny-v1"
IFIND = "ifind:date_sequence:close-shares-v1"
SOURCES = {"ths": FILE, "ifind": IFIND, "tencent": TENCENT}
COLUMNS = ["证券代码", "行情时间", "不复权价格(元)", "总市值(元)"]
CLOSE = "ths_close_price_stock"
SHARES = "ths_total_shares_stock"
API = "https://quantapi.51ifind.com/api/v1/"
MAX_FILE = 4_000_000


def positive(value, limit):
    if not re.fullmatch(r"[0-9]{1,16}(?:\.[0-9]{1,8})?", str(value)):
        raise ValueError("同花顺行情数字格式错误")
    result = Decimal(str(value))
    if not 0 < result < limit:
        raise ValueError("同花顺行情数字越界")
    return result


def read_export(config: Settings, day: date, mode: str, selected: list[str]) -> tuple[list[Quote], dict]:
    path = config.data_dir / "ths" / f"{day.isoformat()}-{mode}.csv"
    try:
        with path.open("rb") as stream:
            data = stream.read(MAX_FILE + 1)
    except OSError:
        raise FetchError("缺少当日同花顺行情文件，未切换其他行情源") from None
    if len(data) > MAX_FILE:
        raise ValueError("同花顺文件超过大小限制")
    observed = utc_now()
    now = observed.replace(tzinfo=timezone.utc).astimezone(TZ)
    reader = csv.reader(StringIO(data.decode("utf-8-sig")), strict=True)
    result = {}
    try:
        if next(reader, []) != COLUMNS:
            raise ValueError("请按同花顺导入模板核对列名和单位")
        for cells in reader:
            if len(cells) != len(COLUMNS):
                raise ValueError("同花顺文件列数错误")
            code, timestamp, price, cap = cells
            symbol = security_id(code)
            if symbol in result:
                raise ValueError("同花顺文件存在重复证券")
            stamp = datetime.strptime(timestamp, "%Y-%m-%d %H:%M:%S").replace(tzinfo=TZ)
            if stamp.date() != day or stamp > now or now.date() != day:
                raise ValueError("非当日行情或时间异常")
            if mode == "close":
                if stamp.time() < clock(15) or now.time() < clock(17):
                    raise ValueError("收盘行情尚未确认")
            elif now - stamp > timedelta(minutes=10) or not (
                clock(9, 30) <= stamp.time() <= clock(11, 30) or clock(13) <= stamp.time() <= clock(15)
            ):
                raise ValueError("盘中行情时间不合格")
            result[symbol] = Quote(
                symbol,
                stamp,
                observed,
                positive(price, 10**6),
                positive(cap, 10**16),
                dict(zip(COLUMNS, cells)),
            )
    except csv.Error:
        raise ValueError("同花顺 CSV 格式错误") from None
    if not set(selected) <= result.keys():
        raise ValueError("同花顺文件未覆盖所选股票，取消本批入库")
    return [result[key] for key in selected], {"file_sha256": sha256(data).hexdigest()}


def parse_daily(payload: dict, batch: list[str], day: date, observed: datetime) -> list[Quote]:
    """Validate a single date and return observations at day precision only."""
    if (
        not isinstance(payload, dict)
        or payload.get("errorcode") != 0
        or not isinstance(payload.get("tables"), list)
    ):
        raise FetchError("iFinD 返回错误或格式不兼容")
    result = {}
    for item in payload["tables"]:
        if not isinstance(item, dict) or not isinstance(item.get("table"), dict):
            raise ValueError("缺少 iFinD 数据表")
        code = item.get("thscode")
        if not isinstance(code, str) or not re.fullmatch(r"[0-9]{6}\.(SH|SZ|BJ)", code):
            raise ValueError("iFinD 证券代码格式错误")
        symbol = security_id(code)
        if (
            symbol not in batch
            or symbol in result
            or item.get("time") not in ([day.isoformat()], [day.strftime("%Y%m%d")])
        ):
            raise ValueError("iFinD 返回非目标日期、重复或未知证券")
        values = item["table"]
        for field in (CLOSE, SHARES):
            if not isinstance(values.get(field), list) or len(values[field]) != 1:
                raise ValueError("iFinD 日线数据不完整")
        price = positive(values[CLOSE][0], 10**6)
        shares = positive(values[SHARES][0], 10**16)
        if shares != shares.to_integral_value() or price * shares >= 10**16:
            raise ValueError("请核实 iFinD 股数单位")
        raw = {"thscode": code, "day": day.isoformat(), CLOSE: str(price), SHARES: str(shares)}
        result[symbol] = Quote(symbol, None, observed, price, price * shares, raw)
    if set(result) != set(batch):
        raise ValueError("iFinD 覆盖不足，取消本批入库")
    return [result[key] for key in batch]


def post(client, config, path, headers, body):
    try:
        with client.post(
            API + path,
            json=body,
            headers=headers,
            timeout=config.http_timeout,
            allow_redirects=False,
            stream=True,
        ) as response:
            if response.status_code != 200:
                raise FetchError(f"iFinD HTTP {response.status_code}，中止本轮采集")
            data = bytearray()
            for block in response.iter_content(16384):
                data.extend(block)
                if len(data) > 2_000_000:
                    raise FetchError("iFinD 返回体过大")
            return json.loads(data, parse_float=Decimal)
    except (requests.RequestException, ValueError):
        raise FetchError("iFinD 连接或响应异常") from None


def read_ifind(config: Settings, day: date, mode: str, selected: list[str]) -> tuple[list[Quote], dict]:
    if mode != "close":
        raise ValueError("iFinD 适配器仅支持收盘日线")
    if not config.ifind_free_confirmed or not config.ifind_refresh_token:
        raise FetchError("尚未确认 iFinD 免费接口权限与字段单位")
    quotes = []
    with requests.Session() as client:
        auth = post(
            client,
            config,
            "get_access_token",
            {"refresh_token": config.ifind_refresh_token.get_secret_value()},
            {},
        )
        if not isinstance(auth, dict) or not isinstance(auth.get("data"), dict):
            raise FetchError("iFinD 授权失败")
        token = auth["data"].get("access_token")
        if not isinstance(token, str) or not token:
            raise FetchError("iFinD 授权失败")
        for start in range(0, len(selected), 50):
            batch = selected[start : start + 50]
            time.sleep(max(0.5, config.request_interval))
            body = {
                "codes": ",".join(symbol[3:] + "." + symbol[:2] for symbol in batch),
                "startdate": day.strftime("%Y%m%d"),
                "enddate": day.strftime("%Y%m%d"),
                "functionpara": {"Fill": "Blank"},
                "indipara": [
                    {"indicator": CLOSE, "indiparams": ["", "100", ""]},
                    {"indicator": SHARES, "indiparams": [""]},
                ],
            }
            payload = post(client, config, "date_sequence", {"access_token": token}, body)
            quotes.extend(parse_daily(payload, batch, day, utc_now()))
    return quotes, {"capital_method": "close_cny_times_total_shares", "precision": "day"}
