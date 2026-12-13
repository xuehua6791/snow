# 第三方设计与量化参考

本轮在 GitHub 读取了六个仓库的 README、对应设计或贡献文档与可公开访问的许可证。表中提交为读取时的版本。仅 Lucide 进入 Web 运行时依赖。

| 项目 | 读取的版本与资料 | 许可证与使用范围 |
| --- | --- | --- |
| UI UX Pro Max | `95b29e8302d486bb41278b3e0d3602637d7e059a`，README 及 UI UX Pro Max Skill | MIT。参考优先级、44px 触控、较窄视口、可及性和数据可视化。项目包含 Vue/Vite 相关建议，本次没有安装其 CLI |
| Impeccable | `bc91dceb9443dfa14e8c2f4b1e50cfeb30a8d382`，README 及 critique 参考 | Apache-2.0。借用信息优先级、认知负担、边界状态与验收方法。项目支持 Vite 的调试方案，本轮采用独立实际浏览器与人工审查，未装运行时、CLI 或 overlay |
| shadcn/ui | `c666d3cf934de461faf5ebfb24717cf06ab3bbd5`，README、MIT 许可证、Theming 文档 | MIT。参考语义前景与表面配对和可组合组件。该仓库的组件依赖 React 与 Tailwind 体系，本项目使用现有 Vue/Vite 和原生控件实现等效组件约定 |
| Lucide | `a0a9aa6f81ba6d9edce3d93eef9ca1326d24b3a0`，README、贡献指南与许可证；实际 npm 包 `lucide-vue-next@0.577.0` | ISC，源仓库所列 Feather 派生图标包含 MIT 条款。使用 Vue SVG 图标按名称导入并锁定版本。随 Web 构建分发 [依赖声明](../../frontend/public/THIRD_PARTY_LUCIDE.txt) |
| tweakcn | `a3b47b37cba97dd637de517aab52c45ec0f83456`，README、贡献文档及主题源码目录 | Apache-2.0。参考浅深状态变量与主题编排，未导入其 Next.js 主题编辑器或现成调色板 |
| Awesome Quant | `c285428fce3da53b9a3b0c5ef3594310046a2b52`，README、贡献标准和目录 | GitHub 许可证端点返回 404，提交目录未见 LICENSE 或 COPYING。只阅读并链接索引，不复制目录或安装其中工具。候选库各自许可证须单独验证 |

来源：[UI UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) · [Impeccable](https://github.com/pbakaus/impeccable) · [shadcn/ui](https://github.com/shadcn-ui/ui) · [Lucide](https://github.com/lucide-icons/lucide) · [tweakcn](https://github.com/jnsahaj/tweakcn) · [Awesome Quant](https://github.com/wilsonfreitas/awesome-quant)

## Awesome Quant 后续任务

这是量化工具目录。继续保持当前 A 股来源、收盘证据及数据模型，目录只作为待验证候选。

1. **最先看交易日历。** 用现有已核验交易日与 [exchange_calendars](https://github.com/gerrymanoim/exchange_calendars) 的沪市日历对照休市、节假日和区间边界。单独核对深交所与北交所覆盖，再决定是否作为辅助校验源。
2. **具备多期正式时点榜单后再评估回测库。** 用 [vectorbt](https://github.com/polakowo/vectorbt) 作为结果交叉检验候选，先固定除权、停牌、交易费用、成交假设和可用日。未经验证的数据和事后生成的榜单仍不得进入信号。
3. **样本外校准与结果报告。** 从 [alphalens-reloaded](https://github.com/stefan-jansen/alphalens-reloaded) 参考分组收益、换手和信息系数，从 [QuantStats](https://github.com/ranaroussi/quantstats) 参考回撤、波动和区间报告。先定义时间切分和可用样本，再评估依赖需要。
4. **数据层。** 保留已使用的 [AkShare](https://github.com/akfamily/akshare) 与现有来源审计，不因目录中有更多 API 就混用估值、复权或披露口径。

这些候选尚未接入，且不改变本次设计工作的业务范围。
