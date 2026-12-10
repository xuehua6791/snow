# 工程架构

```mermaid
flowchart LR
  CLI[导入命令] --> Pipeline[采集与校验]
  Pipeline --> Provider[AKShare 适配器]
  Provider --> Cache[本地响应缓存]
  Pipeline --> Repo[事务与版本库]
  Repo --> DB[(SQLite)]
  API[FastAPI 查询] --> Repo
  API --> Calc[独立财务公式]
  Web[Vue 验证界面] --> API
```

| 目录 | 职责 |
| --- | --- |
| `backend/app/core` | 配置、数据库连接、日期/单位/代码标准化 |
| `backend/app/models` | SQLAlchemy 实体、约束和索引 |
| `backend/app/providers` | Provider 协议、AKShare 参数清单、可中断请求子进程 |
| `backend/app/pipelines` | 数据抓取入口、行标准化、冲突隔离和事务日志 |
| `backend/app/repositories` | 查询、去重、时点过滤、版本追加 |
| `backend/app/services` | 财务公式、同口径输入组合及行业适用性 |
| `backend/app/api`、`schemas` | 校验、统一错误、隔离数据库结构 |
| `backend/app/engines` | 未来评级、估值、风险、回测边界 |
| `backend/migrations`、`backend/tests` | Alembic 迁移、离线测试 |
| `frontend` | Vue、TypeScript、Vite、ECharts、Vitest、真实页面检查 |
| `scripts`、`configs` | 启动、核验、未来规则设计配置 |
| `docs`、`reports` | 项目记忆、验收、证据 |
| `data` | 运行时数据库和原始缓存，Git 忽略 |

API 与前端同源运行，开发时 Vite 使用本机代理。未来容器可沿用启动步骤，在镜像构建阶段装依赖和构建前端，迁移作为独立步骤执行，挂载 `VC_DATA_DIR` 到持久卷。生产鉴权与部署编排留给后续阶段。PostgreSQL 通过 SQLAlchemy URL 和 psycopg 预留，当前验收使用 SQLite。
