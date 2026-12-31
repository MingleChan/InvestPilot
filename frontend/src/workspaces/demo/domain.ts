import { assets, signals, type Kind } from "./fixtures";
export interface Holding {
  code: string;
  name: string;
  kind: Kind;
  qty: number;
  cost: number;
  price: number | null;
  origin: "演示快照" | "手动录入" | "CSV 录入";
}
export type Journal = {
  id: string;
  code: string;
  reason: string;
  risk: string;
  exit: string;
  created: string;
};
export interface Profile {
  goal: string;
  horizon: string;
  risk: string;
  capacity: string;
  drawdown: number;
  monthly: number;
  minutes: string;
  markets: string;
  preference: string;
  excluded: string;
  purpose: string;
}
export const baselineProfile: Profile = {
  goal: "稳健增值",
  horizon: "3 年",
  risk: "平衡",
  capacity: "仅可承受小额亏损",
  drawdown: 10,
  monthly: 2000,
  minutes: "5 分钟",
  markets: "A 股、ETF、公募基金",
  preference: "价值",
  excluded: "杠杆产品",
  purpose: "闲置资金",
};
export const STORE = "investpilot.workspace.v1";
export interface State {
  schemaVersion: 1;
  theme: "light" | "dark";
  profile: Profile;
  profileDone: boolean;
  watch: string[];
  holdings: Holding[];
  cash: number;
  events: Record<
    string,
    { mode: "read" | "snoozed" | "ignored"; until?: number }
  >;
  quiet: boolean;
  journal: Journal[];
  feed: "demo" | "stale" | "offline";
  draft: Record<string, { reason: string; risk: string; exit: string }>;
}
export function initial(): State {
  return {
    schemaVersion: 1,
    theme: "light",
    profile: { ...baselineProfile },
    profileDone: false,
    watch: ["SIM-E01"],
    holdings: [
      {
        code: assets[0].code,
        name: assets[0].name,
        kind: "股票",
        qty: 1200,
        cost: 25.5,
        price: 28.6,
        origin: "演示快照",
      },
      {
        code: assets[2].code,
        name: assets[2].name,
        kind: "ETF",
        qty: 16000,
        cost: 2.3,
        price: 2.48,
        origin: "演示快照",
      },
      {
        code: assets[3].code,
        name: assets[3].name,
        kind: "基金",
        qty: 15000,
        cost: 1.38,
        price: 1.36,
        origin: "演示快照",
      },
    ],
    cash: 34250,
    events: {},
    quiet: false,
    journal: [],
    feed: "demo",
    draft: {},
  };
}
const finite = (x: unknown): x is number =>
  typeof x === "number" && Number.isFinite(x);
export function validHolding(h: unknown): h is Holding {
  if (!h || typeof h !== "object") return false;
  const v = h as Holding;
  return (
    /^([0-9]{6}|SIM-[A-Z0-9]{1,8})$/.test(v.code) &&
    typeof v.name === "string" &&
    !!v.name.trim() &&
    v.name.length <= 40 &&
    ["股票", "ETF", "基金"].includes(v.kind) &&
    finite(v.qty) &&
    v.qty > 0 &&
    v.qty <= 1e10 &&
    finite(v.cost) &&
    v.cost >= 0 &&
    v.cost <= 1e7 &&
    (v.price === null || (finite(v.price) && v.price > 0 && v.price <= 1e7)) &&
    v.qty * Math.max(v.cost, v.price ?? 0) * 100 <= Number.MAX_SAFE_INTEGER &&
    ["演示快照", "手动录入", "CSV 录入"].includes(v.origin)
  );
}
const profileEnum: Record<string, string[]> = {
  goal: ["资产保值", "稳健增值", "长期成长", "短期交易"],
  horizon: ["3 个月", "1 年", "3 年", "5 年以上"],
  risk: ["保守", "稳健", "平衡", "积极", "激进"],
  capacity: ["不能承受本金损失", "仅可承受小额亏损", "可承受较大波动"],
  minutes: ["5 分钟", "15 分钟", "1 小时"],
  purpose: ["闲置资金", "购房", "养老", "教育"],
  preference: ["价值", "成长", "红利", "指数", "趋势"],
};
export function validProfile(p: unknown): p is Profile {
  if (!p || typeof p !== "object" || Array.isArray(p)) return false;
  const t = p as Profile;
  return (
    Object.entries(profileEnum).every(([k, v]) =>
      v.includes(String(t[k as keyof Profile])),
    ) &&
    finite(t.drawdown) &&
    t.drawdown >= 0 &&
    t.drawdown <= 100 &&
    finite(t.monthly) &&
    t.monthly >= 0 &&
    t.monthly <= 1e8 &&
    typeof t.markets === "string" &&
    t.markets.trim().length > 0 &&
    t.markets.length <= 80 &&
    typeof t.excluded === "string" &&
    t.excluded.length <= 120
  );
}
export function decode(raw: string): State {
  const s = JSON.parse(raw);
  if (
    s?.schemaVersion !== 1 ||
    !["light", "dark"].includes(s.theme) ||
    !Array.isArray(s.holdings) ||
    !s.holdings.every(validHolding) ||
    new Set(s.holdings.map((v: Holding) => v.code)).size !==
      s.holdings.length ||
    !finite(s.cash) ||
    s.cash < 0 ||
    !Array.isArray(s.watch) ||
    !s.watch.every((v: unknown) => assets.some((a) => a.code === v)) ||
    new Set(s.watch).size !== s.watch.length ||
    !validProfile(s.profile) ||
    !Array.isArray(s.journal) ||
    !s.journal.every(
      (j: Journal) =>
        j &&
        ["id", "code", "reason", "risk", "exit", "created"].every(
          (k) =>
            typeof (j as unknown as Record<string, unknown>)[k] === "string",
        ),
    ) ||
    typeof s.profileDone !== "boolean" ||
    typeof s.quiet !== "boolean" ||
    !["demo", "stale", "offline"].includes(s.feed) ||
    !s.profile ||
    !Object.entries(baselineProfile).every(
      ([k, v]) => typeof s.profile[k] === typeof v,
    ) ||
    !s.events ||
    typeof s.events !== "object" ||
    Array.isArray(s.events) ||
    !Object.entries(s.events).every(
      ([id, m]) =>
        signals.some((x) => x.id === id) &&
        m &&
        typeof m === "object" &&
        "mode" in m &&
        ["read", "snoozed", "ignored"].includes(String(m.mode)) &&
        (m.mode !== "snoozed" || ("until" in m && finite(m.until))),
    ) ||
    !s.draft ||
    typeof s.draft !== "object" ||
    !Object.values(s.draft).every(
      (d) =>
        d &&
        typeof d === "object" &&
        ["reason", "risk", "exit"].every(
          (k) => typeof (d as Record<string, unknown>)[k] === "string",
        ),
    )
  )
    throw Error("存储版本不兼容或数据损坏。已保护原记录，不会自动覆盖。");
  return s;
}
export function portfolio(s: State) {
  const missing = s.holdings.filter((h) => h.price === null).length;
  const known = s.holdings.reduce((sum, h) => sum + h.qty * (h.price ?? 0), 0);
  const cost = s.holdings.reduce((sum, h) => sum + h.qty * h.cost, 0);
  const knownCost = s.holdings.reduce(
    (sum, h) => sum + (h.price === null ? 0 : h.qty * h.cost),
    0,
  );
  return {
    missing,
    known: known + s.cash,
    total: missing ? null : known + s.cash,
    profit: missing ? null : known - cost,
    knownProfit: known - knownCost,
    cost,
    ratio: missing || cost === 0 ? null : (known - cost) / cost,
  };
}
export const eventStatus = (s: State, id: string, now = Date.now()) => {
  const v = s.events[id];
  return !v || (v.mode === "snoozed" && (v.until ?? 0) <= now)
    ? "open"
    : v.mode;
};
export function profileConflict(p: Profile) {
  return (
    (p.purpose === "购房" || p.purpose === "教育") &&
    (p.horizon === "3 个月" || p.horizon === "1 年") &&
    (p.risk === "积极" || p.risk === "激进")
  );
}
export interface RawHolding {
  code: string;
  name: string;
  kind: string;
  qty: string;
  cost: string;
  price: string;
}
function amount(s: string) {
  return /^(?:0|[1-9]\d*)(?:\.\d{1,6})?$/.test(s.trim())
    ? Number(s.trim())
    : NaN;
}
export function parseHolding(
  r: RawHolding,
  origin: Holding["origin"],
): Holding {
  const h = {
    code: r.code.trim().toUpperCase(),
    name: r.name.trim(),
    kind: r.kind.trim() as Kind,
    qty: amount(r.qty),
    cost: amount(r.cost),
    price: r.price.trim() === "" ? null : amount(r.price),
    origin,
  };
  if (!validHolding(h))
    throw Error(
      "请检查代码（6 位数字或 SIM-代号）、名称、类型、数量、成本和估值。数量须为正，单价可留空，金额最多 6 位小数。",
    );
  return h;
}
export function parseCSV(text: string, existing: Holding[]) {
  if (text.length > 120000) throw Error("文件超过 120 KB 限制");
  const input = text.replace(/^\uFEFF/, "").replace(/\r\n?/g, "\n");
  const lines: string[][] = [];
  let row: string[] = [],
    field = "",
    quote = false,
    ended = false;
  for (let i = 0; i < input.length; i++) {
    const c = input[i];
    if (quote) {
      if (c === '"') {
        if (input[i + 1] === '"') {
          field += '"';
          i++;
        } else {
          quote = false;
          ended = true;
        }
      } else field += c;
    } else if (c === "," || c === "\n") {
      row.push(field.trim());
      field = "";
      ended = false;
      if (c === "\n") {
        if (row.some(Boolean)) lines.push(row);
        row = [];
      }
    } else if (c === '"') {
      if (field || ended) throw Error("CSV 引号格式错误");
      quote = true;
    } else {
      if (ended && !/\s/.test(c)) throw Error("CSV 引号后出现未分隔内容");
      field += c;
    }
  }
  if (quote) throw Error("CSV 存在未闭合引号");
  row.push(field.trim());
  if (row.some(Boolean)) lines.push(row);
  if (lines[0]?.join("|") !== "代码|名称|类型|数量|成本|估值")
    throw Error("表头应为：代码,名称,类型,数量,成本,估值");
  if (lines.length < 2 || lines.length > 501)
    throw Error("每次导入 1 至 500 行");
  const seen = new Set(existing.map((h) => h.code));
  return lines.slice(1).map((v, i) => {
    if (v.length !== 6) throw Error("第 " + (i + 2) + " 行不是 6 列");
    try {
      const h = parseHolding(
        {
          code: v[0],
          name: v[1],
          kind: v[2],
          qty: v[3],
          cost: v[4],
          price: v[5],
        },
        "CSV 录入",
      );
      if (seen.has(h.code)) throw Error("代码重复：" + h.code);
      seen.add(h.code);
      return h;
    } catch (e) {
      throw Error("第 " + (i + 2) + " 行：" + (e as Error).message);
    }
  });
}
export function importBatch(s: State, rows: Holding[]): State {
  if (!rows.length || !rows.every(validHolding))
    throw Error("无有效待确认持仓");
  const codes = new Set(s.holdings.map((h) => h.code));
  for (const r of rows) {
    if (codes.has(r.code)) throw Error("不能覆盖已有持仓：" + r.code);
    codes.add(r.code);
  }
  return { ...s, holdings: [...s.holdings, ...rows] };
}
