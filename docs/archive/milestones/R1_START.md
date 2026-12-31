# InvestPilot R1：在自己的电脑查一份有出处的数据

> 历史快照，仅用于追溯当时的设计和验收。文中的旧命令、实现路径和阶段能力不是本版的操作说明；请按[当前使用手册](../../operations.md)操作。


## 打开应用（不需要真实持仓）
解压交付 ZIP 到自己的目录。需要 Python 3.10 或更新，推荐 3.12。Windows 双击 `start.cmd`；Linux 在目录运行 `sh start.sh`。无需管理员、Node、Docker、WSL 或 API Key。默认浏览器打开 `http://127.0.0.1:8785/data`。若系统不自动打开，请手动复制地址；端口被占用可用 `python launch.py --port 8786`。关掉控制台即停止服务。使用其他端口不改变数据库，只改变 R0 浏览器本地存储的来源。Windows 和原生 iOS 未作本轮实机验收。

1. 点 **第一次用？试查一个已公布的休市日**。系统只预选上交所 2026-10-02，不会联网。核对用途许可后勾选，仅此时点 **联网更新**。官方公告与数据适配器能读到的日期有限；不推定公告未写的普通工作日均为开市。
2. 在 **数据状态** 核对市场、业务日、来源、币种/单位和披露精度。展开原始字段、修订或更新日志。不知道的不会算作零。期末不等于披露时刻；未知精确时刻用首次采集时间。A 股日线不是实时行情。上次核验不代表这一次更新成功。
3. **离线**时可按标的查本机已存数据；查询日与数据日不同会标旧，接口错误也保留旧记录并说明原因。未曾取得的数据保持未知。选择不同来源或调整“历史时点与来源筛选”，可比较同一对象不同渠道或查看当时本机确实已见的版本。
4. 本页只做数据证据，不带示例证券数值。右上角 **进入 R0 虚构演示** 返回体验原型，不会把 R1 数据注入演示持仓。没有 Python 时可直接打开 **dist/InvestPilot.html** 体验独立 R0，但这个入口不能运行 R1 或联网更新。

## Windows 更新故障排查（R1 IPC 热修复）

旧版在 `sse-calendar` 和 `baostock` 的更新上可能显示“源结果校验失败（TypeError）”。子进程 JSON 带中文，旧版输出依赖本地代码页，父进程却固定按 UTF-8 解码。本修订将收发统一为显式 UTF-8 二进制管道，并拒绝空、无效、超限输出；未修改任何数据真实性校验、授权条件或数据库结构。

- 关闭旧版控制台后运行本修订。若已安装 SDK 到原目录 `.venv`，可仅将热修复中的 `r1/providers.py` 覆盖同名文件，原环境和数据库均保留。
- 旧版临时规避（PowerShell）：`$env:PYTHONIOENCODING='utf-8'; .\start.cmd`。本修订不依赖该环境变量。
- 上交所 2026-10-02 在 GBK、CP1252 编码模拟下经真实本地 HTTP 服务与官方源核对为休市；该验证不替代原生 Windows 实测。若 BaoStock 仍报缺少 SDK 或网络错误，请核对 `start.cmd` 实际选择的 Python/虚拟环境和网络；不要认为编码修复证明其网络已可用。

### BaoStock 单独更新失败（登录/查询/读取错误）

修订版将 SDK 返回的数字错误码及发生阶段直接显示在“更新尝试/源状态”，不再把 `10002007` 等 SDK 错误压缩成通用 ValueError。若查询的是 2026-10-02，上交所原公告标为休市；2026-10-08 为恢复开市。选择 `sse-calendar` 可独立核验上交所日历，不代表获得 BaoStock 股票价格。若 BaoStock 显示网络连接/接收失败，请确认你的网络允许正常访问此服务，暂缓查询或使用已授权数据文件；若服务限制或权限报错，按 [BaoStock 官方说明](https://www.baostock.com/blacklist) 联系官方，不要重复并发重试。登录成功而查询失败的错误码须分开记录。请勿发送持仓、数据库或口令来排查。

## AKShare 优先研究数据源

本版默认把 AKShare 放在 A 股日线和财务更新列表首位，BaoStock 保留独立选择；上交所休市公告仍优先用官方源。AKShare 不要求 API Token，但需要用户具备其及上游许可。本次实际安装 1.21.3 SDK 并核对离线接口目录；日线和财务通过真实 SDK + 构造 HTTP 响应进行测试，未将未获许可的真实上游行情采集冒充验收。数据仅用于获准学术研究；如无法确认使用权，可继续通过授权文件导入。

- Windows 在解压目录双击 `install-akshare.cmd`，使用与 `start.cmd` 相同的 Python。AKShare 1.21.3 要求 64 位 Python 3.11.5+，安装需联网；老虚拟环境若版本不满足，先另行准备兼容 Python。Linux：用启动应用的同一 Python/venv 安装 `python -m pip install akshare==1.21.3`。不自动安装、不需要 API Key。
- 点击“试查 AKShare 历史日线”；样例选择浦发银行 `SSE:600000:stock`、`2026-10-08`，核对许可后手动更新。此日期是上交所公告的复市日，不预填任何价格，也不保证上游有报价。
- A 股日线 `stock_zh_a_hist_em` 已按 SDK 文档把成交量单位“手”换算成股（原值保留）；不复权，盘中未到盘后更新时段时拒绝冒充收盘，历史缺失/零量不能推断停牌。非预登记股票通过指定交易所的当前 A 股列表核实身份，未核实、错误市场、重复行拒绝，不据代码前缀推定身份。财务 `stock_financial_analysis_indicator_em` 查询带市场后缀的按报告期指标：营业总收入、归属母公司净利润（元）；没有公告日期则只在采集之后可用。
- AKShare 新浪交易日历的历史列表只接受明确列出的开市日；缺失不等于休市。上交所明列假期仍建议使用 sse-calendar。SDK 429/格式异常显示具体接口名和错误，保留最近有效记录，绝不自动切源或持续重试。

## 来源覆盖与使用权

|类别|可用路径|边界|
|---|---|---|
|沪市年度休市安排|上交所 2025–2027 公告，标准库访问，不需要第三方包；或授权文件|只返回可确认的关闭区间/复市日；其他日期未知。非商业、符合官方条款；不提供市场实时状态。|
|沪深 A 股日线/交易日历、季度净利润|AKShare（获准学术研究）；选装 BaoStock（匿名 SDK）；授权文件|日线不复权；先核交易日历及代码。未收录股票类型不冒充股票。服务失败或开市历史日无数保留缺口。仅披露日期时不推定当天零点。|
|场内 ETF 日线、国内基金单位净值、个股公告元数据|授权文件；**只有符合上游与 AKShare 学术研究范围**时才启用其选装通路|不能用“同意”代替权利。本地投资使用优先采用明确获准的导出文件。未核交易所/品种的纯数字代码不送给 AKShare，其已核标的列于来源登记簿。ETF 日线价格不是基金净值；源未写单位的量不转换成股/份。公告不镜像全文。|
|基金披露|用户自行取得的授权文件|保留报告期、标题、原文定位和覆盖范围。没有自动全市场披露源、经理变动监控或持仓穿透。|

上交所[使用条款](https://www.sse.com.cn/home/legal/)、[2026 年度安排](https://www.sse.com.cn/disclosure/announcement/general/c/c_20251222_10802507.shtml)；[BaoStock API](https://baostock.com/mainContent?file=pythonAPI.md)；[AKShare 用途说明](https://github.com/akfamily/akshare/blob/main/docs/introduction.md)、[基金接口](https://akshare.akfamily.xyz/data/fund/fund_public.html)、[公告接口](https://akshare.akfamily.xyz/data/stock/stock_research.html)、[上游使用声明](https://about.eastmoney.com/home/disclaimer)。金融数据使用权与 SDK 源码许可证不同。无需券商密码，不支持实盘下单，不默认联网或扫描全市场。

## 自有文件

数据台底部选择本地 UTF-8 JSON 文件，确认已获本地使用权，点击 **校验并导入**。最多 1 MiB/500 条，任意一条校验失败整批不写；未知版本拒绝；同一版本重放不重复记事实。文件不上传给任何供应商；虽然会本地校验日期/格式/数值，来源真实性没有被供应商独立认证。格式见 [r1-format.json](../../../templates/evidence.json)。文件最外层只保留 `schema_version:1` 与 `records`；每行必填 `instrument,kind,date,source,source_ref,data`。来源可用已授权文件名 `file:my-export.json` 或不含凭据的公开出处；不要输入账户、带口令的下载链接或私人持仓。未能证实来源时不要录作事实。若有原披露日期但没有时分秒，填 `published_date`，不要造一个时间。
- 日期规则：报价/净值的 date＝业务日；财务 date＝报告期末；公告和基金披露 date＝公布日，基金披露的实际报告期另填 `period_end`。所有具体时间必须含时区，默认界面显示北京时间。
- 三类标的分开：`SSE:600000:stock`、`SSE:510300:etf`、`CNFUND:000001:fund`。包含市场及品种的 ID 不能用六位数字单独替代。证券类型与代码的授权文件映射由文件提供人核实。多源数据及修订均可追溯，不自动平均竞争数值。
- 如果已经在 UI 导入文件 A、B，再次重放 A 不会把 B 回滚。如果是本次网络上游确实把值从 B 更正回 A，会记录新的生效时点而不复制相同值版本。
- 历史查询要求 `业务日 ≤ 查询日`、`available_at ≤ as_of` 且 **本机已收到**。有历史日期的文件今天才导入，不会被伪装成昨天本机就知道；已经公布的未来日历可作为安排查，不等于实际未来已开盘。

## 存储、可选依赖和源码使用

本地默认 `~/.investpilot/r1/evidence.sqlite3`，不在解压文件夹。环境变量 `INVESTPILOT_DATA_DIR` 可改目录。演示使用浏览器存储，两者互不相通。备份/迁移请**先正常关闭服务**，复制整个数据目录（包括可能存在的 WAL/SHM）；恢复到另一个空目录，设置上述变量再启动。不要在网络盘多机同时共享，不要覆盖唯一生产副本。数据库包含来源原值与修订，请保护本机账号。仓库与分发包没有实际第三方数值、缓存、账户或密钥。
- 默认路径只需 Python 标准库与 SQLite（启用 JSON1/window functions，推荐随 Python 3.12 的版本）。装 SDK 不是读取文件或 SSE 公告的前提。有权使用某一可选适配器再安装对应包，不需全装：
  ```sh
  python -m venv .venv
  # Windows：.venv\Scripts\python.exe -m pip install baostock==0.9.4
  # Linux：.venv/bin/python -m pip install baostock==0.9.4
  ```
  AKShare 仅用于符合条款的学术研究，版本 `1.21.3`。可选包锁定于 `requirements-optional.txt`；依赖安装需联网，不随包分发。启动脚本优先使用项目内 .venv。
- 可选 FastAPI 入口：安装 requirements 列出的 FastAPI 与 uvicorn 后运行 `python -m uvicorn r1.asgi:app --host 127.0.0.1 --port 8785`，访问 /data。不默认开放局域网，不应将其反向代理到公网。本地批次并发上限 1、供应商子进程超时 25 秒、请求体最大 1 MiB；错误和成功尝试分开记录。
- 可选分析导出：安装锁定版本 DuckDB 后运行 `python -m r1.export my-private.parquet`；导出所有来源版本、原始字段及可得时刻用于本地研究，不覆盖已有文件，不授予再分发许可。SQLite 是事实记录与检索的唯一权威存储。
- 源码重构建：Node 22+，`npm ci && npm run typecheck && npm test && npm run build`；运行交付 ZIP 不需要此步骤。独立领域测试 `python -m unittest discover -s tests -p test_r1_domain.py -v`。完整浏览器回归另需 Playwright 与本地 Chromium，并指定 `INVESTPILOT_CHROMIUM`，然后 `python -m unittest discover -s tests -p "test_*.py" -v`。本地 Python 代码无第三方编译要求。
- API：`GET /api/r1/catalog`、`GET /api/r1/state?instrument=…&kind=…&date=…&as_of=…&provider=…`、`POST /api/r1/import`、`POST /api/r1/refresh`；as_of、日期与 provider 筛选可省略。修改接口只接受本地来源、JSON、会话标识 `X-InvestPilot-Token` 与显式 `authorized:true`。**HTTP 200 仅表示完成查询尝试**；联网状态必须读取 state.status/receipt。unknown/pending/error/stale 绝非正常无异常。


## AKShare HTTPS 错误（Windows TLS 修订）

用本修订覆盖旧版时先关闭控制台，运行 `install-akshare.cmd` 安装同一 Python 环境中的 AKShare 1.21.3 与 truststore 0.10.5，再运行 `start.cmd`。既有 SQLite 与 .venv 不会被删除。AKShare 通过独立子进程调用；Windows 上在导入 SDK 前使用系统已信任的 CA（由 truststore 调用 Windows CryptoAPI），不会添加证书、改变代理配置、跳过 TLS 或关闭主机名验证。用户已显式配置 CA 环境变量时保留原配置。缺少 truststore 时仍使用 Requests 的默认校验。

新错误会区分证书验证、过期、名称不匹配、代理异常、协议错误、握手提前终止和上游限流；全部保留最近有效记录，不自动切换到其它来源、不重试失败请求。系统信任库没有被修改。若仍失败，查看新日志，只有管理员或用户有权确认当前网络的证书和代理配置；不要安装来源不明的根证书。学校、公司或网络的访问策略不可绕过。
