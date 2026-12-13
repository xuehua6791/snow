"""Read the Beijing A-share subset of Eastmoney's public income report."""

import json
import time
from datetime import date

import requests
from app.core.normalize import parse_date
from app.providers.base import FetchError

SOURCE = "eastmoney:RPT_DMSK_FN_INCOME:BJ"
URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"
MARKET = "069001017"
LIMIT = 2_000_000


def profit_rows(period: date, timeout: float) -> list[dict]:
    result = []
    with requests.Session() as client:
        for page in range(1, 5):
            params = {
                "reportName": "RPT_DMSK_FN_INCOME",
                "columns": "SECURITY_CODE,TRADE_MARKET_CODE,NOTICE_DATE,REPORT_DATE,PARENT_NETPROFIT",
                "sortColumns": "NOTICE_DATE,SECURITY_CODE",
                "sortTypes": "-1,-1",
                "pageSize": 500,
                "pageNumber": page,
                "filter": f"(TRADE_MARKET_CODE=\"{MARKET}\")(REPORT_DATE='{period.isoformat()}')",
            }
            started = time.monotonic()
            try:
                with client.get(
                    URL, params=params, timeout=timeout, stream=True, allow_redirects=False
                ) as reply:
                    if reply.status_code != 200:
                        raise FetchError(f"北交所利润表 HTTP {reply.status_code}")
                    body = bytearray()
                    for chunk in reply.iter_content(16384):
                        body.extend(chunk)
                        if len(body) > LIMIT or time.monotonic() - started > timeout:
                            raise FetchError("北交所利润表响应过大或超时")
                payload = json.loads(body)
                if payload.get("success") is not True:
                    raise FetchError("北交所利润表接口未返回成功状态")
                response = payload["result"]
                pages = response["pages"]
                rows = response["data"]
                if type(pages) is not int or not page <= pages <= 4 or not isinstance(rows, list):
                    raise FetchError("北交所利润表分页格式异常")
                for row in rows:
                    if row["TRADE_MARKET_CODE"] != MARKET or parse_date(row["REPORT_DATE"]) != period:
                        raise FetchError("北交所利润表范围或报告期不一致")
                    result.append(
                        {
                            "股票代码": row["SECURITY_CODE"],
                            "公告日期": row["NOTICE_DATE"],
                            "净利润": row["PARENT_NETPROFIT"],
                        }
                    )
                if page == pages:
                    if len(result) != response["count"]:
                        raise FetchError("北交所利润表分页数量不一致")
                    return result
                time.sleep(0.5)
            except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as exc:
                raise FetchError("读取北交所利润表失败") from exc
    raise FetchError("北交所利润表没有完成采集")
