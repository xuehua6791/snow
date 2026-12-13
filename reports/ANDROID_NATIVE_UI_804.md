# 价值罗盘 Android 原生界面 804

## 本次交付

803 的 Android 界面和先前的 Vue Web/PWA 是两个客户端。804 将同一套信息层级落实到 Android 原生界面。底部导航保留价值榜、公司数据、分组和已存评测四个入口。主页以市场快照为先，展示收盘日期、报告期、可比候选、行情覆盖和匹配利润。搜索与分组使用一致的原生输入框。评测详情优先展示综合分、企业质量、估值、置信状态和风险，保留简评、数据获取和分项依据。夜间颜色跟随 Android 系统设置。

离线数据继续使用 2026-12-11 已核验的收盘档案。应用包名和签名证书沿用 803，最低 Android 8.0。评分公式、权重、风险否决、行情数据和联网策略保持原样。

- 版本 `0.8.0-android.4`，版本号 `804`。
- 安装包 SHA-256 `1b9d7499d7945320b2aeba82fe8e1a8d55a319f710dff383d9906d0361a534cf`。
- 私人安装入口 [价值罗盘 Android](https://valuecompass-android-download.biggergear4.chatgpt.site/ValueCompass-Android.apk?v=804)。

已安装 803 的手机可直接覆盖升级。打开后，屏幕底部应有「价值榜」「公司数据」「分组」「已存评测」四个入口。在安卓应用信息中可核对版本为 `0.8.0-android.4`。2026-12-12 复核时发现聊天共享目录的无版本号副本仍为 803，已同步到 804。共享目录中的两个 804 文件与私人下载页的发布文件 SHA-256 一致。

## 验证

- 使用现有脚本编译、对齐并签名。APK 的 v2 和 v3 签名验证通过，803 和 804 证书 SHA-256 相同。
- Android 10（API 29）模拟器先安装 803，再以覆盖方式安装 804。包管理器确认版本号 804。
- 2026-12-12 在新建的 API 29 模拟器上安装共享文件中的 804，运行 360、375、390、430 dp 四种宽度与浅深两种主题，共 8 组通过。每组验证了标题栏颜色、可比候选 2,537、行情覆盖 5,582、匹配利润 5,580 和四个导航入口。导航按钮各自至少 48 × 48 dp，互不重叠。见 [浅色价值榜](native-ui-804/native-board-390-light.png) 和 [深色价值榜](native-ui-804/native-board-390-dark.png)。
- 断网回归通过行情研究分、科创板、北交所、ST 筛选、沪深京证券搜索、主动快照初评和已存评分。见 [价值榜](native-ui-804/native-board-390-light.png) 与 [评测详情](native-ui-804/native-rating-390.png)。
- 断网分组测试通过两只股票与一条重复项的导入、去重、本机保存、批量初评与打开单股详情。
- 12 组主要文字与背景配色的最低计算对比度为 5.76∶1。
- 2026-12-12 复跑 Pytest 52 项和 Vitest 2 项均通过，Ruff、Vue 类型检查和 Vite 生产构建通过。Pytest 有一条 Starlette TestClient 弃用提示。原生界面源码提交 [821b458](https://github.com/xuehua6791/snow/commit/821b458f2fc2cae47c09017b765713952ba84abd) 的 [Linux 与 Windows 流程](https://github.com/xuehua6791/snow/actions/runs/48815072252) 通过。
- Android 实体机及 Android 15 系统栏适配本轮未做实机验证。

## 复测方法

在隔离的 Android 10 模拟器上安装 804 并开启飞行模式。使用仓库根目录运行下列命令，确保 `adb` 在 PATH 内。此版本的测试期望 2026-12-11 的收盘快照。分组测试会在模拟器内创建一个测试分组。

```bash
adb shell wm density 160
adb shell wm size 390x844
python3 mobile/android/tests/offline-smoke.py
python3 mobile/android/tests/group-smoke.py
```

布局测试单独运行。测试使用的 API 29 镜像限制了夜间模式切换，需在支持 `adb root` 的测试模拟器上执行。安装和使用应用无需 root。

```bash
adb root
adb wait-for-device
VC_ANDROID_LAYOUT_OUTPUT=/tmp/vc-804 python3 mobile/android/tests/layout-smoke.py
```

脚本读取系统夜间设置，并从应用标题栏右侧取样核对浅色 `#FFFFFF` 和深色 `#17222F`。测试结束时恢复运行前的显示尺寸、密度和夜间设置。
