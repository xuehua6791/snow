# 价值罗盘 Android 离线版验证

## 交付范围

安装包版本 `0.8.0-android.1`，应用标识 `org.valuecompass.research`，最低 Android 8.0。安卓启动器打开本地 WebView，直接读取包内 Vue 页面和研究档案。清单未申请联网和存储权限，页面只读。

档案使用 2026-12-11 交易日的盘中数据，包含 8 家公开样本的已入库资料、财报、指标及可获取的评测。市场 PE 观察的 2,316 只可比候选中，安装包提供前 100 名及计算依据。财报初筛单独展示。各口径和行情覆盖见 [V0.8 市场覆盖报告](V0.8_MARKET_COVERAGE.md)。

手机端更新数据需安装更新的快照包。分组导入、新评测、同花顺链接和自动抓取未接入此离线版本。

## 实测

| 检查 | 结果 |
| --- | --- |
| 后端回归与 Ruff | 46 项通过，Ruff 通过 |
| 前端 Vitest | 2 项通过 |
| APK 打包与签名 | Android SDK 35 打包成功，签名 v2/v3 和 ZIP 对齐验证通过 |
| 390 px Chromium 离线交互 | 从 APK 解包测试，北新建材检索、报告期切换、市场 PE 计算依据和已存评测通过，页面未请求外部资源 |

APK 不包含原始数据库、缓存、用户分组、密钥或签名证书的私钥。源码、构建脚本与验证方法见 [Android 离线安装包](../README.md#android-离线安装包)。

从任意已签名的同版本 APK 解包并复测界面。

```bash
unzip -q ValueCompass-Android.apk 'assets/www/*' -d /tmp/vc-apk-test
VC_CHROMIUM=/usr/bin/chromium node frontend/tests/android-archive-smoke.mjs /tmp/vc-apk-test/assets/www
```
