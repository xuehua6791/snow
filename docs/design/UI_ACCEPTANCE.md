# Web 界面验收

2026-12-11 在云端 Linux 使用 Chromium 和本地 FastAPI 生产构建运行。测试数据库为已核验 12 月 11 日收盘归档的隔离副本。截图中的行情日期、股票名称、分数和数据覆盖来自该数据库。

## 本次结果

| 项目 | 实测结果 |
| --- | --- |
| 响应式渲染 | 360、375、390、430 × 844 px 以及 1440 × 1000 px，分别运行浅色与深色。10 种组合均通过价值榜、公司数据与已存评测渲染 |
| 布局与内容 | 各页无意外横向滚动。底栏和侧栏入口达到 44×44 CSS px。市场数值保持在本列单行显示。中文长名称和数据来源允许换行 |
| 浏览器交互 | 正常搜索北新建材，显示不复权价格图、切换报告期。可展开企业质量明细和市场证据、用 Escape 关闭评分口径对话框并回到触发按钮 |
| 分组和离线 | 在数据库副本导入两只证券和一个重复项，验证去重、保存和批量评测，保留缺失分数。断网时显示离线信息并禁用导入。重新加载后仍保留用户主题 |
| 文字对比 | 浅深两套主题各测 10 组主要文字与背景组合，最低 5.65∶1 |
| 自动化与构建 | Pytest 52 项通过，Vitest 2 项通过，Ruff 检查和 Vue 类型检查及 Vite 生产构建通过。Pytest 输出 1 条已有的 Starlette TestClient 弃用提示 |
| 资源 | 首屏公共 JS 约 35.0 kB gzip，公共 CSS 约 3.6 kB gzip；整个股价图表分包约 165.9 kB gzip，在公司图表需要时加载 |

## 视觉审查与修正

按 Impeccable 的 critique 方法检查视觉层级、认知负担、边界状态与移动触控。首屏保留收盘标记、财报期、覆盖数据与研究分。完整依据通过折叠区保留。评测优先展示综合分、企业质量和估值，然后注明统计周期及风险；原有缺失、暂定、风险否决与来源仍可辨识。检查 390 px 画面时发现全局字段网格挤窄市场数字，已独立定义市场摘要列，并增加浏览器断言验证数字保持单行且位于列内。

Chromium 界面截图见 [四种手机尺寸与桌面存档](../../reports/ui-foundation/)。可直接查看 [手机价值榜](../../reports/ui-foundation/board-390-light.png)、[手机公司数据](../../reports/ui-foundation/company-390-light.png)、[手机深色评测](../../reports/ui-foundation/rating-390-dark.png) 和 [桌面深色价值榜](../../reports/ui-foundation/board-1440-dark.png)。

## 复测方法

在仓库根目录运行 `npm --prefix frontend ci` 和 `npm --prefix frontend run build`。用本地启动脚本启动 FastAPI，配置包含正式榜或研究预览评分、市场快照及北新建材行情和多个财报期的已验证数据库。请用隔离副本启用分组写入回归。

```bash
VC_UI_TEST_URL=http://127.0.0.1:3000/ \
VC_CHROMIUM=/usr/bin/chromium \
VC_UI_WRITE_TESTS=1 \
node frontend/tests/design-smoke.mjs
```

也可用 `cd frontend && npx playwright install chromium` 安装 Playwright 的 Chromium，运行时省略 `VC_CHROMIUM`。省略 `VC_UI_WRITE_TESTS` 可运行只读检查。通过 `VC_UI_SCREENSHOTS` 可将截图输出到仓库以外。现有功能回归命令见 [README](../../README.md#测试)。

## 验收范围

本轮验证实际 Chromium 渲染，手机尺寸由浏览器模拟。Android 实机、iOS Safari、系统级屏幕阅读器、低端 Android 真机性能和弱网耗时本轮未测。离线检查覆盖已打开的研究工作台，首次断网加载仍依赖此前缓存的页面和资源。安卓安装版独立发布，见 [原生 804 界面验收](../../reports/ANDROID_NATIVE_UI_804.md)。市场覆盖、正式榜、长期更新与历史回测仍按原有业务验收条件执行。
