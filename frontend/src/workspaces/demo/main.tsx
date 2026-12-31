import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ASOF,
  SOURCE,
  assets,
  signals,
  templates,
  type Asset,
} from "./fixtures";
import {
  initial,
  decode,
  STORE,
  portfolio,
  eventStatus,
  type State,
} from "./domain";
import { Brand, Empty, I, Modal, RowTitle, Spark, Tag, money } from "./ui";
import {
  Detail,
  Field,
  ImportForm,
  PlanForm,
  ProfileForm,
  type Change,
} from "./forms";
import "./style.css";
const pages: Record<string, [string, string, string]> = {
  home: ["今日首页", "MORNING DESK", "今天需要处理的事，一眼看清。"],
  assets: ["我的资产", "PORTFOLIO", "汇总持仓和估值缺口，每笔数值都有来源。"],
  opportunities: [
    "投资机会",
    "DISCOVERY",
    "先找值得研究的线索，再判断是否需要行动。",
  ],
  watchlist: ["自选关注", "WATCHLIST", "把观察对象与当时的理由放在一起。"],
  market: [
    "市场分析",
    "MARKET LENS",
    "按资产类型观察样例覆盖，不把旧快照当作实时市场。",
  ],
  assistant: ["AI 助手", "RESEARCH DESK", "把事实、推断与假设分开看。"],
  monitor: ["监控中心", "SIGNAL INBOX", "只关注真正需要你重新判断的变化。"],
  lab: ["策略实验室", "STRATEGY LAB", "从规则出发，先了解适用与失效条件。"],
  review: [
    "投资复盘",
    "DECISION JOURNAL",
    "回到当时的依据，而不是事后改写理由。",
  ],
  settings: ["系统设置", "PREFERENCES", "掌控数据、提醒与偏好。"],
  me: ["我的", "MY WORKSPACE", "账户、工具与本地偏好。"],
};
const groups = [
  ["工作台", ["home", "assets", "opportunities", "watchlist"]],
  ["研究与跟踪", ["market", "assistant", "monitor", "lab", "review"]],
  ["偏好", ["settings"]],
] as [string, string[]][];
const mobile = ["home", "assets", "opportunities", "assistant", "me"];
const short: Record<string, string> = {
  home: "首页",
  assets: "资产",
  opportunities: "机会",
  assistant: "AI 助手",
  me: "我的",
};
const openPage = () => {
  const r = location.hash.slice(1);
  return Object.hasOwn(pages, r) ? r : "home";
};
const stateNames: Record<string, string> = {
  open: "待处理",
  read: "已读",
  snoozed: "稍后提醒",
  ignored: "已忽略",
};
const strategies = [
  [
    "ETF 网格",
    "价格围绕区间震荡",
    "设观察区间与间距；越界重新评估。",
    "单边趋势或流动性不足。",
  ],
  [
    "均值回归",
    "价格偏离中期均值",
    "观察偏离与回归速度，不逆势追加。",
    "基本面发生结构性变化。",
  ],
  [
    "趋势回调",
    "长期趋势中的短期回撤",
    "先确认趋势仍在，再核查回撤原因。",
    "趋势反转或跳空。",
  ],
  [
    "ETF 动量轮动",
    "不同资产相对强弱变化",
    "按预设观察窗口比较相对表现。",
    "频繁换手与交易成本侵蚀。",
  ],
];
type Dialog = {
  kind:
    | "asset"
    | "plan"
    | "event"
    | "profile"
    | "import"
    | "strategy"
    | "source"
    | "journal";
  id?: string;
};
function App() {
  const [boot] = useState(() => {
    try {
      const raw = localStorage.getItem(STORE);
      return { data: raw ? decode(raw) : initial(), issue: "" };
    } catch (e) {
      return {
        data: initial(),
        issue:
          e instanceof SyntaxError
            ? "本地数据无法读取，已保护原记录。"
            : e instanceof DOMException
              ? "浏览器不允许本地存储，仅本次会话有效。"
              : String((e as Error).message),
      };
    }
  });
  const [s, S] = useState<State>(boot.data),
    [issue, Issue] = useState(boot.issue),
    [page, Page] = useState(openPage),
    [dlg, D] = useState<Dialog | null>(null),
    [msg, M] = useState(""),
    [kind, K] = useState("全部"),
    [style, F] = useState("全部风格"),
    [search, Q] = useState(""),
    [filter, N] = useState("待处理"),
    [question, U] = useState(""),
    [answer, V] = useState(""),
    [, tick] = useState(0);
  const current = useRef(s),
    memoryOnly = useRef(!!boot.issue);
  current.current = s;
  const toast = (m: string) =>
    M(memoryOnly.current ? m + "（仅本次会话，未写入浏览器）" : m);
  useEffect(() => {
    if (!msg) return;
    const k = setTimeout(() => M(""), 3100);
    return () => clearTimeout(k);
  }, [msg]);
  useEffect(() => {
    const f = () => {
      Page(openPage());
      D(null);
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", f);
    const t = setInterval(() => tick((i) => i + 1), 30000);
    return () => {
      window.removeEventListener("hashchange", f);
      clearInterval(t);
    };
  }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = s.theme;
    document.title = pages[page][0] + " · InvestPilot";
  }, [s.theme, page]);
  const change: Change = (fn) => {
    try {
      const next = fn(current.current);
      if (!issue) {
        try {
          localStorage.setItem(STORE, JSON.stringify(next));
        } catch {
          memoryOnly.current = true;
          Issue("无法写入浏览器存储；原有记录未覆盖。");
        }
      }
      current.current = next;
      S(next);
      return true;
    } catch (e) {
      toast((e as Error).message);
      return false;
    }
  };
  function nav(id: string) {
    D(null);
    Page(id);
    if (location.hash.slice(1) !== id) location.hash = id;
  }
  const p = portfolio(s),
    pending = signals.filter((e) => eventStatus(s, e.id) === "open"),
    heldCodes = new Set(s.holdings.map((h) => h.code)),
    mkt =
      s.feed === "demo"
        ? "演示快照"
        : s.feed === "offline"
          ? "数据源已断连"
          : "快照已过期",
    stale = s.feed !== "demo",
    a = assets.find((x) => x.code === dlg?.id),
    evt = signals.find((x) => x.id === dlg?.id);
  const act = (label: string, to: string) => (
    <button className="textBtn" onClick={() => nav(to)}>
      {label}
      <I n="right" size={15} />
    </button>
  );
  function signalRows(list: typeof signals) {
    return list.length ? (
      <div className="signalList">
        {list.map((e) => (
          <button
            key={e.id}
            className="signalRow"
            onClick={() => D({ kind: "event", id: e.id })}
          >
            <span
              className={
                "sigIcon " +
                (e.rank === "重要"
                  ? "amber"
                  : e.rank === "关注"
                    ? "green"
                    : "blue")
              }
            >
              <I
                n={
                  e.rank === "重要"
                    ? "flag"
                    : e.rank === "关注"
                      ? "opportunities"
                      : "layers"
                }
              />
            </span>
            <span className="grow">
              <span className="rowTop">
                <strong>{e.title}</strong>
                <Tag tone={e.rank === "重要" ? "amber" : "neutral"}>
                  {e.rank}
                </Tag>
              </span>
              <small>{e.body}</small>
            </span>
            <span className="time">
              {e.time}
              <small>{stateNames[eventStatus(s, e.id)]}</small>
            </span>
            <I n="chev" size={14} />
          </button>
        ))}
      </div>
    ) : (
      <Empty
        title="没有需要立即处理的事项"
        detail="已读或稍后提醒不会消除原有风险。"
      />
    );
  }
  function cards(list: Asset[]) {
    return list.length ? (
      <div className="assetCards">
        {list.map((x, i) => (
          <button
            key={x.code}
            className="assetCard"
            onClick={() => D({ kind: "asset", id: x.code })}
          >
            <div className="between">
              <span className={"tile tile" + (i % 4)}>
                <I n={x.kind === "股票" ? "leaf" : "layers"} />
              </span>
              <Tag tone="neutral">{x.kind}</Tag>
            </div>
            <h3>{x.name}</h3>
            <small>
              {x.code} · {x.industry}
            </small>
            <div className="cardPrice">
              <b>{money(x.price)}</b>
              <Spark values={x.history} />
            </div>
            <div className="cardFoot">
              <span>{x.style}</span>
              <I n="right" size={15} />
            </div>
          </button>
        ))}
      </div>
    ) : (
      <Empty
        title="暂无符合条件的样本"
        detail="可以继续观察，或调整过滤条件。"
      />
    );
  }
  function stats() {
    const d = [
      ["现金余额", money(s.cash, 0), "本地样例账户"],
      [
        "已知持仓市值",
        money(p.known - s.cash, 0),
        s.holdings.length + " 项持仓",
      ],
      [
        "浮动盈亏",
        money(p.profit, 0),
        p.missing
          ? "缺少 " + p.missing + " 项估值"
          : "按记录单价和持仓成本计算",
      ],
    ];
    return (
      <div className="stats">
        {d.map(([k, v, sub]) => (
          <div key={k}>
            <small>{k}</small>
            <b>{v}</b>
            <span>{sub}</span>
          </div>
        ))}
      </div>
    );
  }
  function home() {
    return (
      <>
        <div className="morning">
          <div className="intro">
            <div className="eyebrow light">
              <span className="dot" /> PERSONAL BRIEFING　/　每日简报
            </div>
            <h2>
              {pending.length
                ? "今天有 " + pending.length + " 条线索值得留意。"
                : "今天的待办已经看完。"}
            </h2>
            <p>
              先核对持仓变化，再决定是否行动。
              <br />
              虚构快照：{ASOF}，非实时行情。
            </p>
            <button className="heroBtn" onClick={() => nav("monitor")}>
              打开监控中心 <I n="right" size={16} />
            </button>
          </div>
          <div className="heroGraph">
            <small>
              快照走势示意 <span>DEMO</span>
            </small>
            <Spark large values={assets[2].history} />
            <div>
              <span>期初</span>
              <span>样例期末</span>
            </div>
          </div>
        </div>
        <div className="homeGrid">
          <section className="panel">
            <RowTitle
              over="SIGNALS / 01"
              title="今日需要关注"
              action={act("全部事项", "monitor")}
            />
            {signalRows(pending.slice(0, 3))}
          </section>
          <section className="panel portfolioSummary">
            <RowTitle
              over="PORTFOLIO / 02"
              title="资产快照"
              action={<I n="assets" />}
            />
            <small>组合总资产 · CNY</small>
            <b className="bigNum">{money(p.total, 0)}</b>
            <span className="sub">
              {p.missing ? "估值不全，不给出完整合计" : "现金 + 已估值持仓"}
            </span>
            <div className="allocation" aria-hidden="true">
              <i style={{ width: (s.cash / (p.known || 1)) * 100 + "%" }} />
            </div>
            <div className="legend">
              <span>
                <i />
                现金
              </span>
              <span>
                <i />
                持仓
              </span>
            </div>
            {act("检查我的持仓", "assets")}
          </section>
        </div>
        <section className="panel">
          <RowTitle
            over="RESEARCH RADAR / 03"
            title="今天的研究机会"
            action={act("寻找新的投资机会", "opportunities")}
          />
          {cards([assets[1], assets[2], assets[3]])}
        </section>
        <section className="panel slim">
          <div className="line">
            <span className="tile tile0">
              <I n="assistant" />
            </span>
            <div className="grow">
              <h3>今日研究摘要</h3>
              <small>本地规则示例，不是模型生成的实时建议。</small>
            </div>
            {act("查看今天为什么赚钱或亏钱", "assistant")}
          </div>
        </section>
      </>
    );
  }
  function assetsPage() {
    return (
      <>
        <section className="balance">
          <div>
            <small>总资产 · CNY</small>
            <h2>{money(p.total)}</h2>
            <span>
              {p.missing
                ? "缺少 " + p.missing + " 项估值；已知合计 " + money(p.known)
                : "虚构现金与已确认持仓快照；不代表真实收益"}
            </span>
          </div>
          <button className="heroBtn" onClick={() => D({ kind: "import" })}>
            <I n="plus" />
            添加持仓
          </button>
        </section>
        {stats()}
        <section className="panel">
          <RowTitle
            over="HOLDINGS"
            title="持仓明细"
            action={
              <button onClick={() => D({ kind: "import" })}>
                <I n="upload" />
                录入 / 导入
              </button>
            }
          />
          <div
            className="tableWrap"
            tabIndex={0}
            aria-label="持仓表格，可横向滚动"
          >
            <table>
              <thead>
                <tr>
                  {[
                    "标的 / 代码",
                    "品种",
                    "数量",
                    "单位成本",
                    "单位估值",
                    "浮动盈亏",
                    "来源",
                  ].map((t) => (
                    <th key={t}>{t}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {s.holdings.map((h) => (
                  <tr key={h.code}>
                    <td>
                      {assets.some((x) => x.code === h.code) ? (
                        <button
                          className="nameBtn"
                          onClick={() => D({ kind: "asset", id: h.code })}
                        >
                          {h.name}
                        </button>
                      ) : (
                        <b>{h.name}</b>
                      )}
                      <small>{h.code}</small>
                    </td>
                    <td>
                      <Tag>{h.kind}</Tag>
                    </td>
                    <td>{h.qty.toLocaleString("zh-CN")}</td>
                    <td>{money(h.cost)}</td>
                    <td>{money(h.price)}</td>
                    <td>
                      {money(
                        h.price === null ? null : h.qty * (h.price - h.cost),
                      )}
                    </td>
                    <td>{h.origin}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="source">
            <I n="source" />
            内置演示估值截至 {ASOF}；录入值来自用户填写，不自动替换为行情。
          </div>
        </section>
      </>
    );
  }
  function opportunities() {
    return (
      <>
        <div className="panel">
          <RowTitle over="RESEARCH FILTERS" title="研究池筛选" />
          <div className="filterbar">
            <div className="seg">
              {["全部", "股票", "ETF", "基金"].map((t) => (
                <button
                  key={t}
                  className={kind === t ? "active" : ""}
                  onClick={() => K(t)}
                >
                  {t}
                </button>
              ))}
            </div>
            <select
              aria-label="风格模板"
              value={style}
              onChange={(e) => F(e.target.value)}
            >
              {templates.map((t) => (
                <option key={t}>{t}</option>
              ))}
            </select>
            <label className="search">
              <I n="search" size={15} />
              <input
                aria-label="搜索标的"
                value={search}
                onChange={(e) => Q(e.target.value)}
                placeholder="搜索名称或代码"
              />
            </label>
          </div>
          <p className="sub">
            条件仅作用于 4
            个虚构样本，未验证策略不会进入此研究池。观察线索不是交易信号。
          </p>
        </div>
        {cards(
          assets.filter(
            (x) =>
              (kind === "全部" || x.kind === kind) &&
              (style === "全部风格" || style === x.style) &&
              (x.name + x.code)
                .toLowerCase()
                .includes(search.toLowerCase().trim()),
          ),
        )}
      </>
    );
  }
  function watch() {
    return (
      <>
        <section className="panel">
          <RowTitle
            over="WATCHLIST"
            title={"我的观察池 · " + s.watch.length}
            action={act("添加观察标的", "opportunities")}
          />
          {cards(assets.filter((a) => s.watch.includes(a.code)))}
        </section>
        <div className="callout">
          <I n="notes" />
          <span>
            打开标的可以补充研究计划。加入自选不会改变持仓或执行订单。
          </span>
        </div>
      </>
    );
  }
  function market() {
    return (
      <section className="panel">
        <RowTitle
          over="MARKET LENS"
          title="数据覆盖概览"
          action={<Tag tone="amber">{mkt}</Tag>}
        />
        <p className="sub">各品种的虚构样例记录，不是市场涨跌榜。</p>
        {["股票", "ETF", "基金"].map((k) => (
          <div className="browse" key={k}>
            <span className="tile tile2">
              <I n="charts" />
            </span>
            <div className="grow">
              <h3>{k}样本</h3>
              <small>
                {assets.filter((a) => a.kind === k).length} 条记录 · {ASOF}
              </small>
            </div>
            <button
              onClick={() => {
                K(k);
                F("全部风格");
                Q("");
                nav("opportunities");
              }}
            >
              查看样本
            </button>
          </div>
        ))}
        <div className="source">
          <I n="source" />
          {SOURCE} · 暂无真实行业轮动、指数估值或交易日行情。
        </div>
      </section>
    );
  }
  function monitor() {
    const q = signals.filter(
      (e) => filter === "全部" || stateNames[eventStatus(s, e.id)] === filter,
    );
    return (
      <>
        <div className="panel">
          <RowTitle
            over="SIGNAL INBOX"
            title="事件收件箱"
            action={
              <button
                onClick={() => change((z) => ({ ...z, quiet: !z.quiet }))}
              >
                <I n="moon" />
                {s.quiet ? "关闭静默" : "开启静默"}
              </button>
            }
          />
          <div className="tabs">
            {["待处理", "已读", "稍后提醒", "已忽略", "全部"].map((k) => (
              <button
                key={k}
                onClick={() => N(k)}
                className={k === filter ? "active" : ""}
              >
                {k}
              </button>
            ))}
          </div>
          {signalRows(q)}
          <div className="source">
            <I n="clock" />
            北京时间 ·{" "}
            {s.quiet
              ? "静默偏好已开启；事件仍保留"
              : "仅应用内显示，未启用任何外部推送"}
            。
          </div>
        </div>
        <div className="callout">
          <I n="shield" />
          <span>
            固定事件 ID
            避免重复待办。稍后提醒会在一小时后回到待处理；不会在后台向手机发消息。
          </span>
        </div>
      </>
    );
  }
  function ai() {
    const matched = assets.find(
      (x) => answer.includes(x.name) || answer.toUpperCase().includes(x.code),
    );
    const portfolioQ = answer === "组合为什么有浮动盈亏？";
    return (
      <section className="panel">
        <RowTitle
          over="EVIDENCE FIRST"
          title="研究问答"
          action={<Tag tone="green">本地规则 · 非在线模型</Tag>}
        />
        <p className="sub">
          仅回答内置标的的示例研究问题和当前模拟组合的浮动盈亏。未接入行情、模型或外部知识库。
        </p>
        <div className="chips">
          {[
            "青屿电气有哪些风险？",
            "组合为什么有浮动盈亏？",
            "松原稳健混合的资料缺口？",
          ].map((q) => (
            <button
              key={q}
              onClick={() => {
                U(q);
                V(q);
              }}
            >
              {q}
            </button>
          ))}
        </div>
        <form
          className="ask"
          onSubmit={(e) => {
            e.preventDefault();
            V(question.trim());
          }}
        >
          <input
            maxLength={400}
            value={question}
            onChange={(e) => U(e.target.value)}
            placeholder="输入样例标的名称，或选择上方问题"
            aria-label="研究问题"
          />
          <button className="primary" disabled={!question.trim()}>
            分析
          </button>
        </form>
        {answer ? (
          <div className="evidenceBlocks">
            <p>
              <b>你的问题</b>
              {answer}
            </p>
            {matched ? (
              <>
                <p>
                  <b>事实 · 样例记录</b>
                  {matched.name} 的样例快照价为 {money(matched.price)}。来源：
                  {matched.source}，{ASOF}。
                </p>
                <p>
                  <b>推断 · 反方</b>
                  {matched.against}
                </p>
                <p>
                  <b>情景假设 · 失效条件</b>
                  {matched.invalid}
                </p>
                <p>
                  <b>信息缺口</b>
                  {matched.gap} 不能据此确认样本外事实。
                </p>
              </>
            ) : portfolioQ ? (
              <>
                <p>
                  <b>事实 · 本地账本</b>浮动盈亏 = Σ 数量 ×（单位估值 −
                  单位成本）；当前结果 {money(p.profit)}。
                </p>
                <p>
                  <b>信息缺口</b>
                  这里不是总回报，缺少完整历史交易、分红与费用数据。
                </p>
              </>
            ) : (
              <p>
                <b>信息不足，无法确认</b>
                本地样例不支持这个问题；不补造数据、收益概率或交易指令。
              </p>
            )}
          </div>
        ) : (
          <Empty
            title="先问一个可核查的问题"
            detail="回答会注明证据、反方看法和无法确认的内容。"
          />
        )}
      </section>
    );
  }
  function lab() {
    return (
      <section className="panel">
        <RowTitle
          over="RESEARCH ONLY"
          title="策略研究卡"
          action={<Tag tone="amber">未经验证</Tag>}
        />
        <p className="sub">
          以下为原型研究模板。未接入历史行情、样本外验证或前向模拟，不能用于实盘。
        </p>
        {strategies.map((t, i) => (
          <button
            className="browse asButton"
            key={t[0]}
            onClick={() => D({ kind: "strategy", id: String(i) })}
          >
            <span className="tile tile1">
              <I n="lab" />
            </span>
            <div className="grow">
              <h3>{t[0]}</h3>
              <small>{t[1]}</small>
            </div>
            <I n="chev" />
          </button>
        ))}
      </section>
    );
  }
  function review() {
    return (
      <section className="panel">
        <RowTitle
          over="DECISION LOG"
          title="研究计划与决策记录"
          action={act("选择研究标的", "opportunities")}
        />
        {s.journal.length ? (
          s.journal.map((j) => (
            <button
              key={j.id}
              className="browse asButton"
              onClick={() => D({ kind: "journal", id: j.id })}
            >
              <span className="tile tile3">
                <I n="notes" />
              </span>
              <div className="grow">
                <h3>{assets.find((x) => x.code === j.code)?.name || j.code}</h3>
                <small>
                  {j.reason} · {new Date(j.created).toLocaleDateString("zh-CN")}
                </small>
              </div>
              <I n="chev" />
            </button>
          ))
        ) : (
          <Empty
            title="还没有保存的研究计划"
            detail="从投资机会打开标的，在“写研究计划”中记录依据、风险和失效条件。"
          />
        )}
        <div className="source">
          <I n="source" />
          只读时间快照；未到评价期不计算胜率。未生成真实收益归因。
        </div>
      </section>
    );
  }
  function settings() {
    return (
      <>
        <section className="panel">
          <RowTitle over="YOUR WORKSPACE" title="本地工作区" />
          <div className="setting">
            <div>
              <h3>个人投资档案</h3>
              <small>
                {s.profileDone
                  ? s.profile.goal +
                    " / " +
                    s.profile.risk +
                    " / " +
                    s.profile.horizon
                  : "尚未设置 · 可先浏览演示"}
              </small>
            </div>
            <button onClick={() => D({ kind: "profile" })}>
              {s.profileDone ? "编辑档案" : "设置档案"}
            </button>
          </div>
          <div className="setting">
            <div>
              <h3>显示主题</h3>
              <small>所有页面使用同一主题</small>
            </div>
            <button
              onClick={() =>
                change((z) => ({
                  ...z,
                  theme: z.theme === "dark" ? "light" : "dark",
                }))
              }
            >
              {s.theme === "dark" ? "切换浅色" : "切换深色"}
            </button>
          </div>
          <div className="setting">
            <div>
              <h3>通知静默</h3>
              <small>只存偏好，不代表启用了外部推送</small>
            </div>
            <button onClick={() => change((z) => ({ ...z, quiet: !z.quiet }))}>
              {s.quiet ? "已开启 · 关闭" : "已关闭 · 开启"}
            </button>
          </div>
          <div className="setting">
            <div>
              <h3>演示数据状态</h3>
              <small>模拟过期或断连，检验异常提示</small>
            </div>
            <select
              aria-label="演示数据状态"
              value={s.feed}
              onChange={(e) =>
                change((z) => ({ ...z, feed: e.target.value as State["feed"] }))
              }
            >
              <option value="demo">固定快照</option>
              <option value="stale">模拟过期</option>
              <option value="offline">模拟断连</option>
            </select>
          </div>
        </section>
        <div className="callout">
          <I n="shield" />
          <span>
            不收集券商账号或交易密码。持仓和偏好仅保存在本浏览器，外部服务未连接。
          </span>
        </div>
      </>
    );
  }
  function more() {
    return (
      <section className="panel">
        <RowTitle over="MY WORKSPACE" title="更多工具" />
        {["watchlist", "market", "monitor", "lab", "review", "settings"].map(
          (id) => (
            <button
              className="browse asButton"
              key={id}
              onClick={() => nav(id)}
            >
              <I n={id} />
              <span className="grow">{pages[id][0]}</span>
              <I n="chev" />
            </button>
          ),
        )}
      </section>
    );
  }
  const render: Record<string, () => React.ReactNode> = {
    home,
    assets: assetsPage,
    opportunities,
    watchlist: watch,
    market,
    assistant: ai,
    monitor,
    lab,
    review,
    settings,
    me: more,
  };
  const eventState = (mode: "read" | "ignored" | "snoozed") => {
    if (
      evt &&
      change((st) => ({
        ...st,
        events: {
          ...st.events,
          [evt.id]:
            mode === "snoozed"
              ? { mode, until: Date.now() + 3600000 }
              : { mode },
        },
      }))
    ) {
      toast(mode === "snoozed" ? "已稍后提醒（1 小时）" : "已更新事件状态");
      D(null);
    }
  };
  return (
    <>
      <aside className="sidebar">
        <div className="brand">
          <Brand />
          <div>
            <b>InvestPilot</b>
            <small>投资领航员</small>
          </div>
        </div>
        <div className="sideContent">
          {groups.map(([g, list]) => (
            <div className="navGroup" key={g}>
              <small>{g}</small>
              {list.map((id) => (
                <button
                  key={id}
                  className={page === id ? "nav active" : "nav"}
                  aria-current={page === id ? "page" : undefined}
                  onClick={() => nav(id)}
                >
                  <I n={id} />
                  {pages[id][0]}
                  {id === "monitor" && pending.length > 0 && (
                    <i>{pending.length}</i>
                  )}
                </button>
              ))}
            </div>
          ))}
        </div>
        <button className="userCard" onClick={() => D({ kind: "profile" })}>
          <div className="avatar">P</div>
          <div>
            <b>个人工作区</b>
            <small>{s.profileDone ? s.profile.goal : "设置投资档案"}</small>
          </div>
          <I n="chev" size={14} />
        </button>
      </aside>
      <main>
        <header className="topbar">
          <div className="crumb">
            <span className="mobileBrand">
              <Brand />
            </span>
            <span>个人工作区</span>
            <i>/</i>
            <b>{pages[page][0]}</b>
          </div>
          <div className="line">
            {location.protocol !== "file:" && <><a href="/assets" className="dataPill" aria-label="打开真实资产管理">真实资产</a><a href="/data" className="dataPill" aria-label="打开数据工作台">数据工作台</a></>}
            <button className="dataPill" onClick={() => D({ kind: "source" })}>
              <span className="dot" />
              {mkt}
            </button>
            <button
              className="iconBtn"
              aria-label={s.theme === "light" ? "切换深色主题" : "切换浅色主题"}
              onClick={() =>
                change((z) => ({
                  ...z,
                  theme: z.theme === "light" ? "dark" : "light",
                }))
              }
            >
              <I n={s.theme === "light" ? "moon" : "sun"} />
            </button>
          </div>
        </header>
        <div className="content">
          <div className="pageTitle">
            <div>
              <small className="eyebrow">
                {pages[page][1]} <i> / </i> INVESTPILOT
              </small>
              <h1>{pages[page][0]}</h1>
              <p>{pages[page][2]}</p>
            </div>
            <span className="edition">工作样本　/　V0.1</span>
          </div>
          {issue && (
            <p role="status" className="warning">
              {issue} 本次操作仅在会话中生效。
            </p>
          )}
          {stale && (
            <p role="status" className="warning">
              演示状态：{mkt}。以下为 {ASOF}{" "}
              的历史样例，不代表当前市场；没有新提醒不等于没有风险。
            </p>
          )}
          {render[page]()}
          <footer>
            InvestPilot · V0.1 交互评审版{" "}
            <span>虚构数据 · {ASOF} · 非投资建议</span>
          </footer>
        </div>
      </main>
      <nav className="mobileNav" aria-label="手机主导航">
        {mobile.map((id) => (
          <button
            key={id}
            className={
              page === id || (id === "me" && !mobile.includes(page))
                ? "active"
                : ""
            }
            onClick={() => nav(id)}
          >
            <I n={id} />
            {short[id]}
          </button>
        ))}
      </nav>
      {msg && (
        <div className="toast" role="status" key={msg}>
          <I n="tick" size={17} />
          {msg}
        </div>
      )}
      {dlg?.kind === "profile" && (
        <ProfileForm
          s={s}
          change={change}
          close={() => D(null)}
          toast={toast}
        />
      )}
      {dlg?.kind === "import" && (
        <ImportForm s={s} change={change} close={() => D(null)} toast={toast} />
      )}
      {dlg?.kind === "asset" && a && (
        <Detail
          a={a}
          s={s}
          change={change}
          close={() => D(null)}
          toast={toast}
          goPlan={() => D({ kind: "plan", id: a.code })}
        />
      )}
      {dlg?.kind === "plan" && a && (
        <PlanForm
          a={a}
          s={s}
          change={change}
          close={() => D(null)}
          toast={toast}
        />
      )}
      {dlg?.kind === "event" && evt && (
        <Modal
          title={evt.title}
          kicker={"EVIDENCE NOTE / " + evt.id}
          onClose={() => D(null)}
        >
          <div className="line">
            <Tag tone="amber">{evt.rank}</Tag>
            <Tag>{stateNames[eventStatus(s, evt.id)]}</Tag>
          </div>
          <div className="evidenceBlocks">
            <p>
              <b>事实 · 演示证据</b>
              {evt.basis}
            </p>
            <p>
              <b>原始研究依据</b>
              {assets.find((x) => x.code === evt.code)?.thesis}
            </p>
            {s.journal.find((j) => j.code === evt.code) && (
              <p>
                <b>当前研究计划（非事件发生时的记录）</b>
                {s.journal.find((j) => j.code === evt.code)?.reason} · 记录于{" "}
                {new Date(
                  s.journal.find((j) => j.code === evt.code)!.created,
                ).toLocaleString("zh-CN")}
              </p>
            )}
            <p>
              <b>为什么值得复核</b>
              {evt.body}{" "}
              {heldCodes.has(evt.code)
                ? "此标的在当前持仓中。"
                : "此标的是研究候选。"}
            </p>
            <p>
              <b>待确认 / 失效条件</b>
              {assets.find((x) => x.code === evt.code)?.invalid}
            </p>
          </div>
          <div className="source">
            <I n="source" />
            {assets.find((x) => x.code === evt.code)?.source} · 2026-12-30{" "}
            {evt.time} · 虚构
          </div>
          <div className="actions">
            <button onClick={() => D({ kind: "asset", id: evt.code })}>
              查看关联标的
            </button>
            <button onClick={() => eventState("ignored")}>忽略</button>
            <button onClick={() => eventState("snoozed")}>稍后提醒</button>
            <button className="primary" onClick={() => eventState("read")}>
              标为已读
            </button>
          </div>
        </Modal>
      )}
      {dlg?.kind === "strategy" &&
        (() => {
          const t = strategies[Number(dlg.id)];
          return (
            <Modal title={t[0]} onClose={() => D(null)}>
              <Tag tone="amber">研究模板 · 未通过验证</Tag>
              <div className="evidenceBlocks">
                <p>
                  <b>适用场景</b>
                  {t[1]}
                </p>
                <p>
                  <b>条件 / 示例</b>
                  {t[2]}
                </p>
                <p>
                  <b>失效风险</b>
                  {t[3]}
                </p>
                <p>
                  <b>成本与最差表现</b>
                  需佣金、滑点和独立历史样本；本原型未回测，不提供收益或最差表现数字。
                </p>
              </div>
            </Modal>
          );
        })()}
      {dlg?.kind === "journal" &&
        (() => {
          const j = s.journal.find((n) => n.id === dlg.id);
          return j ? (
            <Modal title="已保存的研究计划" onClose={() => D(null)}>
              <Tag>只读快照</Tag>
              <div className="evidenceBlocks">
                <p>
                  <b>标的 / 记录时间</b>
                  {j.code} · {new Date(j.created).toLocaleString("zh-CN")}
                </p>
                <p>
                  <b>原始依据</b>
                  {j.reason}
                </p>
                <p>
                  <b>反对理由</b>
                  {j.risk}
                </p>
                <p>
                  <b>失效与退出条件</b>
                  {j.exit}
                </p>
              </div>
            </Modal>
          ) : null;
        })()}
      {dlg?.kind === "source" && (
        <Modal title="数据来源与边界" onClose={() => D(null)}>
          <Tag tone="amber">全部为虚构演示</Tag>
          <div className="evidenceBlocks">
            <p>
              <b>快照版本</b>
              {SOURCE} · {ASOF}{" "}
              北京时间。标的名称、价格、样例分数、事件与走势均非真实行情。
            </p>
            <p>
              <b>连接状态</b>
              {mkt}
              。行情、模型、通知、券商均未连接。用户录入与演示样例明确区分。
            </p>
            <p>
              <b>本地账本</b>保存于此浏览器；不上传，也不产生任何实盘交易。演示版
              仅供体验评审。
            </p>
          </div>
          <div className="actions">
            <button className="primary" onClick={() => nav("settings")}>
              前往系统设置
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
