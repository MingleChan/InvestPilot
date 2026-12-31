# R5 监控使用指南

> 历史快照，仅用于追溯当时的设计和验收。文中的旧命令、实现路径和阶段能力不是本版的操作说明；请按[当前使用手册](../../operations.md)操作。

启动本地服务（原启动脚本，或 python3 launch.py --monitor）。在各工作台顶部选择「监控」。
- 默认自动检查关闭。通过通知设置分别控制后台和本地通知；北京时间静默支持跨午夜。关闭服务后不会继续运行，不会补跑停机时段。
- 监控条件：使用完整的资产代码；基金只能使用证据监控。价格条件采用本地有权使用的未复权收盘价，并非实时成交价。防抖为相对阈值百分比，冷却 1–10080 分钟；级别由你指定，不表示平台识别出重大风险。修改已有条件时保持标的及类型，移除条件不删除历史事件。
- 事件箱按五级筛选、合并阅读。展开判断依据看源事实；已读/忽略/稍后保留证据。运行历史明确拒绝或失败的原因；没有事件可能是缺数据。日报和最近七日周报只统计本地事实。
- 启用后台不等于开启外部渠道；Bark、Web Push、企业微信未实现/未授权验收。此版本不保存外部密钥，也不发送真实消息。仅有本地处理记录，信息级默认静默。
- 独立验证只覆盖本地服务与模拟浏览器设备，不构成真实市场实时监控或原生 iPhone 推送验收。未来数据需另有许可及连接条件。

## 五库备份
关闭本机服务，使用 `scripts/r5_backup.py`（默认数据目录 `~/.investpilot/r1/`）。在 PowerShell 中将目标指定为不存在的目录：

```powershell
py -3 scripts/r5_backup.py backup --data-dir "$env:USERPROFILE\.investpilot\r1" --destination .\backup-r5
py -3 scripts/r5_backup.py restore --data-dir .\backup-r5 --destination .\restored-r5
$env:INVESTPILOT_DATA_DIR = (Resolve-Path .\restored-r5).Path
.\start.cmd
```

Linux 用 python3 和相应路径。恢复不会覆盖已存在数据；监控事件、研究记录及个人持仓都是私有数据。升级后检查是否需要启用本地调度，本地服务停止期间不会运行。
