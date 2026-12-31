# InvestPilot V0.2 / R2：个人资产工作台

> 历史快照，仅用于追溯当时的设计和验收。文中的旧命令、实现路径和阶段能力不是本版的操作说明；请按[当前使用手册](../../operations.md)操作。


## 启动与升级

退出旧版控制台，解压本版 ZIP 到原目录，保留原有 `.venv`。Windows 双击 `start.cmd`，Linux 运行 `./start.sh`。Python 3.10+，推荐 3.12；无需 Node、管理员权限、WSL 或 Docker。默认打开 http://127.0.0.1:8785/assets；只能从本机访问。旧 R1 页面为 `/data`，R0 虚构演示为 `/`，彼此有导航链接，不自动迁移演示持仓。保留原 R1 TLS 修订与同一 Python 环境中的 AKShare、truststore，R2 不要求重新安装。

## 第一次使用

1. 在资产首页进入投资档案，填写资金用途、期限、风险意愿与可负担损失；提示只解释配置冲突，不下交易指令。
2. 进入账本，录入一个账户的期初现金（有真实余额才填写，零余额也要明确录入）与期初持仓、数量、成本，按日期录入后续买卖、费用、分红、拆送股、入金/出金或账户间转账。
3. 选择“校验与预览”，核对后才确认入账。重复批次及非法流水不写入；若需纠正，选择冲销并填原因，之后重新录入真实记录。
4. 可下载 CSV 模板。CSV 支持 UTF-8/BOM、GB18030；Excel 仅支持无公式、无宏、无外链的单工作表 XLSX。每批至多 500 条、文件至多 700 KiB。表格/截图均在本机解析为草稿，不对外传输，须人工核对。截图 OCR 依赖本地 Pillow 与 Tesseract（必要时另装中文语言包）；若缺依赖则手动录入。OCR 暂只提供已识别文字用于手工核对映射，不能直接识别所有券商格式；没有对真实中文券商截图验收。
5. 持仓页面缺少估值时，可录入经确认的价格及日期/来源，或在 R1 载入获准用于本地个人资产管理的真实凭据。不得把受限学术研究来源自动用于日常投资。R2 不自动访问外部行情服务。不同业务日期、停牌、冲突及过期的价格不会冒充当日完整资产。
6. 在首页或收益页检查账户、完整净值/已知市值、已实现/浮动收益、分红、费用及证据。历史查询按业务日及可得时点筛选；缺必要输入显示不可计算。TWR 使用可复核外部流前净值（如有流出或追加），XIRR 使用实际现金流日期、365 日年化。初始持仓快照不是完整历史。沪深300基准需提供同区间经授权的点位，不自动补价；直接集中度不表示基金穿透后的实际风险。

## 可选依赖

如需 Excel 和截图，可在启动脚本使用的同一 Python 环境中安装 `openpyxl` 与 `Pillow`，并通过可信来源安装 Tesseract 及适当语言包。无此依赖时手工和 CSV 仍可用；不需要安装所有可选依赖。AKShare 仅用于其许可的用途，本轮不改变源授权限制。

## 备份与恢复

默认两个数据库在用户目录下 `~/.investpilot/r1/`（Windows 对应用户目录的 `.investpilot\r1`）：`evidence.sqlite3` 和 `assets-r2.sqlite3`。备份前关闭应用；如已设置 `INVESTPILOT_DATA_DIR`，用实际目录替代，所有命令选择新目标路径：

```powershell
py -3 scripts/r2_backup.py backup --data-dir "$env:USERPROFILE\.investpilot\r1" --destination .\backup-2026-12-31
py -3 scripts/r2_backup.py restore --data-dir .\backup-2026-12-31 --destination .\restored-r2
$env:INVESTPILOT_DATA_DIR = (Resolve-Path .\restored-r2).Path
.\start.cmd
```

Linux 用 `python3 scripts/r2_backup.py` 执行对应命令；用 `INVESTPILOT_DATA_DIR=/absolute/new/dir ./start.sh` 临时选择恢复目录。恢复只写新目录，不覆盖现有账本。备份/导出的文件包含敏感个人财务信息，自己保存，不上传公开仓库。

## 边界与下一阶段

- R2 不同步券商密码、不下单、不自动盯盘、不生成股票投资建议，不包含 R3/R4 的选股、基金穿透。
- 本地静态构建配合 Python/SQLite 工作，无联网也能手工管理数据；若需要行情，必须有合法来源及可核验记录。
- Windows 与 iPhone Safari 需要用户实机验收，合成测试数据不代表市场行情。详细设计及验收范围见 [R2_CONTRACT.md](R2_CONTRACT.md) 和独立验收报告。
