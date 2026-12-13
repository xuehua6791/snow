# 项目状态

最新交接见 [Codex 接手入口](../CODEX_HANDOVER.md) 和 [下一步任务](FUTURE_TASKS.md)。下文包含各阶段历史覆盖，Android 809 的数据以 [809 验证报告](../reports/ANDROID_809.md) 为准。

集成分支 `codex/valuecompass-build` 已推进至 V0.9 收盘与分组候选，SQLite 最新迁移 `0008`。V0.1 独立保存在 [PR #1](https://github.com/xuehua6791/snow/pull/1)，后续工作保存在 [PR #2](https://github.com/xuehua6791/snow/pull/2)。V0.8 是通向 V1.0 的间迭代刻度。

- 手机端可导入代码/CSV、保存分组、指定评测数量、续跑并查询评分证据。全市场财报初筛与正式价值榜各自呈现真实覆盖。
- 市场 PE 观察已经实测。同日价格和总市值验证 5,582 只，匹配三个报告期的利润 5,222 只，2,316 只通过财报和同行可比条件进入候选排序。详细研究样本扩至 8 只，6 只取得暂定综合分。
- Windows GitHub 托管机通过原生 PowerShell 启动与核心测试。移动 Chromium 已检查 PWA，实机安装单列。
- Android 0.8.0-android.2 已接入沪深京档案搜索、研究分降序榜、指数成分/板块/ST 筛选与配对主动评测。在线评测需私有 HTTPS 研究服务。当前范围和 V1.0 差距见 [市场研究版验收](../reports/ANDROID_MARKET_RESEARCH.md)。
- 应用具备可选监督交易日更新进程和独立 SQLite 备份恢复。云端预览只用于当前任务，未作为常驻运行环境。

- 2026-12-11 收盘配对行情覆盖 5,582 只，收盘研究榜 2,537 只（北交所 203 只）。同花顺真实 63 股分组导入与批量接口已验证，安卓 803 加入原生分组。正式详评覆盖 0.11%，未发布。见 [V0.9 验收记录](../reports/V0.9_CLOSE_AND_GROUPS.md)。
- Web 与 PWA 已建立统一浅深主题和移动端组件。四种手机宽度及桌面已在 Chromium 验证。见 [界面验收](design/UI_ACCEPTANCE.md) 与 [第三方设计及量化参考](design/THIRD_PARTY_REFERENCES.md)。
- Android 804 已将底部导航、数据卡片与系统浅深主题落实到原生 APK。沿用 803 签名和收盘数据档案。见 [安装入口及 Android 验证记录](../reports/ANDROID_NATIVE_UI_804.md)。
- 2026-12-12 [Android 805 与网页](../reports/ANDROID_805_RESEARCH.md) 以千分制显示研究优先级，列出收盘档案内 5,582 只证券。2,537 只可查入榜依据，3,045 只列明未评分原因。新增只读接口及[后续量化研究的数据约束](DATA_DICTIONARY.md#市场研究榜)。本次没有上线交易信号。

V1.0 尚未发布。待补正式详评覆盖、长期私有运行、历史数据和样本外校准、安卓实体手机在线验收。接续见 [开发任务流](EXECUTION_PLAN.md)、[V0.8 验证记录](../reports/V0.8_MARKET_COVERAGE.md) 和 [V0.7 集成报告](../reports/INTEGRATED_CANDIDATE.md)。

## Android 806

长高电气的入榜说明已在 Android 模拟器核对。新配对行情默认采用同花顺文件，iFinD 只读日线接口等待免费权限与真实样本验证。无新文件时暂停本批更新。详见 [接入说明](THS_QUOTES.md) 和 [806 报告](../reports/ANDROID_806.md)。未接入券商或自动交易。

## Android 807

[选股研究](STOCK_SELECTION.md)首次使用离线收盘档案生成四组候选。原数据及评分不变。未验证收益，不作为实时信号。详见 [807 验收记录](../reports/ANDROID_807.md)。

## Android 808

[交易日选股同步](../reports/ANDROID_808.md)已开发。用户只接受同花顺新行情，暂时保留原离线榜。仅有普通 App，尚无核实的免费接口权限、合规全量文件或常驻私有服务。下一步需用真实授权数据验证连续两个交易日及手机配对。不得提交账户信息、原始行情、授权令牌或手机配对密钥。

## Android 809

用户暂无 iFinD 接口。保留同花顺专用新行情约束。可用[离线条件选股与分组手动复盘](../reports/ANDROID_809.md)，未把手动数据并入全市场榜。后续若获得免费合法数据，再验收自动采集与连续交易日对比。个人账户及资产与离线筛选无关。
