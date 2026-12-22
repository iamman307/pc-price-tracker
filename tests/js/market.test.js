// Market-page helpers in site/lib.js. Run with: node --test tests/js/*.test.js
const test = require("node:test");
const assert = require("node:assert/strict");
const PT = require("../../site/lib.js");

const DAY = 86400000;
const now = Date.parse("2026-12-31T12:00:00+08:00");
const CHAIN = [
  "ts,category,matched,ratio,index",
  "2026-11-01T10:17:00+08:00,ram,0,,100.0000",
  "2026-11-01T10:17:00+08:00,cpu,0,,100.0000",
  "2026-11-20T10:17:00+08:00,ram,120,1.050000,105.0000",
  "2026-11-20T10:17:00+08:00,cpu,3,,",
  "2026-12-10T10:17:00+08:00,ram,118,1.100000,115.5000",
  "2026-12-10T10:17:00+08:00,cpu,30,0.980000,98.0000",
].join("\n");

test("pointsOf keeps gaps as null and sorts", () => {
  const rows = PT.parseTable(CHAIN);
  const cpu = PT.pointsOf(rows, "category", "cpu", "index");
  assert.deepEqual(cpu.map((p) => p.v), [100, null, 98]);
  assert.equal(cpu[0].t, Date.parse("2026-11-01T02:17:00Z"));
  assert.deepEqual(PT.pointsOf(rows, "category", "nope", "index"), []);
});

test("lastValue skips trailing gaps", () => {
  const pts = [{ t: 1, v: 100 }, { t: 2, v: 103 }, { t: 3, v: null }];
  assert.deepEqual(PT.lastValue(pts), { t: 2, v: 103 });
  assert.equal(PT.lastValue([{ t: 1, v: null }]), null);
});

test("changeOver measures against the value in effect N days ago", () => {
  const ram = PT.pointsOf(PT.parseTable(CHAIN), "category", "ram", "index");
  const c = PT.changeOver(ram, now, 30); // since 12-01: value then was 105
  assert.equal(c.from, 105);
  assert.equal(c.to, 115.5);
  assert.ok(Math.abs(c.pct - 0.1) < 1e-9);
  assert.equal(c.partial, false);
  const young = PT.changeOver(ram, now, 90);
  assert.equal(young.from, 100);
  assert.equal(young.partial, true);
});

test("changeOver is null when the series went dark", () => {
  const pts = [{ t: now - 40 * DAY, v: 10 }, { t: now - DAY, v: null }];
  assert.equal(PT.changeOver(pts, now, 30), null);
  assert.equal(PT.changeOver([], now, 30), null);
});

test("fmtUnit", () => {
  assert.equal(PT.fmtUnit(115.4321, "index"), "115.4");
  assert.equal(PT.fmtUnit(18245.5, "NT$"), "$18,246");
  assert.equal(PT.fmtUnit(5.851, "NT$/GB"), "$5.85/GB");
  assert.equal(PT.fmtUnit(571.88, "NT$/GB"), "$572/GB");
  assert.equal(PT.fmtUnit(1234.5, "NT$/TB"), "$1,235/TB");
  assert.equal(PT.fmtUnit(null, "NT$"), "—");
});

// -- 型號行情 -----------------------------------------------------------------------

const UNIT = PT.parseTable([
  "ts,series,value,n,kind,bundle_min,bundle_kind,idx",
  "2026-12-12T00:16:39+08:00,gpu-rtx-5060-ti-16g,28990,8,,,,100.00",
  "2026-12-19T15:58:21+08:00,gpu-rtx-5060-ti-16g,29990,9,,,,100.00",
  "2026-12-12T00:16:39+08:00,gpu-cheaper,20000,5,,,,100.00",
  "2026-12-19T15:58:21+08:00,gpu-cheaper,22000,6,,,,95.00",
  "2026-12-12T00:16:39+08:00,cpu-ryzen-5-9600x,8150,1,,,,100.00",
  "2026-12-16T21:31:07+08:00,cpu-ryzen-5-9600x,7250,1,任搭價,,,88.96",
  "2026-12-12T00:16:39+08:00,cpu-gone,100,1,,,,100.00",
  "2026-12-16T21:31:07+08:00,cpu-gone,,0,,,,",
].join("\n"));
const median = { stat: "median" }, min = { stat: "min" };
const trend = (id, meta, rows) => PT.unitTrend(rows || UNIT, id, meta).map((p) => p.v);

test("unitTrend: a card added to the list is not a price change", () => {
  // the median went from 28,990 to 29,990, but nobody changed a price; the page used to say +3.4%
  assert.deepEqual(trend("gpu-rtx-5060-ti-16g", median), [29990, 29990]);
  // the same cards got 5% cheaper while a dear one was added: the line ends at today's median and falls
  const [was, is] = trend("gpu-cheaper", median);
  assert.equal(is, 22000);
  assert.ok(Math.abs(is / was - 0.95) < 1e-9);
});

test("unitTrend: CPU is the lowest price itself", () => {
  assert.deepEqual(trend("cpu-ryzen-5-9600x", min), [8150, 7250]);
  assert.equal(PT.fmtMove(PT.changeOver(PT.unitTrend(UNIT, "cpu-ryzen-5-9600x", min), now, 30).pct), "▼ 11.0%");
  assert.deepEqual(trend("nope", min), []);
});

test("unitTrend: a model that is gone ends with no data and has no change", () => {
  assert.deepEqual(trend("cpu-gone", min), [100, null]);
  assert.deepEqual(trend("cpu-gone", median), [100, null]);
  assert.equal(PT.changeOver(PT.unitTrend(UNIT, "cpu-gone", min), now, 30), null);
});

test("unitTrend: rows from before v0.10.0 have no idx and fall back to the median", () => {
  const old = PT.parseTable("ts,series,value,n\n2026-12-12T00:16:39+08:00,g,100,5\n2026-12-14T00:04:38+08:00,g,110,5");
  assert.deepEqual(trend("g", median, old), [100, 110]);
});

test("sampleText: medians say how many listings they are made of", () => {
  assert.deepEqual([1, 2, 3, 27].map((n) => PT.sampleText(n, "median")), ["只有 1 款", "只有 2 款", "3 款", "27 款"]);
  for (const n of [0, "", undefined]) assert.equal(PT.sampleText(n, "median"), "");
  assert.equal(PT.sampleText(1, "min"), "");    // a CPU model normally has one listing
});

test("bundleOffer: only when it is cheaper than the price next to it", () => {
  const rows = PT.parseTable(["ts,series,value,n,kind,bundle_min,bundle_kind,idx",
    "2026-12-22T03:50:38+08:00,ti,52990,1,,47990,限搭機,100.00",
    "2026-12-22T03:50:38+08:00,nvme,6666,35,,10499,限整機,98.10",
    "2026-12-22T03:50:38+08:00,none,17990,27,,,,99.80",
    "2026-12-22T03:50:38+08:00,gone,,0,,47990,限搭機,"].join("\n"));
  assert.deepEqual(rows.map(PT.bundleOffer), ["限搭機 $47,990", "", "", ""]);
  assert.equal(PT.bundleOffer({}), "");
});

test("unitQuery: the label as search words", () => {
  const cases = { "RTX 5060 Ti 16G": "RTX 5060 Ti 16G", "DDR5 16G×2 套條": "DDR5 16G*2", "DDR5 桌上型 每 GB": "DDR5", "NVMe SSD 1TB": "NVMe 1TB",
    "傳統硬碟 每 TB": "" };
  for (const [label, q] of Object.entries(cases)) assert.equal(PT.unitQuery(label), q);
});

// -- 最近一次調價 ------------------------------------------------------------------

const CHAIN_MIXED = [
  "ts,category,matched,ratio,index,up,down,added,removed",
  // 舊格式列（v0.9.0 之前，只有前 5 欄）
  "2026-12-15T01:31:00+08:00,ram,118,1.000000,100.0000",
  "2026-12-15T01:31:00+08:00,cpu,30,1.000000,100.0000",
  // 新格式列
  "2026-12-16T05:44:50+08:00,ram,120,1.000000,100.0000,3,5,2,1",
  "2026-12-16T05:44:50+08:00,cpu,30,1.000000,100.0000,0,1,0,4",
].join("\n");

test("movesOf reads by header; rows from before v0.9.0 have none", () => {
  const rows = PT.parseTable(CHAIN_MIXED);
  assert.equal(rows[0].up, "");                // 舊列：欄位不存在 -> 空字串
  assert.equal(PT.movesOf(rows[0]), null);
  assert.deepEqual(PT.movesOf(rows[2]), { up: 3, down: 5, added: 2, removed: 1 });
  assert.equal(PT.movesOf(null), null);
  // a reordered header still works (by name, not position)
  const re = PT.parseTable("up,down,ts,category,added,removed\n7,2,2026-12-16T05:44:50+08:00,ram,0,0");
  assert.deepEqual(PT.movesOf(re[0]), { up: 7, down: 2, added: 0, removed: 0 });
});

test("movesSince adds up one category", () => {
  const rows = PT.parseTable(CHAIN_MIXED + "\n2026-12-17T05:44:50+08:00,ram,120,1.000000,100.0000,1,0,0,0");
  assert.deepEqual(PT.movesSince(rows, "ram", 0), { up: 4, down: 5 });
  assert.deepEqual(PT.movesSince(rows, "ram", Date.parse("2026-12-17T00:00:00+08:00")), { up: 1, down: 0 });
  assert.equal(PT.movesSince(rows.slice(0, 2), "ram", 0), null);
});

test("chainSummary adds up the latest fetch only", () => {
  const sum = PT.chainSummary(PT.parseTable(CHAIN_MIXED));
  assert.equal(sum.ts, "2026-12-16T05:44:50+08:00");
  assert.deepEqual([sum.changed, sum.up, sum.down, sum.added, sum.removed], [9, 3, 6, 2, 5]);
  assert.equal(PT.fmtChainSummary(sum), "最近一次檢查全站有 9 件調價：漲 3、跌 6。");
  assert.equal(PT.fmtChainSummary(Object.assign({}, sum, { changed: 0 })), "最近一次檢查全站沒有調價。");
});

test("chainSummary without counts says nothing", () => {
  const old = CHAIN_MIXED.split("\n").slice(0, 3).join("\n");
  assert.equal(PT.fmtChainSummary(PT.chainSummary(PT.parseTable(old))), "");
  assert.equal(PT.chainSummary([]), null);
  assert.equal(PT.fmtChainSummary(null), "");
});
