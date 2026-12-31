# R4 / FD01：基金及 ETF 研究验收契约

> 历史快照，仅用于追溯当时的设计和验收。文中的旧命令、实现路径和阶段能力不是本版的操作说明；请按[当前使用手册](../../operations.md)操作。

基线 6467f04；PLAN §4.2/4.5、REQUIREMENTS FD01。单机只读研究；无交易、无外网调用，不把 R0 教学数据或未授权行情充作实盘。默认空库。R1 金融数据授权与软件许可证分别判断。测试夹具仅在 tests 出现。本契约定义验收口径，不是验收报告。
1. 入口 /funds；资产与股票研究可发现。桌面/触屏、键盘可达，明暗和小屏长名称不遮挡。空状态解释所需资料；来源引用只显示文本，不主动访问。用户选择本地有权使用的文档→仅预览→明确授权→原子确认写入；取消、错误或重复提交不能增加记录。代码须带市场/资产命名空间。缺省值、异常值不能伪装成有效数据。
2. 记录有业务/报告日、可得时点（带时区）、来源和出处；按 time filter 后再选修订，不可通过未来披露回填。截面前未知的管理人、持仓、费率、规模、估值均不得用今天的数据代替。留存修订轨迹。每个派生值有观察窗、口径和缺算原因。只计算人民币同币种同类型净值/总回报，累计/原始/复权不可混用。未提供已授权证据时不访问上游补齐，不根据六位代码猜基金。
3. 收益/波动/最大回撤/恢复时间、Sharpe/Sortino/Calmar、滚动和超额收益注明单位、样本与风险无息假设；分母为零、不足区间、含分配且不可比时显示未知。比较基于两者一致日期、回报口径；费率不重复从已扣除管理/托管费的净值剔除。跟踪误差是同日收益差的标准差年化；同类排名须有独立同类样本及范围，不能把两个对照产品叫做市场排名。
4. 持仓查重按同一发行主体的可验证标识，合并持仓后取已披露共同权重的较小值之和。行业暴露单列，不等于同股。列示双方报告期、披露时间和覆盖比例；未披露不等于零，不将已知成份重归一。穿透贡献为组合权重乘成份权重，直接与间接贡献注明分母、未覆盖比例。不同报告期须警示；历史披露不是当前真实持仓。
5. 主动与低费 ETF 对照必须识别策略类型、共同区间、行业暴露、费率、基准追踪误差，列示缺口。未提供有效基准归因或可比证据，不输出因果归因、优劣或等价替代/交易建议。
6. 变更用前后两个可知的披露按时点比较，提供新旧经理、规模与风格变化、来源、日期和阈值。无数据≠无变更。R4 只提供研究事件，通知投递属 R5。
7. 三种历史定投情景：固定金额/估值分位/目标比例。公开频率、手续费及执行价、初始现金、划拨、估值口径与无法成交条件，显示逐期投入、费用、现金、份额及期末估值、阶段切片与不可执行数；信号生成只读当时已可得证据，不可用同一未知收盘价决定并在其上无摩擦成交。净值/估值/资格缺失不凭空造价；不可布置真实订单。外部限制、滑点等不足显式展示，不承诺收益。
8. QA 独立复算并真实浏览器覆盖空库/导入/撤销/拒绝/跨产品/切换截面/变更/费用/历史情景。产品包包含模板、字段说明、启动/操作指南；明确开发验证、第三方实际资料、原生 Windows/iPhone 和授权验证的不同边界。仅明确执行的项目签核。

## 冻结的本地接口
GET /api/r4/catalog?as_of=… 返回 token、instruments；as_of 为带时区的 ISO 时间。所有 POST 需同源与 X-InvestPilot-Token。POST /api/r4/preview {records} 只读并返回 digest；POST /api/r4/import {records,digest,authorized:true} 重新校验后原子写入。记录键为 instrument、kind、date、available_at、source_ref、data，币种为 CNY。kind 分 profile/nav/benchmark/fees/portfolio/valuation/trade。截面须同时满足源可得与本机首次入库时间，过早截面不能看见后来补录资料。
- report {instrument,as_of}：profile、metrics、fees、portfolio、events、warnings。
- compare {instrument,other,as_of}：left/right 报告，common_dates、metrics 与 exposure；同股与行业重合取已披露交集下限。
- overlap {portfolio:[{instrument,weight}],as_of}：组合权重是总组合的分数；known、known_weight、unknown_weight、disclosures。
- scenario {instrument,as_of,start,end,amount,strategy,target_weight?}：fixed/valuation/target，target_weight 为 (0,1]；返回 invested、cash、units、value、fees、orders、stages、unfilled 与 warnings。ETF 不用净值模拟二级市场成交。每个模拟跳过期显示真实原因。所有数值为研究演算，不是委托或预期收益。
