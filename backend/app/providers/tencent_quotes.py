"""Public Tencent quote rows keyed by exchange-qualified symbol."""

import re
import time
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from datetime import time as clock_time
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

import requests
from app.core.normalize import utc_now
from app.providers.base import FetchError

SOURCE = "tencent:qt.gtimg.cn:quote-layout-1"
DATASET_CLOSE = "paired_quote"
DATASET_INTRADAY = "quote_intraday"
TZ = ZoneInfo("Asia/Shanghai")
RECORD = re.compile(r'v_([a-z]+[0-9]+)="([^"]*)"')
FIELDS = {"code": 2, "price_yuan": 3, "timestamp_shanghai": 30, "market_cap_100m_yuan": 45}
MAX_BATCH = 80
MARKET_CLOSE = clock_time(15)
POST_CLOSE = clock_time(17)
# Tencent stamps its finalized feed after the exchange close, using different
# publication windows for Beijing and for Shanghai/Shenzhen.
CLOSING_FEED_WINDOWS = {
    "SH": (clock_time(16, 10), clock_time(16, 20)),
    "SZ": (clock_time(16, 10), clock_time(16, 20)),
    "BJ": (clock_time(15, 30), clock_time(15, 35)),
}


@dataclass(frozen=True)
class Quote:
    security: str
    stamp: datetime | None
    retrieved_utc: datetime
    price: Decimal
    capital: Decimal
    raw: dict


def feed_symbol(identity: str) -> str:
    return identity.replace(".", "").lower()


def closing_feed_time(identity: str, stamp: clock_time) -> bool:
    exchange_window = CLOSING_FEED_WINDOWS.get(identity[:2])
    return MARKET_CLOSE <= stamp <= clock_time(15, 5) or (
        exchange_window is not None and exchange_window[0] <= stamp <= exchange_window[1]
    )


def parse_response(
    body: bytes, requested: list[str], day: date, observed: datetime, mode: str
) -> tuple[list[Quote], Counter]:
    symbols = {feed_symbol(identity): identity for identity in requested}
    parsed = {}
    duplicates = set()
    rejected: Counter = Counter()
    observed_local = observed.replace(tzinfo=timezone.utc).astimezone(TZ)
    for code, payload in RECORD.findall(body.decode("gb18030")):
        identity = symbols.get(code)
        if identity is None:
            continue
        if identity in parsed:
            duplicates.add(identity)
            continue
        columns = payload.split("~")
        try:
            raw = {name: columns[position] for name, position in FIELDS.items()}
            stamp = datetime.strptime(raw["timestamp_shanghai"], "%Y%m%d%H%M%S").replace(tzinfo=TZ)
            price = Decimal(raw["price_yuan"])
            capital = Decimal(raw["market_cap_100m_yuan"]) * 100_000_000
            if raw["code"] != identity.split(".")[1]:
                raise ValueError("security mismatch")
            if not (
                price.is_finite()
                and capital.is_finite()
                and 0 < price < 1_000_000
                and 0 < capital < Decimal("1e16")
            ):
                raise ValueError("invalid price or market cap")
        except (IndexError, InvalidOperation, ValueError):
            rejected["invalid_fields"] += 1
            parsed[identity] = None
            continue
        if stamp.date() != day or stamp > observed_local + timedelta(seconds=15):
            rejected["wrong_timestamp"] += 1
            parsed[identity] = None
            continue
        if mode == "close":
            if observed_local.time() < POST_CLOSE or not closing_feed_time(identity, stamp.time()):
                rejected["not_closing_snapshot"] += 1
                parsed[identity] = None
                continue
        elif not (
            clock_time(9, 30) <= stamp.time() <= clock_time(11, 30)
            or clock_time(13) <= stamp.time() <= MARKET_CLOSE
        ) or observed_local - stamp > timedelta(minutes=10):
            rejected["not_fresh_intraday"] += 1
            parsed[identity] = None
            continue
        parsed[identity] = Quote(identity, stamp, observed, price, capital, raw)
    rejected["duplicate_security"] = len(duplicates)
    rejected["missing_security"] = len(symbols) - len(parsed)
    return [quote for identity, quote in parsed.items() if quote and identity not in duplicates], +rejected


class TencentQuotes:
    def __init__(self, timeout: float, interval: float):
        self.timeout = timeout
        self.interval = max(interval, 0.5)
        self.last_started = 0.0

    def request(self, client: requests.Session, identities: list[str]) -> tuple[bytes, datetime]:
        if not identities or len(identities) > MAX_BATCH:
            raise ValueError("单次行情请求只接受 1–80 只证券")
        symbols = ",".join(feed_symbol(identity) for identity in identities)
        for attempt in range(2):
            time.sleep(max(0, self.interval - (time.monotonic() - self.last_started)))
            self.last_started = time.monotonic()
            try:
                with client.get(
                    "https://qt.gtimg.cn/q=" + symbols,
                    timeout=self.timeout,
                    stream=True,
                    allow_redirects=False,
                ) as response:
                    if response.status_code in (403, 429):
                        raise FetchError(f"Tencent HTTP {response.status_code}")
                    if response.status_code != 200:
                        raise requests.RequestException(f"Tencent HTTP {response.status_code}")
                    content = bytearray()
                    for chunk in response.iter_content(16_384):
                        content.extend(chunk)
                        if len(content) > 512_000 or time.monotonic() - self.last_started > self.timeout:
                            raise FetchError("Tencent response exceeded its size or time limit")
                    return bytes(content), utc_now()
            except requests.RequestException as exc:
                if attempt:
                    raise FetchError(str(exc)) from exc
        raise AssertionError("unreachable quote retry")
