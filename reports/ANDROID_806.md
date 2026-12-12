# 价值罗盘 806 · 入榜原因与行情切换

[私有下载](https://valuecompass-android-download.biggergear4.chatgpt.site/ValueCompass-Android.apk?v=806) · [长高电气](android-806/reason.png) · [指标与来源](android-806/facts.png) · [计算依据](android-806/evidence.png) · [网页](android-806/web.png)

Android 8.0 及以上，0.8.0-android.6，版本号 806。SHA-256 为 `e5c90cc9a7f43b055d5acc89a1140c7191d30c6645d3f506b1e690baf0637014`。

## 手机实测

Android 10 模拟器在 805 基础上覆盖安装 806。390 dp 飞行模式下从价值榜打开第 6 名长高电气，核对 980.68 分、质量 99 分位（50 家）、低市盈率 96.67 分位（45 家）。总市值 72.21 亿元与近四季归母净利约 7.62 亿元分列，展开查看原始金额和三期披露日，收起后回到简明说明。完整金额之比约为 9.48 倍。未更改分数和权重。只用于安排核查顺序，量化研究不调用交易接口。

## 行情可用性

- 本包仍为 2026-12-11 腾讯行情，财报来自东方财富等原有渠道。分组分享只导入名单。没有接入同花顺账户、实时推送或双向同步。
- 2026-12-12 云端请求同花顺 stockpage.10jqka.com.cn 的 002452、600519、920002 三个公开页面均返回 HTTP 403，q.10jqka.com.cn 首页 HTTP 200 但响应体为空，未通过此途径取得行情。未绕过限制。
- [官方数据接口示例](https://quantapi.51ifind.com/gwstatic/static/ds_web/quantapi-web/example.html)可读。已实现[文件输入及可选 iFinD 日线适配](../docs/THS_QUOTES.md)。新配对行情默认等候同花顺规范文件。缺文件时停止本批采集，旧快照保持原日期和来源。
- 未收到真实同花顺行情文件或免费接口授权。文件解析和接口均用模拟数据测试，没有验证真实响应格式、单位、沪深京覆盖率或更新延迟。未请求付费服务。iFinD 需进一步核实股数口径及多类别股本估值差异。

## 验证记录

- 签名 v2 和 v3 有效，证书与 805 一致。安装包、私有部署归档和共享副本摘要一致。执行 mobile/android/tests/check-research.py 验证全部 5,582 只证券、2,537 个分数和 3,045 个未评分原因。
- Linux 运行 Pytest 71 项、Vitest 3 项通过，Ruff、Vue 类型检查和 Vite 构建通过。Starlette 测试客户端仍有一条弃用警告。
- 隔离数据库执行 frontend/tests/design-smoke.mjs，Chromium 360、375、390、430、1440 像素各浅深两种配色共十组通过。用户手机及维修中的 Windows 电脑未实测。
- 复测安卓详情可在安装本版的独立模拟器开启飞行模式，令 adb 在 PATH，运行 python3 mobile/android/tests/reason-smoke.py。原生截图来自本轮 806 改版过程，后续补充日线及来源判断，未用虚构的同花顺数据替换截图。
