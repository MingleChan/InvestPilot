import React, { useState, type ReactNode } from "react";
import { ASOF, SOURCE, assets, type Asset } from "./fixtures";
import {
  type State,
  type Profile,
  type Holding,
  type RawHolding,
  baselineProfile,
  parseCSV,
  parseHolding,
  importBatch,
  profileConflict,
  validProfile,
} from "./domain";
import { Modal, I, Tag, money, Spark } from "./ui";
export type Change = (fn: (s: State) => State) => boolean;
export function Field({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  const id = React.useId();
  return (
    <div className="field">
      <label id={id + "-label"} htmlFor={id}>
        {label}
      </label>
      {React.isValidElement<{ id?: string; "aria-labelledby"?: string }>(
        children,
      )
        ? React.cloneElement(children, { id, "aria-labelledby": id + "-label" })
        : children}
    </div>
  );
}
const profileOptions: Record<string, string[]> = {
  goal: ["资产保值", "稳健增值", "长期成长", "短期交易"],
  horizon: ["3 个月", "1 年", "3 年", "5 年以上"],
  risk: ["保守", "稳健", "平衡", "积极", "激进"],
  capacity: ["不能承受本金损失", "仅可承受小额亏损", "可承受较大波动"],
  minutes: ["5 分钟", "15 分钟", "1 小时"],
  purpose: ["闲置资金", "购房", "养老", "教育"],
  preference: ["价值", "成长", "红利", "指数", "趋势"],
};
export function ProfileForm({
  s,
  change,
  close,
  toast,
}: {
  s: State;
  change: Change;
  close: () => void;
  toast: (m: string) => void;
}) {
  const [p, set] = useState<Profile>({ ...baselineProfile, ...s.profile }),
    [step, stepTo] = useState(0);
  const opts = (k: keyof Profile, label: string) => (
    <Field label={label}>
      <select value={p[k]} onChange={(e) => set({ ...p, [k]: e.target.value })}>
        {profileOptions[k].map((v) => (
          <option key={v}>{v}</option>
        ))}
      </select>
    </Field>
  );
  return (
    <Modal title="我的投资档案" kicker="GET STARTED / 偏好设置" onClose={close}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!step) {
            stepTo(1);
            return;
          }
          if (!validProfile(p)) {
            toast("请核对档案中的数值和选项");
            return;
          }
          if (change((s) => ({ ...s, profile: p, profileDone: true }))) {
            toast("投资档案已更新");
            close();
          }
        }}
      >
        <div className="steps">
          <b className={step === 0 ? "on" : ""}>01　投资目标</b>
          <i />
          <b className={step === 1 ? "on" : ""}>02　风险边界</b>
        </div>
        <p className="sub">
          区分“愿意承担风险”和“实际承受能力”。只用于原型内的配置提示。
        </p>
        <div className="formGrid">
          {!step ? (
            <>
              {opts("goal", "投资目标")}
              {opts("horizon", "投资期限")}
              {opts("purpose", "资金用途")}
              {opts("minutes", "每天可投入时间")}
              {opts("preference", "研究偏好")}
              <Field label="研究市场">
                <input
                  value={p.markets}
                  required
                  maxLength={80}
                  onChange={(e) => set({ ...p, markets: e.target.value })}
                />
              </Field>
            </>
          ) : (
            <>
              {opts("risk", "风险意愿")}
              {opts("capacity", "实际损失承受能力")}
              <Field label="可接受回撤（%）">
                <input
                  type="number"
                  required
                  min="0"
                  max="100"
                  step=".1"
                  value={p.drawdown}
                  onChange={(e) =>
                    set({ ...p, drawdown: Number(e.target.value) })
                  }
                />
              </Field>
              <Field label="每月可投资金额（元）">
                <input
                  type="number"
                  required
                  min="0"
                  max="100000000"
                  value={p.monthly}
                  onChange={(e) =>
                    set({ ...p, monthly: Number(e.target.value) })
                  }
                />
              </Field>
              <Field label="禁止投资范围">
                <input
                  maxLength={120}
                  value={p.excluded}
                  onChange={(e) => set({ ...p, excluded: e.target.value })}
                />
              </Field>
            </>
          )}
        </div>
        {step === 1 && profileConflict(p) && (
          <p className="warning">
            近期有明确资金用途，与高波动意愿存在冲突，建议先复核可承受损失。
          </p>
        )}
        <div className="actions">
          {step === 1 && (
            <button type="button" onClick={() => stepTo(0)}>
              上一步
            </button>
          )}
          <button type="button" onClick={close}>
            暂不设置
          </button>
          <button className="primary">
            {step === 0 ? "下一步" : "保存档案"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
const example =
  "代码,名称,类型,数量,成本,估值\nSIM-X01,远杉样例,股票,100,12.5,13.2\nSIM-X02,新荷样例,基金,1200,1.08,";
export function ImportForm({
  s,
  change,
  close,
  toast,
}: {
  s: State;
  change: Change;
  close: () => void;
  toast: (m: string) => void;
}) {
  const [mode, M] = useState("手动录入"),
    [raw, R] = useState<RawHolding>({
      code: "",
      name: "",
      kind: "股票",
      qty: "",
      cost: "",
      price: "",
    }),
    [csv, C] = useState(""),
    [rows, P] = useState<Holding[] | null>(null),
    [err, E] = useState("");
  const field = (k: keyof RawHolding, label: string, ph: string) => (
    <Field label={label}>
      <input
        value={raw[k]}
        placeholder={ph}
        maxLength={k === "name" ? 40 : 22}
        onChange={(e) => R({ ...raw, [k]: e.target.value })}
      />
    </Field>
  );
  const next = () => {
    try {
      E("");
      if (rows) {
        if (change((st) => importBatch(st, rows))) {
          toast("已确认导入 " + rows.length + " 条持仓");
          close();
        }
        return;
      }
      const q =
        mode === "CSV 导入"
          ? parseCSV(csv, s.holdings)
          : [parseHolding(raw, "手动录入")];
      importBatch(s, q);
      P(q);
    } catch (e) {
      E((e as Error).message);
    }
  };
  return (
    <Modal
      title={rows ? "核对持仓预览" : "添加持仓"}
      kicker="PORTFOLIO / 本地账本"
      onClose={close}
    >
      <p className="sub">
        仅存于当前浏览器。不会查询券商或执行交易，演示环境请勿输入敏感信息。
      </p>
      {rows ? (
        <>
          <div className="callout">
            <I n="shield" />
            <span>确认前不会写入。无估值的持仓不按零估价。</span>
          </div>
          <div className="previewList">
            {rows.map((h) => (
              <div key={h.code}>
                <strong>
                  {h.name} <small>{h.code}</small>
                </strong>
                <span>
                  {h.qty} 份 · 成本 {money(h.cost)} · 估值 {money(h.price)}
                </span>
              </div>
            ))}
          </div>
        </>
      ) : (
        <>
          <div className="seg">
            {["手动录入", "CSV 导入"].map((x) => (
              <button
                className={mode === x ? "active" : ""}
                onClick={() => {
                  M(x);
                  E("");
                }}
                key={x}
              >
                {x}
              </button>
            ))}
          </div>
          {mode === "手动录入" ? (
            <div className="formGrid">
              {field("code", "代码", "如 SIM-X01 或 6 位代码")}
              {field("name", "名称", "输入资产名称")}
              <Field label="类型">
                <select
                  value={raw.kind}
                  onChange={(e) => R({ ...raw, kind: e.target.value })}
                >
                  {["股票", "ETF", "基金"].map((t) => (
                    <option key={t}>{t}</option>
                  ))}
                </select>
              </Field>
              {field("qty", "数量", "如 100")}
              {field("cost", "单位成本（元）", "如 12.50")}
              {field("price", "单位估值（可留空）", "缺失时为未估值")}
            </div>
          ) : (
            <>
              <Field label="粘贴 CSV">
                <textarea
                  rows={5}
                  value={csv}
                  onChange={(e) => C(e.target.value)}
                  placeholder={example}
                />
              </Field>
              <div className="line">
                <button onClick={() => C(example)}>填入虚构示例</button>
                <label className="fileBtn">
                  <I n="upload" />
                  选择 CSV 文件
                  <input
                    type="file"
                    accept=".csv,text/csv"
                    onChange={async (e) => {
                      const f = e.target.files?.[0];
                      if (f) {
                        if (f.size > 120000) {
                          E("文件超过 120 KB 限制");
                          return;
                        }
                        try {
                          C(await f.text());
                          E("");
                        } catch {
                          E("无法读取该文件");
                        }
                      }
                    }}
                  />
                </label>
              </div>
              <p className="sub">
                表头和顺序：代码,名称,类型,数量,成本,估值。最多 500
                行，重复代码拒绝整批导入。
              </p>
            </>
          )}
        </>
      )}
      {err && (
        <p className="error" role="alert">
          {err}
        </p>
      )}
      <div className="actions">
        <button onClick={close}>取消</button>
        {rows && <button onClick={() => P(null)}>返回修改</button>}
        <button className="primary" onClick={next}>
          {rows ? "确认导入" : "预览持仓"}
        </button>
      </div>
    </Modal>
  );
}
export function Detail({
  a,
  s,
  change,
  close,
  goPlan,
  toast,
}: {
  a: Asset;
  s: State;
  change: Change;
  close: () => void;
  goPlan: () => void;
  toast: (m: string) => void;
}) {
  const [tab, T] = useState("综合评价");
  const stock = a.kind === "股票";
  const tabs = stock
    ? [
        "综合评价",
        "企业分析",
        "财务分析",
        "估值分析",
        "行业分析",
        "技术分析",
        "新闻公告",
        "投资计划",
      ]
    : ["综合评价", "持仓分析", "风险表现", "投资成本", "投资计划"];
  return (
    <Modal title={a.name} kicker={"RESEARCH FILE / " + a.code} onClose={close}>
      <div className="line">
        <Tag tone="green">{a.kind}</Tag>
        <Tag>{a.industry}</Tag>
        <Tag tone="amber">虚构数据</Tag>
      </div>
      <div className="detailHero">
        <div>
          <small>样例快照价格</small>
          <h2>{money(a.price)}</h2>
          <span>{ASOF} · 非实时</span>
        </div>
        <Spark values={a.history} large />
      </div>
      <div className="tabs">
        {tabs.map((t) => (
          <button
            className={tab === t ? "active" : ""}
            key={t}
            onClick={() => T(t)}
          >
            {t}
          </button>
        ))}
      </div>
      {tab === "综合评价" ? (
        <>
          <div className="scoreGrid">
            {[
              ["质量", a.quality],
              ["价格吸引力", a.value],
              ["可信度", a.confidence],
            ].map(([k, v]) => (
              <div key={k}>
                <small>{k} · 示例分</small>
                <b>
                  {v}
                  <em>/100</em>
                </b>
              </div>
            ))}
          </div>
          <div className="evidenceBlocks">
            <p>
              <b>支持依据 · 示例推断</b>
              {a.thesis}
            </p>
            <p>
              <b>反对理由 · 示例推断</b>
              {a.against}
            </p>
            <p>
              <b>信息缺口</b>
              {a.gap}
            </p>
            <p>
              <b>失效条件 · 情景假设</b>
              {a.invalid}
            </p>
          </div>
        </>
      ) : (
        <div className="evidenceBlocks">
          <p>
            <b>{tab} · 研究卡</b>
            {tab === "投资计划"
              ? a.invalid
              : tab === "行业分析" || tab === "持仓分析"
                ? a.against
                : tab === "财务分析" || tab === "企业分析"
                  ? a.thesis
                  : tab === "技术分析"
                    ? "仅有虚构快照序列。没有实际成交量，不能用于判断趋势。"
                    : tab === "新闻公告"
                      ? a.source
                      : a.gap}
          </p>
          <p>
            <b>待补充材料</b>
            {a.gap} 未接入实际数据，因此不补造指标或估值区间。
          </p>
        </div>
      )}
      <div className="source">
        <I n="source" />
        来源：{a.source} / {a.period} / {SOURCE}
      </div>
      <div className="actions">
        <button
          onClick={() => {
            const was = s.watch.includes(a.code);
            if (
              change((st) => ({
                ...st,
                watch: was
                  ? st.watch.filter((x) => x !== a.code)
                  : [...new Set([...st.watch, a.code])],
              }))
            )
              toast(was ? "已从自选移除" : "已加入自选");
          }}
        >
          {s.watch.includes(a.code) ? "移出自选" : "加入自选"}
        </button>
        <button className="primary" onClick={goPlan}>
          写研究计划 <I n="right" />
        </button>
      </div>
    </Modal>
  );
}
export function PlanForm({
  a,
  s,
  change,
  close,
  toast,
}: {
  a: Asset;
  s: State;
  change: Change;
  close: () => void;
  toast: (m: string) => void;
}) {
  const start = s.draft[a.code] || { reason: "", risk: "", exit: "" };
  const [x, X] = useState(start);
  const [err, E] = useState("");
  function draft() {
    if (change((st) => ({ ...st, draft: { ...st.draft, [a.code]: x } }))) {
      toast("草稿已保存");
      close();
    }
  }
  return (
    <Modal
      title={"为" + a.name + "写研究计划"}
      kicker="DECISION JOURNAL / 决策日记"
      onClose={close}
    >
      <p className="sub">写下依据与反方，保存为只读历史快照，不会生成订单。</p>
      <div className="evidenceBlocks compact">
        <p>
          <b>复核线索</b>
          {a.against}
        </p>
        <p>
          <b>如果判断错了</b>
          {a.invalid}
        </p>
      </div>
      {(
        [
          ["reason", "看好依据"],
          ["risk", "主要风险或反对理由"],
          ["exit", "失效与退出条件"],
        ] as const
      ).map(([key, label]) => (
        <Field key={key} label={label}>
          <textarea
            rows={2}
            maxLength={800}
            value={x[key]}
            onChange={(e) => X({ ...x, [key]: e.target.value })}
          />
        </Field>
      ))}
      {err && (
        <p className="error" role="alert">
          {err}
        </p>
      )}
      <div className="actions">
        <button onClick={close}>取消</button>
        <button onClick={draft}>保存草稿</button>
        <button
          className="primary"
          onClick={() => {
            if (!x.reason.trim() || !x.risk.trim() || !x.exit.trim()) {
              E("请填全依据、风险和失效条件。");
              return;
            }
            if (
              change((st) => {
                const drafts = { ...st.draft };
                delete drafts[a.code];
                return {
                  ...st,
                  draft: drafts,
                  journal: [
                    {
                      ...x,
                      id: crypto.randomUUID?.() || String(Date.now()),
                      created: new Date().toISOString(),
                      code: a.code,
                    },
                    ...st.journal,
                  ],
                };
              })
            ) {
              toast("研究计划已存入投资复盘");
              close();
            }
          }}
        >
          保存研究计划
        </button>
      </div>
    </Modal>
  );
}
