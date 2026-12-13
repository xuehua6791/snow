# 项目开发约束

接手时先读 [CODEX_HANDOVER.md](CODEX_HANDOVER.md) 及其项目记忆，核对当前分支、用户最新要求和验证记录。重要决策或交付变化后同步更新交接入口和待办，只记录脱敏信息。

- 用户已试用 V0.1 云端预览并同意后续继续开发。按 [开发任务流](docs/EXECUTION_PLAN.md) 和 [项目状态](docs/PROJECT_STATE.md) 自行验证、修复和推进，不逐项要求用户测试或确认。
- 维持 Python 3.12 和 Windows/Linux 兼容。核心测试不依赖实时外网，网络结果单独验收。
- 区分原始值、标准值、零和缺失。保存来源、获取时间、披露日期和修订版本。无可信披露时不得用于时点计算。
- 使用 Alembic 管理数据库结构。改动数据口径时更新数据字典、公式及测试。
- 真实结果只能来自真实数据。模拟数据仅限清楚标记的测试。
- 保持默认仅监听回环地址。禁止付费接口、付费服务器、券商接入和自动交易。
- 禁止提交密钥、个人信息、本地数据库及原始缓存。维护项目状态、变更日志及验收报告。
- 阶段结果写入 GitHub 及 reports/。重大缺陷阻止受影响功能的合并和发布。需要额外授权或无法继续时请求用户处理，完整交付时集中汇报。

## 网页设计系统

- 变更 Vue Web 或 PWA 页面前读取 [设计系统](docs/design/DESIGN_SYSTEM.md)、[组件规范](docs/design/COMPONENT_GUIDELINES.md) 和 [界面验收](docs/design/UI_ACCEPTANCE.md)。
- 复用 `frontend/src/ui/` 与 `frontend/src/styles/tokens.css`。新增状态、控件或图表同时检查深浅主题、键盘和 360/375/390/430 px 的手机宽度。
- 使用现有评分和财务证据。显示缺失、时间、来源和风险文字。金融格式调整不改变公式、权重、口径或风险否决。
- 第三方规范与依赖的版本和许可登记在 [第三方参考](docs/design/THIRD_PARTY_REFERENCES.md)。
- Android 原生源码位于 `mobile/android/`。用户要求手机安装版界面变更时，验证原生渲染并构建有新版本号的签名 APK。Web/PWA 构建独立交付。
