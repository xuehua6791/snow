# 项目目录清单

```text
.github/workflows/core-tests.yml     GitHub Actions 核心测试
backend/alembic.ini                 Alembic 入口
backend/app/api/                    查询路由
backend/app/core/                   基础类型、配置、数据库连接
backend/app/engines/                评级与后续引擎边界
backend/app/models/                 数据模型
backend/app/pipelines/              采集和标准化
backend/app/providers/              真实接口和缓存
backend/app/repositories/           事务、版本和检索
backend/app/schemas/                公共响应结构
backend/app/services/               公式与财务研究查询
backend/migrations/                SQLite 初始迁移
backend/tests/                     单元与集成测试
configs/                           非执行评级设计配置
data/                              本地运行时数据库和响应缓存
docs/                              项目架构、口径、约束和接续
frontend/                          Vue 项目、依赖锁、测试
reports/                           验收、测试、抽样与截图
scripts/                           Linux/Windows 启动、真实核验
.env.example                       环境变量模板
AGENTS.md                          持久开发指令
CHANGELOG.md                       版本记录
pyproject.toml / uv.lock            Python 依赖及工具配置
README.md                          中文使用说明
```
