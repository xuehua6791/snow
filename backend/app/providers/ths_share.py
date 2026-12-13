"""Read stock codes from the public browser view of a user-provided share."""

import json
import re
import time
from urllib.parse import parse_qs, urlsplit

import requests
from app.core.normalize import security_id
from app.providers.base import FetchError

PAGE_HOST = "eq.10jqka.com.cn"
PAGE_PATH = "/operation/function/selfstock-share/webpage/index.html"
API = "https://ugc.10jqka.com.cn/optdata/selfgroup/noauth/api/share/v1/query"
MARKETS = {"17": "SH", "33": "SZ", "151": "BJ"}
LINK = re.compile(r"https://eq\.10jqka\.com\.cn/[^\s<>，。]+", re.IGNORECASE)
ERRORS = {
    30001: "同花顺分享不存在或已过期",
    30002: "同花顺分享已过期",
    30003: "同花顺分享已被删除",
    30004: "此同花顺分享限制访问",
    -10006: "同花顺分享已被删除",
}


class ShareUnavailable(FetchError):
    """The browser share itself is unavailable."""


def share_id(content: str) -> str | None:
    links = LINK.findall(content)
    if not links:
        return None
    if len(links) != 1 or len(links[0]) > 4096:
        raise ValueError("请一次粘贴一个完整的同花顺分组分享链接")
    link = urlsplit(links[0])
    route, separator, parameters = link.fragment.partition("?")
    fields = parse_qs(parameters, max_num_fields=16, keep_blank_values=True)
    identity = fields.get("id", [""])
    source = fields.get("source_type", ["UGC_SELF_GROUP"])
    if (
        link.netloc.lower() != PAGE_HOST
        or link.path != PAGE_PATH
        or route != "/index"
        or not separator
        or fields.get("st") != ["2"]
        or source != ["UGC_SELF_GROUP"]
        or fields.get("id_type", ["share"]) != ["share"]
        or len(identity) != 1
        or not re.fullmatch(r"[A-Za-z0-9]{6,64}", identity[0])
    ):
        raise ValueError("请提供同花顺公开分组的完整分享链接")
    return identity[0]


def parse_share(payload: dict) -> dict:
    status = payload["status_code"]
    if type(status) is not int:
        raise FetchError("同花顺返回了未知格式")
    if status in ERRORS:
        raise ShareUnavailable(ERRORS[status])
    if status != 0:
        raise FetchError("同花顺分享暂时无法读取")
    data = payload["data"]
    rows = data["selfstock"]
    reported = data["num"]
    if type(reported) is not int or not isinstance(rows, list) or reported != len(rows) or reported > 500:
        raise FetchError("同花顺分享数量不完整或超过 500 只")
    symbols = {}
    skipped = 0
    duplicates = 0
    for row in rows:
        if not isinstance(row, dict):
            skipped += 1
            continue
        code = row.get("code")
        exchange = MARKETS.get(str(row.get("market")))
        try:
            if not exchange or not isinstance(code, str):
                raise ValueError
            identity = security_id(exchange + "." + code)
        except ValueError:
            skipped += 1
            continue
        if identity in symbols:
            duplicates += 1
        symbols[identity] = None
    name = data.get("group_name")
    return {
        "source": "ths_share",
        "group_name": name.strip()[:80] if isinstance(name, str) else "",
        "source_count": reported,
        "skipped_count": skipped,
        "symbols": list(symbols),
        "duplicates": duplicates,
        "invalid": [],
        "unsupported_links": 0,
        "limit": 500,
    }


def fetch_share(identity: str) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9]{6,64}", identity):
        raise ValueError("分享链接标识无效")
    timeout = 12
    deadline = time.monotonic() + timeout
    try:
        with requests.get(
            API,
            params={"id_type": "share", "id": identity, "support_all": 1, "from": "sjcg_web"},
            headers={"Origin": f"https://{PAGE_HOST}", "Referer": f"https://{PAGE_HOST}/"},
            timeout=timeout,
            stream=True,
            allow_redirects=False,
        ) as response:
            if response.status_code in {401, 403, 404}:
                raise ShareUnavailable("同花顺分享已失效或限制访问")
            if response.status_code != 200:
                raise FetchError(f"同花顺暂不可用（HTTP {response.status_code}）")
            body = bytearray()
            for chunk in response.iter_content(8_192):
                body.extend(chunk)
                if len(body) > 256_000 or time.monotonic() > deadline:
                    raise FetchError("同花顺分享响应超时或过大")
        return parse_share(json.loads(body))
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise FetchError("同花顺分享暂时无法读取") from exc
