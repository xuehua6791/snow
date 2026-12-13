# ValueCompass · 价值罗盘

**接续开发请先读 [Codex 交接首页](CODEX_HANDOVER.md)**。当前安卓开发成果在 `codex/valuecompass-build` 分支，详见 [项目状态](docs/PROJECT_STATE.md)。

个人 A 股企业基本面研究基础工程。V0.1 提供真实数据采集、可追溯财报、基础指标和验证页面。当前阶段的证据与限制见 [验收报告](reports/V0.1_FOUNDATION_REPORT.md)。

Web 与 PWA 的前端规范、视觉证据和复测说明见 [设计系统](docs/design/DESIGN_SYSTEM.md) 与 [界面验收](docs/design/UI_ACCEPTANCE.md)。

## 安装与启动

准备 [uv](https://docs.astral.sh/uv/getting-started/installation/)、Python 3.12 和 Node.js 22.12+ 或 24 LTS。从 GitHub 克隆后，在 VS Code 中打开仓库根目录。可将 `.env.example` 复制为 `.env` 并按需调整。默认无需配置。

Linux

```bash
./scripts/start-linux.sh
```

Windows PowerShell

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start-windows.ps1
```

启动脚本安装锁定依赖、构建 Vue、迁移数据库并启动服务。打开 [本机界面](http://127.0.0.1:3000/) 或 [API 文档](http://127.0.0.1:3000/docs)。初次运行数据库为空。默认 SQLite 文件和缓存位于本机 `data/`。

## 导入真实数据

在仓库根目录运行以下命令初始化数据库，再从 `backend/` 运行采集器。

```text
uv run --locked alembic -c backend/alembic.ini upgrade head
cd backend
uv run --locked python -m app.pipelines.ingest 000786 600206 603960 600103 --full
```

默认采集从当前年往前五年的年初至今天的数据。使用 `--start 2021-01-01 --end 2026-12-10` 固定范围，`--refresh` 跳过缓存，`--only profile price income` 限制类别。省略 `--full` 时日行情与公告使用带 14 日重叠的增量窗口。财报 API 返回整段历史，导入器按范围筛选并检查修订。某类失败后采集继续，进程以非零退出并输出逐来源 JSON。先查页面的最后成功时间和失败原因再使用数据。失败更新保留已有快照。

## 测试

在仓库根目录执行以下命令。

```text
uv sync --locked --python 3.12
uv run --locked ruff check backend scripts/verify-official.py
uv run --locked pytest
uv run --locked alembic -c backend/alembic.ini upgrade head
uv run --locked alembic -c backend/alembic.ini check
npm --prefix frontend ci
npm --prefix frontend test
npm --prefix frontend run build
```

单元测试与 SQLite 集成测试使用明确标记的模拟数据。联网验收与 Chromium 检查单独执行，详细命令见 [测试报告](reports/TEST_EXECUTION.md)。Windows 启动脚本请在修复后的实体 Windows 电脑补测。

## 手机访问

默认只监听 `127.0.0.1`。同一可信局域网内，可将 `.env` 的 `VC_HOST` 改为主机的局域网 IP，用手机访问该 IP 的端口 3000。将系统防火墙限制在可信网段。应用目前无用户鉴权，使用后恢复回环地址。不要配置路由器端口转发或将它公开到互联网。

继续开发时先读 [AGENTS](AGENTS.md)、[项目状态](docs/PROJECT_STATE.md) 和 [架构](docs/ARCHITECTURE.md)。V0.2 接续条件见 [评级设计](docs/RATING_DESIGN.md)。

## Android 离线安装包

在 Android 8.0 或更新的手机安装签名 APK，从桌面点「价值罗盘」。应用内可以搜索随包收录的公司、查看财报和已存评测、筛选市场研究榜，并粘贴股票代码保存分组和离线初评。打开同花顺分享链接需要联网，在线详评需要配对私有 HTTPS 研究服务。当前版本为 [Android 809](reports/ANDROID_809.md)，底部「选股」可查看[四种选股角度](docs/STOCK_SELECTION.md)，可直接覆盖升级。打开「价值榜 → 全部」可翻到名单末页，点击任意股票查看评分依据或未评分原因。

Android 版使用系统原生界面。使用 Linux、JDK 21、Android SDK Platform 35 和 Build Tools 35.0.0 打包。先准备已迁移且有真实研究记录的本地数据库、别名为 `valuecompass` 的签名密钥和密码文件。设置 `JAVA_HOME`、`ANDROID_HOME`、`VC_ANDROID_KEYSTORE` 和 `VC_ANDROID_KEYSTORE_PASSWORD_FILE`。从仓库根目录运行以下命令，替换示例中的本地输出路径。

```bash
uv run --locked python scripts/export-android-snapshot.py /tmp/valuecompass/snapshot.json
./mobile/android/build.sh /tmp/valuecompass/snapshot.json /tmp/valuecompass/ValueCompass-Android.apk
```

升级需使用原签名身份并提高版本号。将密钥与密码保存在 Git 工作树之外。打包范围与验证记录见 [Android 验证报告](reports/ANDROID_OFFLINE.md)。

## 研究工作台与手机入口

当前开发候选在 `codex/valuecompass-build`，可用 `git clone --branch codex/valuecompass-build https://github.com/xuehua6791/snow.git` 获取。提交及阶段限制见 [项目状态](docs/PROJECT_STATE.md)。

在首页选「批量评测」，粘贴代码或导入 CSV，预览后保存分组。可以勾选股票并指定数量，评测结束后点证券名称查看分项依据与简评。已有批量任务可以恢复，未采集到的证券明确显示数据缺失。同花顺公开分组分享链接可粘贴到相同导入框中。

在支持 PWA 的安卓浏览器中，可使用浏览器菜单的「安装应用」或「添加到主屏幕」。需要可信 HTTPS 来源。桌面快捷方式默认进入批量评测页。离线仅提供界面框架及状态提醒，研究数据仍通过已认证或本地服务读取。

## 价值榜、日常更新与备份

启动服务后选择「价值榜」，可分别查阅已发布榜、覆盖不足时的研究预览，以及独立的财报初筛。当前全市场名单已核验，详细估值覆盖仍不足。可从 `backend/` 执行以下命令。

```text
uv run --locked python -m app.pipelines.market universe
uv run --locked python -m app.pipelines.market screen --period 2026-09-30
uv run --locked python -m app.pipelines.market board
uv run --locked python -m app.pipelines.daily --budget 12
uv run --locked python -m app.pipelines.daily --watch --budget 12
```

将报告期改为需要核查的已结束标准季度。常驻模式每五分钟检查交易日，上海时间 17:00 后才处理当日。数据刷新按运行预算和关注分组优先级推进。只有足够当日数据覆盖的榜单才发布。临时云端预览的生命周期受环境控制。

可选设置 `VC_LOCAL_MODEL` 为已经在本机 Ollama 安装的模型名称。系统仅向回环端口发送已有评分的指标键和分数；默认使用无需模型的规则摘要。异常时继续使用规则摘要。

备份到一个尚不存在的路径，再从备份恢复到一个新路径。可以先用新路径启动验证，再调整 `VC_DATABASE_URL`。

```text
uv run --locked python -m app.pipelines.backup ../data/backup.sqlite3
uv run --locked python -m app.pipelines.backup ../data/restored.sqlite3 --source ../data/backup.sqlite3
```

完整的回归证据、实测和未完成项见 [集成候选报告](reports/INTEGRATED_CANDIDATE.md)。公网使用需单独部署认证和持久储存。

## 同交易日 PE 研究观察

V0.8 开发候选增加了腾讯带时间戳的行情与总市值配对，以及东方财富批量归母净利润归档。前端「价值榜 → 市场 PE 观察」单独展示普通候选与归因证据，按同业 ROE/净利率分位与低 PE 分位排序。这个观察与原有完整价值榜的评分口径分开。

新配对行情默认读取同花顺规范文件，无文件时本批更新会停止。请先阅读[渠道配置与授权限制](docs/THS_QUOTES.md)。在 `backend/` 完成报告期初筛后，按顺序运行以下命令。利润归档需要先于行情抓取完成。

```text
uv run --locked python -m app.pipelines.market universe
uv run --locked python -m app.pipelines.market screen --period 2026-09-30
uv run --locked python -m app.pipelines.breadth profit --period 2026-09-30
uv run --locked python -m app.pipelines.quotes intraday
uv run --locked python -m app.pipelines.breadth rank --period 2026-09-30
```

收盘后模式使用 `quotes close` 与 `breadth rank --mode close`，仅在上海时间 17:00 后抓取当日时间戳满足收盘要求的行情。正式榜仍按完整覆盖门槛发布。运行 `daily` 会接续这套采集。在常驻设备上可设置 `VC_RUN_DAILY_WORKER=true` 启动受应用监护的交易日工作进程，`VC_DAILY_WORKER_BUDGET` 控制逐股采集数量。默认关闭。可用 `/api/v1/operations/status` 查看进程开关和最近更新结果。

本次真实行情、利润匹配、Windows 托管验证和移动浏览器证据见 [V0.8 验证记录](reports/V0.8_MARKET_COVERAGE.md)。

## Android 全市场搜索与主动评测

Android 构建包内置最新可核验沪深京 A 股名单和收盘研究快照。搜索支持代码与名称，价值榜按研究分降序，按同分证券代码排序。可以叠加交易板块与上证指数实际成分范围。ST 独立查看，缺少可比研究分的范围显示未评分证券。榜单研究分用于初筛，与个股综合评测的规则不同。

点击「主动评测」。先用已披露的随包资料查看适用的快照初评。新财报与正式规则的个股评测需要配对自己的研究服务，应用会显示采集结果及评分覆盖。APK 本身未预设服务地址。

在持续运行的 Linux 或 Windows 设备上完成迁移并刷新上市名单。在项目根目录的 `.env` 配置自行生成的随机 `VC_MOBILE_TOKEN`。启动仅移动端接口的本地进程。

```text
cd backend
uv run --locked python -m app.pipelines.market universe
uv run --locked python -m app.mobile_server
```

该进程默认只在 `127.0.0.1:3001` 提供带密钥的名单、选股及评测端点。用已有私有 HTTPS 入口连接此端口。手机在「公司数据 → 连接研究服务」填写 HTTPS 根地址和密钥。默认密钥仅在当前 App 会话中使用，勾选记住后由 Android Keystore 保护，评测快照可在手机上保存。后台更新需保持服务进程运行。发行记录见 [Android 市场研究版验收](reports/ANDROID_MARKET_RESEARCH.md)。

## 同花顺分组与收盘研究

在安卓的「分组 → 导入分组」粘贴同花顺公开分组的完整链接，保留 `#` 及后面内容。确认证券数量后保存到手机，可选择按原顺序取前多少只进行批量初评。配对研究服务后可按该服务的已入库数据运行详细批量评测。网页研究工作台也支持相同格式的公开分组链接。

收盘任务在上海时间 17:00 后运行。完成且覆盖相同证券的收盘行情可同日复用。允许部分或失败任务在 15 和 45 分钟后重试，最多三次。首次真实覆盖、正式榜发布门槛与剩余限制见 [V0.9 验收记录](reports/V0.9_CLOSE_AND_GROUPS.md)。

### Android 808 选股同步

未部署私有服务可直接看离线档案。启用前阅读[同花顺授权与导入限制](docs/THS_QUOTES.md)及[操作与验证记录](reports/ANDROID_808.md)。仅在一台常驻设备上运行一个每日任务进程。由移动服务负责时在本机 .env 设置 VC_RUN_DAILY_WORKER=true，并保持 VC_QUOTE_PROVIDER=ths，按前述步骤启动 app.mobile_server。仅导入本人有权使用的当日全市场文件。公开 GitHub Actions 只做测试。无可用来源时不会生成新榜。

### 无 iFinD 时使用 Android 809

「价值榜 → 条件选股」在已评分档案内按多个财务条件筛选。先调整板块范围，再选预设或自填条件，点击「按研究分筛选 → 保存展示名单到分组」。也可以在已导入的同花顺分组内点击「组内条件选股」。[筛选规则](docs/STOCK_SELECTION.md)列明了范围与默认阈值。

「分组 → 选择分组 → 同花顺收盘复盘」支持[录入同花顺不复权价格](docs/THS_QUOTES.md)。仅存手机本机最近两次手动记录。此流程无需注册、配对或购买服务，不会更新内置市场档案。
