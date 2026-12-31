# 使用与维护

## 第一次启动

在一台自己的电脑上，先将源码或发布包**完整解压到可写目录**。准备 Python **3.11.5 或以上**（带 `venv` 和 pip；AKShare 1.21.3 决定这个最低版本）；**源码构建或手动全量安装**还需要 Node.js **18+** 与 npm **9+**。用 `py -3 --version`（Windows）或 `python3 --version`（Linux/macOS）查看版本。脚本管理项目依赖，不替你安装这些系统工具。

| 目的 | Windows（PowerShell） | Linux / macOS |
|---|---|---|
| 正常启动：先检查，缺什么补什么 | `.\start.cmd`（也可双击） | `sh start.sh` |
| 仅安装完整运行和前端构建依赖 | `.\install.cmd`（也可双击） | `sh install.sh` |
| 单独补齐 AKShare 与 truststore（不要求 Node） | `.\install.cmd akshare` | `sh install.sh akshare` |
| 只检查完整安装是否就绪，不安装 | `.\install.cmd --check` | `sh install.sh --check` |
| 全量安装并加装测试用的 Playwright Python 包 | `.\install.cmd --with-test` | `sh install.sh --with-test` |
| 不开浏览器并改端口 | `.\start.cmd --no-browser --port 8786` | `sh start.sh --no-browser --port 8786` |

- **预构建启动和完整安装是两件事。** 网页产物完整可用时，`start` 不要求 Node/npm 或 `node_modules`；需要现场构建时才用前端工具链。要备齐开发工具、npm 包并构建，请运行 `install`。非开发用户不必为了通过完整安装检查而装 Node。
- Python 包装入项目的 `.venv`，不是全局 Python。已有项目虚拟环境的 pip 缺失或损坏时，会先用这个解释器自带的 ensurepip 离线修复，再安装缺包；不会为了修复而删除已有环境。六个直接依赖为 BaoStock、AKShare、truststore、DuckDB、FastAPI、Uvicorn，以仓库 requirements 清单的固定版本安装；pip 同时解析其依赖。npm 包按 `package-lock.json` 安装到项目 `node_modules`；首次补包需要可访问的包源。齐备后再次启动不重复下载。
- Playwright 和浏览器不是启动依赖。需要跑浏览器用例时才使用 `--with-test`，并用项目解释器执行 `python -m playwright install chromium`，或通过 `INVESTPILOT_CHROMIUM` 指向已安装且兼容的浏览器。**未运行的浏览器测试不得记为通过。**
- 正常运行固定监听本机环回地址，默认打开资产页。安装 SDK 不会启用上游授权、登录 BaoStock 或拉取行情。仅在符合 AKShare 及上游数据条款且有权访问时使用数据源。预构建网页并不意味着包含所有 Python wheel；完全断网的首次安装需要事先准备匹配平台及解释器的包源/缓存。

## 安装故障如何恢复

1. **没找到 Python / Node / npm：** 核对以上版本并重新打开终端；准备齐系统工具后原命令重试。不要把别台电脑的 `.venv` 或 `node_modules` 拷过来代替安装。
2. **安装网络、证书或代理报错：** 核对软件包源、组织代理和受信 CA；不要关闭 TLS 校验或用 `sudo pip`、全局 npm 来绕过。修好后再运行原命令；若双击看不清报错，在 PowerShell 中手动执行上表命令。安装器不会因为包源不可达而写入缺失行情或替换历史证据。
3. **之后才出现行情源超时或鉴权错误：** 软件包安装成功只说明本机依赖就绪，不等同源服务可用或已有授权。查看数据工作区里的来源及错误，不要反复重装已就绪的软件包。
4. **换目录、解压更新或需重试：** 先关闭旧服务、按下文备份。请勿删除 `.investpilot`、账本或备份来修复安装；项目依赖目录与数据目录用途不同。重建网页时若发现 `dist/` 内混有私人文件、账本或其他目录，会拒绝替换并保留原位置；先备份并将这些文件移出 `dist/`，再重试。

## 高级命令：备份、导出与测试

以下 `python` 指**项目虚拟环境**中的解释器：Windows PowerShell 用 `.\.venv\Scripts\python.exe`，Linux/macOS 用 `./.venv/bin/python`（也可先激活环境）。同名系统 `python` 不一定装有上述 SDK。日常启动推荐使用上面的脚本；直接运行 `python -m investpilot serve` 也会执行相同的依赖检查。

| 操作 | 命令 |
|---|---|
| 查看全部入口和子命令帮助 | `python -m investpilot --help`；例如 `python -m investpilot serve --help` |
| 直接打开数据工作区 | 给上述启动脚本追加 `--workspace data` |
| 重新构建网页 | `python -m investpilot build` |
| 导出获授权的本地证据到新 Parquet 文件 | `python -m investpilot export "./evidence.parquet"`；不会覆盖原文件 |
| 执行前后端和浏览器测试 | 安装测试依赖并准备浏览器后，运行 `python -m investpilot test` |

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
