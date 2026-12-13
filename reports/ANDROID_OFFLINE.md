# 价值罗盘 Android 离线版验证

## 交付范围

安装包版本 `0.8.0-android.1`，应用标识 `org.valuecompass.research`，最低 Android 8.0。Android 原生界面从安装包读取档案。清单未申请联网和存储权限，数据只读。

档案使用 2026-12-11 交易日的盘中数据，包含 8 家公开样本的已入库资料、财报、指标及可获取的评测。市场 PE 观察的 2,316 只可比候选中，应用展示前 100 名及计算依据。各口径和行情覆盖见 [V0.8 市场覆盖报告](V0.8_MARKET_COVERAGE.md)。

手机端更新数据需安装更新的快照包。分组导入、新评测、同花顺链接和自动抓取未接入此离线版本。

## 实测

| 检查 | 结果 |
| --- | --- |
| 后端回归与 Ruff | 46 项通过，Ruff 通过 |
| 前端 Vitest | 2 项通过 |
| APK 打包与签名 | Android SDK 35 打包成功，签名 v2/v3 和 ZIP 对齐验证通过 |
| Android 10 模拟器飞行模式 | 390 × 780 屏幕安装并启动，打开榜单明细、搜索北新建材、查看 2025 年报与指标、打开已存评测和研究简评，全部通过 |

初版 WebView 封装在 Android 10 的系统 WebView 74 出现空白页面，安装包随后改为原生 Android 界面。实体手机未运行测试。

APK 不包含原始数据库、缓存、用户分组、密钥或签名证书的私钥。源码、构建脚本与验证方法见 [Android 离线安装包](../README.md#android-离线安装包)。

在 `f736ad3` 提交上运行本报告同版本 APK 的端到端测试。先在专用 Android 10 测试设备开启飞行模式，使用 390 × 780 的 160 dpi 屏幕配置。

```bash
adb install --no-incremental -r ValueCompass-Android.apk
python mobile/android/tests/offline-smoke.py
```
