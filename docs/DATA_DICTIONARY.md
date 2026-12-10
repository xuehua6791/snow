# 数据字典

## 关系实体和通用字段

| 实体 | 主键或约束 | 说明 |
| --- | --- | --- |
| security | 交易所.代码 | SH、SZ、BJ，保留前导零。代码前缀只用于检查输入，存在性来自导入 |
| source | 接口与适配器版本 | 例如 `akshare:stock_profit_sheet_by_report_em@1.20.76` |
| observation | 证券、来源、类别、自然键、修订号 | 原始字段 JSON、标准字段 JSON、内容哈希、报告或交易日、披露日期、来源更新日期、采集 UTC、口径和质量 |
| fetch_run | 自增 ID | 来源、类别、变体、尝试 UTC、获取 UTC、结果、行数、写入数、失败原因 |
| quality_check | 自增 ID，关联 fetch_run | 错误、缺失、重复、冲突、拒绝或采集异常的规则和细节 |

金额使用人民币元，股数使用股，单位价格使用元/股，百分比按小数比率存储，倍数不再换算。原始金额单位作为字段元数据保存。标准数值序列化为十进制字符串。缺失为 `null`。保留零和负数。Sina 未复权日线的收盘价为 CNY/share，成交量为股，成交额为元。

## AKShare 接口及行口径

| 类别 | 接口与关键参数 | 数据口径 |
| --- | --- | --- |
| profile、industry | `stock_profile_cninfo(symbol=代码)` | A 股简称、上市日期、所属市场、所属行业和主营业务。行业为当前快照。证券状态未证实 |
| price | `stock_zh_a_hist_sina(symbol=交易所小写加代码, adjust="")` | date、open、high、low、close、volume、amount。键包含复权类型。实际只采集不复权 |
| income | `stock_profit_sheet_by_report_em(symbol=交易所大写加代码)` | REPORT_DATE、NOTICE_DATE、UPDATE_DATE、CURRENCY；金额为元 |
| balance | `stock_balance_sheet_by_report_em`，证券参数同利润表 | 与财报同日的时点余额 |
| cashflow | `stock_cash_flow_sheet_by_report_em`，证券参数同利润表 | 年度或本年累计 |
| indicators | `stock_financial_analysis_indicator_em(symbol=代码.交易所, indicator="按报告期")` | 源加权 ROE、毛利率、净利率、资产负债率分别由 ROEJQ、XSMLL、XSJLL、ZCFZL 转为比率 |
| valuation | `stock_zh_valuation_baidu(symbol=代码, period="近一年")` | date/value；总市值原始亿元；PE(TTM)、PB 为倍数。来源计算口径独立 |
| dividend | `stock_dividend_cninfo(symbol=代码)` | 实施方案公告日期、除权日、报告时间、每十股派息和原文 |
| disclosure | `stock_individual_notice_report(symbol=代码, indicator="财务报告")` | 公告日期、标题、分类、来源 URL。公告与报告期尚无逐条认证匹配 |

财报收入、净利润、归母净利润、扣非归母净利润对应 `OPERATE_INCOME`、`NETPROFIT`、`PARENT_NETPROFIT`、`DEDUCT_PARENT_NETPROFIT`。总资产、总负债、总权益和归母净资产对应 `TOTAL_ASSETS`、`TOTAL_LIABILITIES`、`TOTAL_EQUITY`、`TOTAL_PARENT_EQUITY`。经营现金流与资本开支使用 `NETCASH_OPERATE`、`CONSTRUCT_LONG_ASSET`。其余源字段见 `backend/app/pipelines/normalize.py`，API 公开每个标准字段对应的 `original_field`、`original_unit` 和 `unit`。

年度期间与累计期间分别标记 `annual`、`cumulative`。余额为 `point_in_time`。本阶段未提取单季度或构建 TTM。披露日与观察日独立。初次历史导入不能恢复数据供应商已覆盖的原始版本；本地从首次观测起留存可见修订。
