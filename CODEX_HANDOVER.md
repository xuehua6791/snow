# 价值罗盘 · Codex 接手入口

2026-12-13 整理。仓库 [xuehua6791/snow](https://github.com/xuehua6791/snow)，产品名 ValueCompass。此文是脱敏的开发交接，未保存原始聊天。新会话可以独立使用本仓库。

**开发分支为 `codex/valuecompass-build`。** 交接时 [PR #2](https://github.com/xuehua6791/snow/pull/2) 仍为草稿，目标是 `codex/v0.1-foundation`，后者通过 [PR #1](https://github.com/xuehua6791/snow/pull/1) 指向 main。只打开 main 会遗漏安卓等成果。接手时重新检查远端和 PR 状态，保留用户未提交的改动，不强推、不自动合并。

## 给新对话的指令

> 继续开发价值罗盘。先确认工作区在 xuehua6791/snow 的 codex/valuecompass-build 分支或其最新继承分支，阅读 AGENTS.md 和 CODEX_HANDOVER.md 及其项目记忆，再检查最新提交、测试与未完成项。按我本次指定的任务增量开发；若只说继续，优先完成 FUTURE_TASKS 的离线验证。自行测试、记录结果并提交到 GitHub，保留人工审查。遵守同花顺新行情限制，缺数据保留旧档，不接券商、不付费、不改变评分口径。

## 在新电脑恢复

首次克隆可在 VS Code 终端运行下列命令。已有工作副本时先用 `git status -sb` 和 `git fetch origin` 确认状态，避免重复克隆或覆盖本地工作。

```sh
git clone --branch codex/valuecompass-build https://github.com/xuehua6791/snow.git
cd snow
git status -sb
git log -3 --oneline
```

用 VS Code 打开 snow 根目录。按 [README](README.md) 安装和启动，使用 Python 3.12、uv 和 Node.js 22.12+ 或 24 LTS。查看 [架构](docs/ARCHITECTURE.md) 和 [项目状态](docs/PROJECT_STATE.md)。若文档间有差异，按用户最新明确要求、实际代码、测试及带日期的报告核实，历史计划不代表已实现。

## 项目记忆

| 需要了解 | 阅读入口 |
|---|---|
| 工作约定、交付方式与安全限制 | [AGENTS.md](AGENTS.md) · [用户需求](docs/USER_REQUIREMENTS.md) |
| 为什么采用当前方案 | [对话决策摘要](docs/CONVERSATION_SUMMARY.md) · [技术决策](docs/DECISIONS.md) |
| 如何理解研究分、评级和风险 | [投资研究原则](docs/INVESTMENT_PHILOSOPHY.md) · [选股规则](docs/STOCK_SELECTION.md) |
| 现在从哪里继续 | [待办及验收](docs/FUTURE_TASKS.md) · [长期任务流](docs/EXECUTION_PLAN.md) |
| 复现当前版本和检查证据 | [809 报告与截图](reports/ANDROID_809.md) · [808 同步限制](reports/ANDROID_808.md) · [变更日志](CHANGELOG.md) |

## 交接基线

- 最近一次功能提交为 `a60d734`，验证记录为 `8e0fb40`。Android 809 是可安装开发版，V1.0 仍待验收。应用在 `mobile/android/`，Vue 网页和 PWA 在 `frontend/`。更改网页不会自动更新原生 App。
- 809 内置 2026-12-11 腾讯历史快照，财报期 2026-09-30。5,582 只收录、2,537 只有研究分、3,045 只未评分。这些数字只描述该档案。新行情仅允许同花顺，自动更新未上线。手工复盘不会更改榜单。
- Git 能恢复代码、测试、配置模板和文档。数据库、个人分组、原始行情、签名私钥、配对密钥不随克隆恢复。新环境先检查输入和原签名是否可用，缺失时仍可做离线测试。不可用新密钥冒充覆盖升级，也不要为升级要求用户卸载丢失数据。
- 809 报告记录后端 79 项通过、托管 Linux/Windows CI 及部分 Android 10 模拟器验证。用户电脑、实体手机、真实同花顺授权与完整自动流程需分别验证。历史结果不算本次复测。

## 开发与交接闭环

从仓库根目录运行相关检查。安卓测试需单独准备 SDK、JDK 和测试设备，见 [809 记录](reports/ANDROID_809.md)。只改文档时检查链接、分支和提交即可。

```sh
uv run --locked pytest -q
uv run --locked ruff check backend scripts mobile/android/tests
cd frontend
npm ci
npm test
npm run build
```

每次重要交付后更新 [项目状态](docs/PROJECT_STATE.md)、[变更日志](CHANGELOG.md)、[待办](docs/FUTURE_TASKS.md) 和 reports/，写明提交、已测范围、缺口和下一步。若用户改变要求，更新相应记忆并注明日期。版本或分支变化时同步本页，保持一个入口。
