# 项目状态

集成分支 `codex/valuecompass-build` 已推进至 `0.8.0-dev` 补强候选，SQLite 最新迁移 `0008`。V0.1 独立保存在 [PR #1](https://github.com/xuehua6791/snow/pull/1)，后续工作保存在 [PR #2](https://github.com/xuehua6791/snow/pull/2)。V0.8 是通向 V1.0 的间迭代刻度。

- 手机端可导入代码/CSV、保存分组、指定评测数量、续跑并查询评分证据。全市场财报初筛与正式价值榜各自呈现真实覆盖。
- 市场 PE 观察已经实测。同日价格和总市值验证 5,582 只，匹配三个报告期的利润 5,222 只，2,316 只通过财报和同行可比条件进入候选排序。详细研究样本扩至 8 只，6 只取得暂定综合分。
- Windows GitHub 托管机通过原生 PowerShell 启动与核心测试。移动 Chromium 已检查 PWA，实机安装单列。
- Android 0.8.0-android.2 已接入沪深京档案搜索、研究分降序榜、指数成分/板块/ST 筛选与配对主动评测。在线评测需私有 HTTPS 研究服务。当前范围和 V1.0 差距见 [市场研究版验收](../reports/ANDROID_MARKET_RESEARCH.md)。
- 应用具备可选监督交易日更新进程和独立 SQLite 备份恢复。云端预览只用于当前任务，未作为常驻运行环境。

V1.0 尚未发布。待继续验证同日收盘后的实际全量采集、正式详细价值榜、历史时点回测、同花顺分组分享链接和安卓实机。评分仍需样本外验证。接续见 [开发任务流](EXECUTION_PLAN.md)、[V0.8 验证记录](../reports/V0.8_MARKET_COVERAGE.md) 和 [V0.7 集成报告](../reports/INTEGRATED_CANDIDATE.md)。
