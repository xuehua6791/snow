# Android 808 · 同花顺选股同步

[下载签名 APK](https://valuecompass-android-download.biggergear4.chatgpt.site/ValueCompass-Android.apk?v=808) · [选股规则和复盘口径](../docs/STOCK_SELECTION.md)

**当前没有运行中的每日推送。** 808 继续使用 807 内置的 2026-12-11 腾讯历史快照。只给「选股」及其详情新增同步。价值榜、公司档案与已存评测不会随选股同步刷新。财报沿用原渠道。新选股不使用腾讯补行情。

## 启用条件

1. 需[有权使用的同花顺当日文件或经核实免费的 iFinD 日线](../docs/THS_QUOTES.md)。普通 App 登录、分享链接不能证明有 API 权限。CSV 需要外部提供，程序不能证明其真实来源。iFinD 仅日线，缺少同源盘中数据时短期组暂停。
2. 按 [README](../README.md) 在完成迁移的常驻设备上启动移动研究服务，使用私有 HTTPS 入口和独立随机配对密钥。默认不启用任务，不公开端口。启用后每五分钟检查交易日，上海时间 09:50 至 11:30 尝试读取有效盘中文件，17:00 起尝试收盘任务。收盘失败按现有策略有限重试，需在当日及时提供文件。全市场行情覆盖不足、初筛与财报不足以生成榜单或全组无候选时保留上次成功结果。完整详评的正式榜仍有单独门槛。
3. 手机打开「选股 → 配对」。只输入自有研究服务地址与密钥，可选加密记住。进入选股时自动检查，15 分钟内免重复检查。「刷新」立即查询已生成的档案，不触发重新采集。手机关闭时不运行采集。「解除」清除配对并保留历史结果。
4. 「复盘」查看相邻交易日入选变化及未复权收盘变化。首期不跨来源比较。比较发生在收盘后，不代表可交易收益。

## 验证记录

- Linux 的 uv run --locked pytest -q 通过 79 项，1 条 Starlette 测试客户端弃用警告。Ruff 通过。[功能提交 GitHub Actions](https://github.com/xuehua6791/snow/actions/runs/48945824590) 的 Linux 和 Windows 均通过。用户电脑未实测。
- 合成测试覆盖数据库生成选股、无密钥、缺档、拒绝其他来源、重复发布、连续两期和缺盘中报价。mobile/android/tests/check-pick-sync.sh 在 Android 10 模拟器独立进程验证来源、日期、覆盖、分数及无历史状态。测试样本未放入安装档案。
- 签名 v2/v3 有效，证书与 807 相同。SHA-256 为 062d835185f762d7f6c1e0ffdcd21f4caefa892e9540d0f3852bb4fa3b964edc。check-research.py 验证内置 5,582 只证券及 2,537 个评分。模拟器出现系统界面超时，选择等待恢复。覆盖安装后在飞行模式执行 selection-smoke.py 通过四组、详情及返回，另检查复盘空状态与配对弹窗。
- [长期](android-808/long.png) · [价值](android-808/value.png) · [成长](android-808/growth.png) · [短期](android-808/short.png) · [详情](android-808/detail.png) · [复盘](android-808/review.png) · [配对](android-808/connect.png)
- 真实同花顺全量文件、iFinD 权限、常驻调度、手机 HTTPS 联调、加密配对跨重启和连续两个真实交易日复盘尚未验收。未调用付费接口，未接入交易账户。
