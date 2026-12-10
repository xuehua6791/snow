# V0.1 测试执行报告

执行环境为 2026-12-10 Codex Cloud Linux、Python 3.12.14、Node.js 24.22.3、npm 11.19.1、Chromium 156。实际使用 AKShare 1.20.76、Pandas 2.3.3、NumPy 2.4.3。锁定依赖见仓库。

| 类别 | 检查 | 结果 |
| --- | --- | --- |
| 静态检查 | Ruff、Linux 脚本 Bash 语法 | 通过 |
| Python 单元 | 标准化、日期、单位、公式、异常、超时重试与缓存 | 16/16 通过 |
| Python 集成 | SQLite Alembic 升降迁移、时点判断、并发幂等、API 参数与失败隔离 | 6/6 通过 |
| Vue 单元 | Vitest 格式化、缺失、零、负值、时区 | 2/2 通过 |
| 构建与启动 | TypeScript 检查、Vite 构建、干净 Git 检出运行 Linux 启动脚本、SQLite 自动迁移、初次空库查询与 HTTP 健康检查 | 通过 |
| Chromium | 360×800、390×844、1280×900。搜索、财报期切换、完整度、失败历史、横向溢出 | 3/3 通过 |
| 实际网络 | 四家样本 44 项首次正式采集，41 成功＋3 失败。3 项估值均复试成功 | 四家 44 项最终均有数据 |
| API 真数据 | 四家名称、十类覆盖、每表五个全年财报、年度指标和历史时点空集 | 4/4 通过 |
| 实际幂等 | 四家概况及三张财报使用真实缓存重复导入 | 16/16 请求新增 0 条 |
| 官方核对 | 北新建材 2025 年报 13 个原始字段，8 项计算结果 | 13/13 和 8/8 通过 |
| Windows 实机、PostgreSQL | 本轮环境未执行 | 待验证 |
| 远端 GitHub Actions | 发布后由 GitHub 执行锁定依赖的核心测试 | 结果见 PR 的 Checks |

Python 汇总为 22/22，包括 16 个单元及 6 个集成。Starlette 发出一条 TestClient/httpx 弃用提示，测试结果不受影响。浏览器第一次检查定位到长来源字符串导致 390px 界面溢出，修改后重新通过。正式采集前的首次调用发现 worker 脚本模块同名导致错误，改用 Python 安全路径启动后重新执行；原失败记录留在本地日志库。

## 复现

在仓库根目录执行 README 的测试命令。离线测试可通过 `uv run --locked pytest -q -m integration` 和 `uv run --locked pytest -q -m "not integration"` 分别执行。

从 `backend/` 目录采集指定企业。实时接口可能波动，原始日志包含本次结果。

```bash
export VC_HTTP_TIMEOUT=18
uv run --locked python -m app.pipelines.ingest 000786 600206 603960 600103 --start 2021-01-01 --end 2026-12-10 --full --refresh
uv run --locked python -m app.pipelines.ingest 600103 --only valuation --refresh
uv run --locked python -m app.pipelines.ingest 000786 600206 603960 600103 --only profile income balance cashflow
```

按 README 启动服务并回到仓库根目录执行 `python scripts/verify-live-api.py`。下载 [官方 2025 年报](https://static.cninfo.com.cn/finalpage/2026-03-26/1225031937.PDF) 后执行 `python scripts/verify-official.py --pdf <官方文件> --output reports/official-sample.json`。

然后从 `frontend/` 执行 `VC_CHROMIUM=/usr/bin/chromium node tests/live-smoke.mjs`。若使用 Playwright 自带浏览器，先执行 `npx playwright install chromium` 并省略变量。在已有青山纸业估值失败并恢复的本次数据库中设置 `VC_CHECK_RECOVERED_FAILURE=1`，同时检查恢复后仍能看到失败原因。烟雾脚本也会核对北新建材年度 ROE 的实际页面展示。
