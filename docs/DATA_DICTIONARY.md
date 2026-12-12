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

年度期间与累计期间分别标记 `annual`、`cumulative`。余额为 `point_in_time`。原基础报表未提取单季度或构建 TTM。市场研究榜另按下文计算滚动利润。披露日与观察日独立。初次历史导入不能恢复数据供应商已覆盖的原始版本；本地从首次观测起留存可见修订。

## 市场研究榜

只读接口 `GET /api/v1/market-research`。首次不传 board_id 时取最近一份，后续固定返回的 id 为 board_id，支持 scope（all、scored、unscored）、query（名称或代码）、offset、limit（1 至 100）。没有存档时返回 null。无法复现原档案前 100 条和总数或缺少对应名单时返回 409。原始 HTTP 接口 /market-pe 维持百分制，安卓包内部同名档案键读取导出后的千分制研究榜。

| 字段 | 含义 |
|---|---|
| id、method、universe_id | 源榜 ID、研究方法版本、采集开始时可见的证券名单 ID |
| trade_day、mode、period | 行情日、盘中或收盘、报告期 |
| captures.started_utc、earnings | 行情采集开始时间及各期利润来源、归档时间和 ID |
| universe_size、ranked、total、exclusions | 名单数、可比数、当前筛选命中数、按首个排除原因互斥计数 |
| entries[].security、rank、score、reason | 证券 ID、全榜名次、千分制研究分、入榜或未评分说明。未评分时 score 为 null，无名次，另有 reason_code |
| quality_percentile、value_percentile、peer_count、valuation_peers | 调整后的质量与低 PE 分位及对应样本数 |
| disclosed、quote_timestamp_shanghai、earnings_inputs | 初筛财报披露日、行情时间、与 earnings 顺序对应的归母利润和披露日期。金额单位元，ROE、净利率存比率 |

后续量化研究按 (id, method, security) 关联，同一轮翻页固定名单和方法版本。保留未评分及退市证券的历史记录，不把缺失当零。formal 为 false。12 月 12 日用 11 日档案重算的研究分不能视作 11 日已经发布的信号。用于回测前需另行记录实际生成和可用时间，核验历史成分、停复牌、复权和交易成本，并做样本外验证。

## 配对行情来源

以 captures.source 为准。ths-export:paired-cny-v1 保存声明来源的文件 SHA-256、原始不复权价格、总市值（元）和上海时间。ifind:date_sequence:close-shares-v1 记录 ths_close_price_stock 与 ths_total_shares_stock，采用价格乘股本估算市值，precision 为 day，quote_timestamp_shanghai 留空。tencent 前缀保留历史来源。各来源独立版本化，见[约束](THS_QUOTES.md)。

## 私有选股档案

data/selections/{ths-export 或 ifind}/YYYY-MM-DD.json 以来源和交易日区分，保留首份成功结果。captures 指向同花顺采集，rows 存候选的研究榜证据，selection.board_id 关联榜单。groups[].available 标记策略数据是否可用，picks[].close 单位元，streak 为连续入选期数，new 无可比前期时省略。review[].pct 为前期候选至本期未复权收盘涨跌百分数，缺价为 null。GET /api/v1/mobile/selections 要求 Bearer 配对，附最近至多 21 期同源 history，未配置或无档案返回 503。

### Android 分组手动收盘记录

本机私有偏好 thsManual1 按分组标识隔离，新建分组生成 UUID，旧分组使用名称和有序股票列表。每期 day 为用户声明的上海交易日，prices 为证券标识到不复权收盘价（元）的映射，正数且最多四位小数。两期任一缺失显示缺少对照。变化比例 = (后价 − 前价) ÷ 前价 × 100%，四舍五入至两位。未计现金分红、送转、费用、停牌或调仓，不能作为收益回测。
