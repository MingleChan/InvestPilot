# InvestPilot 系统架构与接口契约

> 历史快照，仅用于追溯当时的设计和验收。文中的旧命令、实现路径和阶段能力不是本版的操作说明；请按[当前使用手册](../../operations.md)操作。


基线：main @ c44f0b640124b8b3e7c9a00428774ff1493526aa。该提交仅含 PLAN.md；因此“首个可运行版本”与“未来正式架构”必须明确区分。以下先固定业务不变量，路由路径只作 R0 前端实现口径，后端路径是待 R1 评审的设计，不暗示在线服务已存在。

## A. 原型运行图（R0）

```text
Windows/Linux 浏览器或手机版浏览器
  React + TypeScript 壳（左侧导航 / 移动五入口；浅/深主题）
      → hash router → 页面与详情/表单
      → command（编辑草稿 / 确认 / 加关注 / 已读或稍后 / 保存偏好）
      → 领域规则与 selectors：纯函数；无 DOM、无网络、无自动交易
      → 本地版本化状态（browser storage）         固定日期的独立虚构数据集
      ← 持仓审阅、组合读模型、研究证据、通知计数 ← 只读 fixture adapter
```

开发约定使用 React+TypeScript、esbuild 无 CDN 构建。src/domain.ts 集中纯领域规则，src/fixtures.ts 放虚构数据；路由和渲染可以分文件或合并，但业务校验不埋在按钮回调中。静态 dist 与自包含 HTML 便于下载和评审。浏览器 file:// 不保证所有存储 API 或 PWA 功能跨平台一致：随包说明应给本地 HTTP 启动方法；拒绝持久化时告知“本次会话有效”，不能谎称保存。后端、定时推送、真实券商/数据源都不参与 R0。数据只在此浏览器，原型不作真实持仓的保险库。

### 前端路由与状态归属

|稳定 route ID|桌面一级|手机入口|应携带的上下文|
|---|---|---|---|
|home|首页|首页|今日需处理、来源与状态、非交易快捷操作|
|assets|资产|资产|选中账户/资产或导入草稿|
|opportunities|机会|机会|品种、筛选/排序、标的详情|
|watchlist|自选|机会或我的|研究理由、观察条件、关联计划|
|market|市场|我的或机会|市场状态及证据日期|
|assistant|AI 助手|AI 助手|示例问题、来源与反方|
|monitor|监控|首页或我的|事件、等级、去重、稍后|
|lab|策略实验室|我的|研究与验证状态；未验不推广|
|review|投资复盘|首页或我的|原始记录及后续变更|
|settings|设置|我的|档案、主题、来源/通知偏好|
|me|手机聚合导航|我的|另五项相应路径，避免重复主入口|

确认后写入的实体属于状态仓储；筛选、滚动、模态开关属于界面；编辑中的 CSV/计划/偏好属于草稿。取消不修改持久状态。详情依赖 id，不用股票简称、列表下标或翻译字符串做主键。业务值 + as-of + 来源 + 是否演示，在所有相关视图含义一致。修改状态后首页计数、资产表、复盘、通知从同一事实刷新；禁止各页私造平行数据。刷新后必要用户数据/主题保留，演示复位须显式确认。未知 schemaVersion 不静默覆盖旧记录。详情关闭回原路由，保留筛选。

## B. R1–R8：先单体模块化，再按瓶颈拆

```text
Browser PWA → 同源 FastAPI 应用 → 领域服务（组合、研究、估值、告警、复盘）
                                  → 抽象端口（Source / Clock / Store / Notifier / Model）
     调度器 → 获取适配器 → 校验&归一 → 发布快照，触发分析
     SQLite：个人档案 / 别名 / 账本 / 计划 / 回执 / 作业 / schema 版本
     DuckDB + Parquet：有版本的行情/财务/基金披露/日历/回测明细
     凭据存储：OS keyring 或受控密钥提供者；离线不伪造结果
```

推荐 Python 3.12、FastAPI、React/TS；PWA 的安装/离线缓存、SQLite、DuckDB、AKShare/BaoStock、调度、可选模型和渠道按阶段增补，并非“装上依赖即可验收”。以单用户本地为默认，单机 4 核/16GB：研究任务分批、队列限并发，UI 请求只读已完成快照，不等待全市场实时扫描。对外监听或远程私有访问需要显式启用、访问控制和 HTTPS；不默认暴露服务。长任务有取消/超时、稳定任务 ID、完成/失败/可重试状态；取消不破坏已发布快照。

### 核心记录：字段语义（不绑定某语言类名）

|记录/键|必需语义|不可破坏的不变量|
|---|---|---|
|Instrument|instrument_id（市场:代码:品种）、展示名、币种、时区、精度、有效期|代码字符串保留前导零；A 股/ETF/基金与现金各有正确估值口径。|
|Observation|instrument_id、field、value 或 null、unit、source_id/ref、period_end、available_at、sampled_at、source_version、mode、quality|报告期≠市场可得时间；缺失≠0；demo/历史/用户录入/在线来源分别标注。不可用原因和过期状态随数值传递。|
|LedgerEvent|event_id、account_id、kind、instrument_id、quantity/amount、price、fees/taxes、currency、effective_at、source_ref、import_batch_id|原始事件不可覆盖；修订应冲正/引用；导入同批不可热重放出双份仓位；快照不冒充完整历史。|
|ImportDraft|draft_id、raw rows、parsed rows、warnings/errors、fingerprint、intent、status|只有确认且无阻断错误可在事务中提交；预览/取消无副作用；并发重复确认一次生效。|
|ResearchNote|note_id、as_of、target、pros/cons、evidence_refs、assumptions、gaps、invalidation、review_due、version|保存当时观点与数据版本；修订添加记录，不篡改当时成绩。|
|SignalEvent + Delivery|event_id、dedupe_key、severity、evidence、created_at；channel、attempt、status、next_retry、user_state|同源事件可能被多个渠道消费；已读/稍后仅用户状态，不等于渠道送达。静默≠无风险；重试不重发已送达渠道。|
|BacktestRun|run_id、universe/as-of、data_version、strategy/code_version、params、seed、calendar/rule/cost profile、from/to、mode、artifacts|历史/模拟/真实记录隔离；相同输入可重放；前向验证不是把历史再跑一次。资金/现金流水独立。|

**精度与计量**：金额与费税在可审计边界使用 Decimal 或有定义精度的整数；持仓份额（尤其基金）可小数；价格按品种精度，比例明确用 0..1 还是百分数；百分位固定 0..100。风险收益或估值模型允许数值计算，但输入、舍入点、分母、样本周期要可追溯；不在每一步反复四舍五入。为避免多币种误加，首版人民币汇总，其他币种需显式汇率和估值时点或拒绝合并。

### 面向业务的端口与边界

R0 用本地函数实现相同语义，R1 后再经 HTTP；以下为设计路径示意，不是 R0 服务清单。

|边界|请求 → 响应|异常路径/副作用|
|---|---|---|
|读取首页|GET /v1/dashboard?as_of=… → 待办、资产摘要、候选、数据状态，附覆盖与来源|只读；无数据须允许空态。|
|导入|POST /v1/imports/preview → draft_id、校验明细、候选差异；POST /v1/imports/{id}/confirm → batch_id、计数；取消草稿|预览绝不写资金账；已提交返回同一收据；过期/变化需重新预览。|
|组合|GET /v1/portfolio?account=…&as_of=… → 现金、市值、成本、收益和估值缺口|缺快照、现金流或价源则说明缺口；不做自动补零。|
|标的研究|GET /v1/research/{id} → 有利/不利证据、缺口、估值情景、来源；POST /v1/watchlist / research-notes → 保存观点|文字推断必须与事实分隔；没有正式数据时保持不可判断。|
|事件与通知|GET /v1/events；PATCH /v1/events/{id}/user-state → 新计数；另有后台派送与收据|重复事件不叠加；无网络、过期、发送失败不是“平静”。|
|研究作业|POST /v1/research-jobs 或 /v1/backtests → id；GET /v1/jobs/{id} 获取状态/证据|不要求任何券商口令；仿真只变虚拟账本；无实盘下单接口。|

### 验证可信度

1. **数据**：检索冻结到当时可得时间。真实适配器与 fixture 命名、存储分区、用户标签隔离；数据失败不得回退演示并伪装成功。
2. **组合**：净资产 = 已估值仓位 + 现金；有未知价格则标注“已估值小计”与缺口。浮动收益来自可比成本，已实现收益来自减仓与成本法；账户间转账按明确资产边界消内/外部现金流。TWR 在外部流发生时分割子区间后链接；XIRR 的多根/无解不强算年化；短期时间跨度须提供提示。
3. **穿透**：同一底层标的直接持仓权重与各基金权重×披露持仓权重相加。报告各基金披露期及覆盖百分比；只知道前十持仓时只报告已知下限和未覆盖部分。
4. **引用**：结论打上事实、推断或假设。研究、摘要、通知都能到证据，无法核实的文字显示信息缺口；AI 不是交易权限。
5. **安全与隐私**：本地持久化可能含敏感记录；不要遥测原始持仓、日志中的 token 或截图。服务器端默认本机绑定；外部模型传最少的脱敏信息并由用户配置。外部渠道不在测试中向真人发送。
6. **部署/恢复**：版本化迁移（先备份→转换→校验→原子替换）；不能识别的未来版本拒绝写入。固定依赖和锁定文件；Windows 无 WSL2、Linux 原生，包校验并在干净系统测试。内置帮助列出数据来源及更新时间、演示与实盘边界。
