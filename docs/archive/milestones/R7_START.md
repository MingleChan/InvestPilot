# R7 策略研究与回测

> 历史快照，仅用于追溯当时的设计和验收。文中的旧命令、实现路径和阶段能力不是本版的操作说明；请按[当前使用手册](../../operations.md)操作。

从工作区顶部进入「策略」，或访问已运行本地服务的 /strategies。
- 策略册显示可运行项目与路线图。ETF 日线网格、均值回归、趋势回调、ETF 动量、双均线及布林带为有界日线研究。不是盘中/T+0 网格引擎，也不能自动下单。未实现的低估值、行业轮动、多因子留在路线图。
- 使用有权在本机研究的 JSON 文件。需包括整个日期窗的每个自然日、每个标的（含可选基准）。休市行只提供身份/日期/可得时间/来源/明确 session:false；交易行包含未复权 open/close、volume、suspended、buy_allowed、sell_allowed、corporate_actions（当前只支持 none）、lot_size、settlement。未知证据不能填猜值。完整历史成分及退市、分红与拆并尚不支持正式绩效签核。
- 可主动加载明确合成的验算样本，不需要网络。程序不会自动填行情；其结果不是任何真实证券的历史业绩。填写训练起止、样本外起始、冻结参数、独立模拟本金、种子、佣金、最低佣金、卖出税费、滑点及容量百分比。只读预览后才可确认运行。结果的不可计算项不可解读为零。
- 报告中的训练、独立样本、压力敏感性、滚动、基准、交易与跳过分别查看；导出完整 JSON 保留全部来源、参数与模拟。界面明细限制显示前 200 项，导出不限该显示上限。
- 前向资料回放必须先选获授权的历史冻结版本，并提供冻结之后和历史窗之后的真实新资料；参数、成本、种子、标的不得随意替换。合成验算仅用于历史验证，无后续证据时待验证。不等于自动持续实时监控，也不形成正式交易资格。实盘、券商撮合、完整历史成分及长期前向需另外验收。

## 七库备份

关闭应用后使用 `scripts/r7_backup.py`，默认数据目录为 `~/.investpilot/r1/`。必须选择不存在的目标目录：

```powershell
py -3 scripts/r7_backup.py backup --data-dir "$env:USERPROFILE\.investpilot\r1" --destination .\backup-r7
py -3 scripts/r7_backup.py restore --data-dir .\backup-r7 --destination .\restored-r7
$env:INVESTPILOT_DATA_DIR = (Resolve-Path .\restored-r7).Path
.\start.cmd
```

Linux 使用 python3 与实际目录。报告的冻结资料、参数、版本、Seed 是研究证明，不是市场数据使用权。报告及备份不要公开上传。旧阶段备份工具不覆盖本阶段数据。
