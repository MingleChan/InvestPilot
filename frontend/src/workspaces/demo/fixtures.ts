export type Kind = "股票" | "ETF" | "基金";
export interface Asset {
  code: string;
  name: string;
  kind: Kind;
  industry: string;
  price: number;
  quality: number;
  value: number;
  confidence: number;
  style: string;
  thesis: string;
  against: string;
  gap: string;
  invalid: string;
  source: string;
  period: string;
  history: number[];
}
export const ASOF = "2026-12-30 15:00";
export const SOURCE = "内置虚构快照 / DEMO-20261230-v1";
export const assets: Asset[] = [
  {
    code: "SIM-A01",
    name: "岚海精工",
    kind: "股票",
    industry: "高端制造",
    price: 28.6,
    quality: 78,
    value: 62,
    confidence: 68,
    style: "稳健成长",
    thesis: "精密部件订单覆盖多个下游，收入来源较分散。",
    against: "样例公告显示利润承压，新增订单未必能转成现金流。",
    gap: "缺少最新回款明细及完整订单交付时间。",
    invalid: "连续两个报告期经营现金流转负。",
    source: "样例公告 A-01 · 业绩区间",
    period: "2026 Q3",
    history: [19, 24, 23, 25, 23, 27, 24, 26, 27, 25, 28.6],
  },
  {
    code: "SIM-A02",
    name: "青屿电气",
    kind: "股票",
    industry: "电力设备",
    price: 16.8,
    quality: 84,
    value: 76,
    confidence: 73,
    style: "低估价值",
    thesis: "样例财报中经营现金流覆盖利润，估值进入观察区间。",
    against: "单一行业订单占比较高，低估值也可能反映周期风险。",
    gap: "下一季度需求和合同毛利尚未披露。",
    invalid: "连续两个季度现金流不足以覆盖净利润。",
    source: "样例财报 A-02 · 现金流量表",
    period: "2026 Q3",
    history: [14, 15, 14.8, 16, 15.8, 16.3, 15.2, 16.4, 16.6, 16.8],
  },
  {
    code: "SIM-E01",
    name: "宽基均衡 ETF",
    kind: "ETF",
    industry: "宽基指数",
    price: 2.48,
    quality: 74,
    value: 69,
    confidence: 82,
    style: "保守防御",
    thesis: "篮子分布在多个行业，适合研究分散化效果。",
    against: "指数成分权重集中时，分散效果会下降。",
    gap: "底层持仓仅覆盖披露的前十大，不代表实时成分。",
    invalid: "跟踪误差持续扩大或费率显著变化。",
    source: "样例基金季报 E-01 · 前十大持仓",
    period: "2026 Q3",
    history: [2.1, 2.2, 2.15, 2.25, 2.24, 2.3, 2.4, 2.32, 2.42, 2.48],
  },
  {
    code: "SIM-F01",
    name: "松原稳健混合",
    kind: "基金",
    industry: "偏债混合",
    price: 1.36,
    quality: 69,
    value: 63,
    confidence: 57,
    style: "保守防御",
    thesis: "样例组合股债搭配，可研究资产相关性。",
    against: "两只基金的主要重仓可能重合，名义分散不等于实际分散。",
    gap: "最新完整持仓与久期未披露。",
    invalid: "主要重仓结构明显偏离基金约定风格。",
    source: "样例基金季报 F-01 · 组合披露",
    period: "2026 Q3",
    history: [1.25, 1.26, 1.27, 1.28, 1.28, 1.3, 1.32, 1.31, 1.34, 1.36],
  },
];
export interface Signal {
  id: string;
  rank: "重要" | "关注" | "普通";
  title: string;
  body: string;
  code: string;
  basis: string;
  time: string;
}
export const signals: Signal[] = [
  {
    id: "evt-01",
    rank: "重要",
    title: "岚海精工业绩区间向下调整",
    body: "持仓假设可能变化，值得重新核对。",
    code: "SIM-A01",
    basis: "样例公告将利润同比变动区间调整为 −18% 至 −8%。这不是实际公告。",
    time: "14:42",
  },
  {
    id: "evt-02",
    rank: "关注",
    title: "青屿电气进入观察区间",
    body: "触及预设研究阈值，不代表应该买入。",
    code: "SIM-A02",
    basis: "虚构收盘价 16.80 元 ≤ 样例观察阈值 17.00 元。",
    time: "13:18",
  },
  {
    id: "evt-03",
    rank: "普通",
    title: "基金披露可能存在持仓重合",
    body: "留待周末复盘，不需要立即打断。",
    code: "SIM-F01",
    basis: "样例季报显示两只基金均持有同一类资产，重合程度还需完整持仓核实。",
    time: "10:07",
  },
];
export const templates = [
  "全部风格",
  "优质白马",
  "低估价值",
  "高股息",
  "稳健成长",
  "困境反转",
  "行业龙头",
  "保守防御",
  "趋势回调",
];
