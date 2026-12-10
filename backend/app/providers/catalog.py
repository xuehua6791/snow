from datetime import date

from app.providers.base import Call

STATEMENTS = {
    "income": "stock_profit_sheet_by_report_em",
    "balance": "stock_balance_sheet_by_report_em",
    "cashflow": "stock_cash_flow_sheet_by_report_em",
    "indicators": "stock_financial_analysis_indicator_em",
}
DATASETS = (
    "profile",
    "industry",
    "price",
    "income",
    "balance",
    "cashflow",
    "indicators",
    "valuation",
    "dividend",
    "disclosure",
)


def calls(security: str, start: date, end: date, price_start: date, notice_start: date) -> list[Call]:
    exchange, code = security.split(".")
    em_symbol = f"{exchange}{code}"
    days = {"start_date": price_start.strftime("%Y%m%d"), "end_date": end.strftime("%Y%m%d")}
    results = [
        Call("profile", "巨潮资讯", "stock_profile_cninfo", {"symbol": code}),
        Call(
            "price",
            "新浪财经",
            "stock_zh_a_hist_sina",
            {
                "symbol": em_symbol.lower(),
                **days,
                "adjust": "",
            },
            "unadjusted",
        ),
    ]
    for dataset, function in STATEMENTS.items():
        args = {"symbol": em_symbol}
        if dataset == "indicators":
            args = {"symbol": f"{code}.{exchange}", "indicator": "按报告期"}
        results.append(Call(dataset, "东方财富", function, args))
    results.extend(
        [
            Call(
                "valuation",
                "百度股市通",
                "stock_zh_valuation_baidu",
                {"symbol": code, "indicator": label, "period": "近一年"},
                metric,
            )
            for metric, label in (("pe_ttm", "市盈率(TTM)"), ("pb", "市净率"), ("market_cap", "总市值"))
        ]
    )
    results.extend(
        [
            Call("dividend", "巨潮资讯", "stock_dividend_cninfo", {"symbol": code}),
            Call(
                "disclosure",
                "东方财富",
                "stock_individual_notice_report",
                {
                    "symbol": code,
                    "indicator": "财务报告",
                    "start_date": max(start, notice_start).strftime("%Y%m%d"),
                    "end_date": days["end_date"],
                },
            ),
        ]
    )
    return results
