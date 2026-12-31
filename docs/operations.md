# 使用与维护

以下命令均在包含 `PLAN.md`、`package.json` 和 `investpilot/` 的仓库根目录运行。本文用 `python` 表示 Python 3.10 或更高版本的解释器，Windows 也可用 `py -3`，Linux 用 `python3`。可选包和运行服务请使用同一 Python 环境。

## 安装与启动

从**源码**构建网页需要 Node.js 18+ 和 npm；第一次解析锁文件并安装依赖通常需要联网。请先运行：

```sh
python -m investpilot install
python -m investpilot build
python -m investpilot serve
```

之后普通使用只需启动服务：Windows 双击 `start.cmd`，Linux 执行 `sh start.sh`。入口默认打开资产页。若使用已经包含 `dist/` 的**预构建包**，可直接启动，不重新构建。固定使用本机环回地址，不要把端口暴露到局域网或公网。

| 操作 | 命令 |
|---|---|
| 查看全部入口和子命令帮助 | `python -m investpilot --help`；例如 `python -m investpilot serve --help` |
| 直接打开数据工作区 | `python -m investpilot serve --workspace data` |
| 只启动服务、改端口 | `python -m investpilot serve --port 8786 --no-browser` |
| 安装可选 AKShare 与 TLS 依赖 | `python -m investpilot install akshare` |
| 重新构建网页 | `python -m investpilot build` |
| 导出获授权的本地证据到新 Parquet 文件（需另装 DuckDB） | `python -m investpilot export "./evidence.parquet"`；不会覆盖原文件 |
| 安装测试依赖、执行测试（先完成前端依赖安装） | `python -m investpilot install test`，然后 `python -m investpilot test` |

AKShare 需兼容的 Python（1.21.3 要求 3.11.5+）、可用网络及来源授权，并非离线启动的前置条件。只在符合 AKShare 和上游的许可范围时启用。TLS 错误应检查系统/企业信任链与代理；不要关闭证书校验。浏览器自动化需可用的测试浏览器；不能把被跳过的浏览器或外部 SDK 测试写成实测通过。

## 升级已有数据

1. 关闭运行中的旧服务，保留完整原软件和数据备份。不要将新代码和可编辑账本混在同一目录；不要重命名或单独拷贝正在写入的 SQLite 文件。
2. 新安装默认使用用户主目录中的 `.investpilot/data`。已有 `.investpilot/r1` 时原位兼容，不需要改名；如果两个位置都存在，显式选择正确的 `INVESTPILOT_DATA_DIR`，不要让工具猜。设了该环境变量时，应指向数据库**所在目录**而非单个文件。也可以指定一个全新的空目录做试用。
3. 若数据来自旧版的**部分数据库备份**，不要把它当成本版完整备份。保留旧版工具；可用下方显式兼容命令将受支持的旧清单恢复到新目录，再用新程序指向该目录；不支持的格式仍用与备份匹配的旧软件恢复。升级不会把浏览器演示中的虚构持仓变成真实账本。
4. 进入本机资产、数据、研究、复盘工作区，核对一笔已知流水、一个历史快照及其版本；全新工作区没有预填账户和持仓是正常现象。先验证新位置，不要删除原始数据。

PowerShell 显式选择位置示例（以你实际目录替换），该设置只影响当前终端启动的进程：

```powershell
$env:INVESTPILOT_DATA_DIR = "D:\MyInvestPilot\data"
.\start.cmd
```

Linux/macOS shell 示例：

```sh
INVESTPILOT_DATA_DIR="$HOME/my-investpilot-data" sh start.sh
```

## 备份、校验与恢复

**先停止服务。** 备份源是正在使用的真实数据目录；恢复源是含 `backup.json` 的完整备份目录。示例假设当前目录下的 `local-data` 是你的实际数据目录，两次目标均须是**尚不存在**的目录。

```sh
python -m investpilot backup --data-dir "./local-data" --destination "./backup-december"
python -m investpilot restore --data-dir "./backup-december" --destination "./restored-data"
```

普通模式备份与恢复覆核八个数据库，不覆盖已有目录；校验失败时先保留原件，检查是否缺库、损坏、仍在运行或使用了不同版本的备份。恢复后须显式选择新目录再启动，原数据不会自动替换。不要把备份放在源码仓库或发送到公共渠道。代码更新也不会自动更新已有备份。

旧版本只含部分数据库的备份不走普通恢复路径。仅当确认来源和版本时，使用以下命令；程序核对清单与实际数据库文件集合、支持的历史组合、摘要和领域记录。缺库不能假冒完整备份。正常全库备份**不需要**此参数。

```sh
python -m investpilot restore --legacy --data-dir "./old-backup" --destination "./restored-legacy"
```

## 开发时复核什么

- 前端锁文件安装、TypeScript、领域单测和网页构建；不要将先前的 `dist/` 当作当前构建。
- 用临时 `INVESTPILOT_DATA_DIR` 启动实际命令，在资产、数据、研究、基金、监控、投研、策略、复盘页面检查加载与 API；根路径是独立演示。
- 至少测试一次有效导入和一次被拒的导入/外部授权；拒绝后最近有效值和记录数不应被改写。
- 通过全量备份、恢复到新目录，再比对已知记录；校验失败时不要直接修改清单、删除历史记录或覆盖用户数据。
- 线上源可用性、真实用户数据、原生 Windows/iOS 与长期模拟表现是独立验收项，不能由 Linux/合成样本的通过代替。
