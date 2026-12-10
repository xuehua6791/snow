# ValueCompass · 价值罗盘

个人 A 股企业基本面研究基础工程。V0.1 提供真实数据采集、可追溯财报、基础指标和验证页面。当前阶段的证据与限制见 [验收报告](reports/V0.1_FOUNDATION_REPORT.md)。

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
