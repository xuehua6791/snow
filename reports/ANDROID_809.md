# Android 809 · 无 iFinD 的离线工作流

[私有安装包](https://valuecompass-android-download.biggergear4.chatgpt.site/ValueCompass-Android.apk?v=809) · [条件定义](../docs/STOCK_SELECTION.md) · [手动价格](../docs/THS_QUOTES.md)

原签名覆盖升级。809 未新增行情网络渠道。保留 808 内置 2026-12-11 腾讯历史行情及截至 2026-09-30 财报期的档案，手机可独立筛选和记录。真实同花顺 API 与自动同步尚未启用。

## 手机入口

1. 从价值榜进入[条件选股](android-809/filters.png)，选择预设、数量与行业去重。可先在价值榜限制板块。
2. 点[按研究分筛选](android-809/matches.png)，点个股查看原始证据或把显示名单[存入分组](android-809/group.png)。
3. 在分组中按相同条件重筛，或打开[同花顺收盘复盘](android-809/entry.png)，按日期分两次录入不复权收盘价。只存最近两次，数据只供本人复核。

## 2026-12-12 验证记录

- Linux 运行 uv run --locked pytest -q 通过 79 项，Starlette 测试客户端弃用提示 1 条。Ruff 通过。[功能提交的 GitHub Actions](https://github.com/xuehua6791/snow/actions/runs/48977663380) Linux 和 Windows 通过，用户电脑未测试。
- check-research.py 核对 APK 中 5,582 只证券、2,537 个研究分、3,045 只未评分。对源档案独立统计，均衡、盈利、低估值分别符合 469、314、283 只，行业去重后 78、75、76 只，均为历史筛选结果。未验证收益。
- Android 10 模拟器运行 mobile/android/tests/check-local-research.sh，合成测试通过阈值、否决、ST、缺值、数量、价格解析、重复与日期检查、两期滚动及区间涨跌。无测试价格写入安装档案。
- 390 dp 飞行模式覆盖安装。模拟器系统界面启动时提示无响应，等待后恢复。local-screen-smoke.py 通过默认条件 469 只、展示 10 只、保存分组并打开手动录入页。未在用户手机上实测，未用真实两期同花顺价格完成端到端复盘，无法离线验证节假日及报价真实性。
- APK v2/v3 签名通过，证书与 808 相同。SHA-256 为 cfb8e1fc9ea81935760340887e5dfdc2a23ae62a7000f1b5d73260285d691fec。
