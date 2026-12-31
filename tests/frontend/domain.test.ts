import test from "node:test";
import assert from "node:assert/strict";
import {
  initial,
  portfolio,
  parseCSV,
  parseHolding,
  importBatch,
  eventStatus,
  decode,
  profileConflict,
  validProfile,
} from "../../frontend/src/workspaces/demo/domain";
const hd = "代码,名称,类型,数量,成本,估值\n",
  raw = {
    code: "000001",
    name: "测试一",
    kind: "基金",
    qty: "1.5",
    cost: "2",
    price: "4",
  };
test("seeded portfolio equals sum of quantities × unit values plus cash", () => {
  let p = portfolio(initial());
  assert.equal(p.total, 128650);
  assert.ok(Math.abs(p.profit! - 6300) < 1e-8);
  assert.ok(Math.abs(p.ratio! - 6300 / 88100) < 1e-12);
});
test("unknown prices stay unknown while known subtotal is retained", () => {
  const s = initial();
  const h = parseHolding({ ...raw, price: "" }, "手动录入");
  const m = portfolio(importBatch(s, [h]));
  assert.equal(m.total, null);
  assert.equal(m.profit, null);
  assert.equal(m.ratio, null);
  assert.equal(m.known, 128650);
});
test("zero cost is distinct from unknown price and denominator zero is unavailable", () => {
  const s = initial();
  s.holdings = [parseHolding({ ...raw, cost: "0" }, "手动录入")];
  assert.equal(portfolio(s).profit, 6);
  assert.equal(portfolio(s).ratio, null);
});
test("manual fractional holding preserves leading zeros", () => {
  const h = parseHolding(raw, "手动录入");
  assert.equal(h.code, "000001");
  assert.equal(h.qty, 1.5);
  assert.equal(portfolio({ ...initial(), cash: 0, holdings: [h] }).total, 6);
});
test("CSV BOM, CRLF, quoted comma and escaped quote supported", () => {
  const p = parseCSV(
    "\uFEFF" + hd.replace(/\n/, "\r\n") + '000001,"北,海""号",基金,1.5,2,4\r\n',
    [],
  );
  assert.equal(p[0].name, '北,海"号');
});
for (const [n, line] of Object.entries({
  negative: "000001,甲,股票,-1,2,4",
  nan: "000001,甲,股票,NaN,2,4",
  unknown: "000001,甲,债券,1,2,4",
  cashTypo: "000001,甲,基金,1,2,0",
  qtyZero: "000001,甲,基金,0,2,4",
  formula: "000001,甲,基金,=8+8,2,4",
  unclosed: '000001,"坏,基金,1,2,4',
  extraCol: "000001,甲,基金,1,2,4,1",
  extraAfterQuote: '000001,"甲"x,基金,1,2,4',
  blankCode: ",甲,基金,1,2,4",
})) {
  test("CSV rejects " + n, () => assert.throws(() => parseCSV(hd + line, [])));
}
test("invalid mixed CSV is atomic; stored rows remain unchanged", () => {
  const s = initial(),
    before = JSON.stringify(s);
  assert.throws(
    () =>
      parseCSV(hd + "000001,甲,基金,1,2,4\n000002,乙,基金,-1,2,4", s.holdings),
    /第 3 行/,
  );
  assert.equal(JSON.stringify(s), before);
});
test("previews never mutate; duplicate confirmation is refused", () => {
  const s = initial(),
    rows = parseCSV(hd + "000001,甲,基金,2,1,3", s.holdings);
  assert.equal(s.holdings.length, 3);
  const next = importBatch(s, rows);
  assert.equal(next.holdings.length, 4);
  assert.throws(() => importBatch(next, rows));
  assert.throws(() =>
    parseCSV(hd + "000001,甲,基金,2,1,3\n000001,乙,基金,2,1,3", []),
  );
});
test("decimal limit and oversized valuation are rejected", () => {
  assert.throws(() => parseHolding({ ...raw, cost: "2.0000001" }, "手动录入"));
  assert.throws(() =>
    parseHolding({ ...raw, qty: "10000000000", price: "10000000" }, "手动录入"),
  );
});
test("read and snooze update a single event with expiry", () => {
  const s = initial();
  s.events["evt-01"] = { mode: "snoozed", until: 1000 };
  assert.equal(eventStatus(s, "evt-01", 900), "snoozed");
  assert.equal(eventStatus(s, "evt-01", 1001), "open");
  s.events["evt-01"] = { mode: "read" };
  assert.equal(eventStatus(s, "evt-01", 1001), "read");
  assert.equal(Object.keys(s.events).length, 1);
});
test("profile conflict needs time, purpose and risk", () => {
  const s = initial(),
    p = { ...s.profile, horizon: "3 个月", purpose: "购房", risk: "激进" };
  assert.ok(profileConflict(p));
  assert.equal(profileConflict({ ...p, risk: "保守" }), false);
});
test("valid versioned store round trip", () =>
  assert.deepEqual(decode(JSON.stringify(initial())), initial()));
for (const [name, mutate] of Object.entries({
  future: (s: any) => (s.schemaVersion = 17),
  monthly: (s: any) => (s.profile.monthly = -1),
  drawdown: (s: any) => (s.profile.drawdown = 999),
  enum: (s: any) => (s.profile.risk = "不可识别"),
  duplicates: (s: any) => s.watch.push(s.watch[0]),
  event: (s: any) => (s.events["evt-01"] = { mode: "snoozed" }),
  holdings: (s: any) => s.holdings.push(s.holdings[0]),
})) {
  test("rejects corrupt store: " + name, () => {
    const s = initial();
    mutate(s);
    assert.throws(() => decode(JSON.stringify(s)));
  });
}
test("profile whitespace-only market is rejected", () =>
  assert.equal(validProfile({ ...initial().profile, markets: "  " }), false));
