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

// -- 型號行情的漲跌、樣本少警示 ------------------------------------------------------

const UNIT = PT.parseTable([
  "ts,series,value,n,kind,bundle_min,bundle_kind,idx",
  "2026-12-12T00:16:39+08:00,gpu-rtx-5060-ti-16g,28990,8,,,,100.00",
  "2026-12-19T15:58:21+08:00,gpu-rtx-5060-ti-16g,29990,9,,,,100.00",
  "2026-12-12T00:16:39+08:00,cpu-ryzen-5-9600x,8150,1,,,,100.00",
  "2026-12-16T21:31:07+08:00,cpu-ryzen-5-9600x,7250,1,任搭價,,,88.96",
  "2026-12-12T00:16:39+08:00,cpu-x,5000,2,,,,100.00",
  "2026-12-16T21:31:07+08:00,cpu-x,4000,3,,,,100.00",
  "2026-12-12T00:16:39+08:00,cpu-gone,100,1,,,,100.00",
  "2026-12-16T21:31:07+08:00,cpu-gone,,0,,,,",
].join("\n"));
const median = { stat: "median" }, min = { stat: "min" };

test("unitChange: a median that moved because a card was added is not a price change", () => {
  const c = PT.unitChange(UNIT, "gpu-rtx-5060-ti-16g", median, now, 30);
  assert.deepEqual([c.pct, c.partial], [0, true]);   // the page used to say +3.4%
});

test("unitChange: CPU compares the lowest price, also with a single listing", () => {
  const c = PT.unitChange(UNIT, "cpu-ryzen-5-9600x", min, now, 30);
  assert.deepEqual([c.from, c.to], [8150, 7250]);    // used to be hidden because n < 3
  assert.equal(PT.fmtMove(c.pct), "▼ 11.0%");
  // a cheaper listing of the same model appeared: that is the price now
  assert.equal(PT.unitChange(UNIT, "cpu-x", min, now, 30).to, 4000);
  assert.equal(PT.unitChange(UNIT, "cpu-gone", min, now, 30), null);
  assert.equal(PT.unitChange(UNIT, "nope", min, now, 30), null);
});

test("unitChange: rows from before v0.10.0 have no idx and fall back to the value", () => {
  const old = PT.parseTable("ts,series,value,n\n2026-12-12T00:16:39+08:00,g,100,5\n2026-12-14T00:04:38+08:00,g,110,5");
  assert.ok(Math.abs(PT.unitChange(old, "g", median, now, 30).pct - 0.1) < 1e-9);
});

test("sampleWarning: medians of 1 or 2 listings only", () => {
  assert.equal(PT.sampleWarning(1, "median"), "⚠ 樣本少（n=1）");
  assert.equal(PT.sampleWarning(2, "median"), "⚠ 樣本少（n=2）");
  for (const n of [0, 3, 68, "", undefined]) assert.equal(PT.sampleWarning(n, "median"), null);
  assert.equal(PT.sampleWarning(1, "min"), null);    // a CPU model normally has one listing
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

test("movesOf/fmtMoves read by header; old rows show —", () => {
  const rows = PT.parseTable(CHAIN_MIXED);
  assert.equal(rows[0].up, "");                // 舊列：欄位不存在 -> 空字串
  assert.equal(PT.movesOf(rows[0]), null);
  assert.equal(PT.fmtMoves(rows[0]), "—");
  assert.deepEqual(PT.movesOf(rows[2]), { up: 3, down: 5, added: 2, removed: 1 });
  assert.equal(PT.fmtMoves(rows[2]), "↑3 ↓5");
  assert.equal(PT.fmtMoves(null), "—");
  // a reordered header still works (by name, not position)
  const re = PT.parseTable("up,down,ts,category,added,removed\n7,2,2026-12-16T05:44:50+08:00,ram,0,0");
  assert.equal(PT.fmtMoves(re[0]), "↑7 ↓2");
  // blank cells (first fetch ever) -> —
  const blank = PT.parseTable("ts,category,matched,ratio,index,up,down,added,removed\n2026-12-12T00:16:39+08:00,ram,0,,100.0000,,,,");
  assert.equal(PT.fmtMoves(blank[0]), "—");
});

test("chainSummary adds up the latest fetch only", () => {
  const sum = PT.chainSummary(PT.parseTable(CHAIN_MIXED));
  assert.equal(sum.ts, "2026-12-16T05:44:50+08:00");
  assert.deepEqual([sum.changed, sum.up, sum.down, sum.added, sum.removed], [9, 3, 6, 2, 5]);
  const text = PT.fmtChainSummary(sum);
  // the time is in Asia/Taipei (fmtDate's own format, which varies a little by ICU)
  assert.ok(text.startsWith(`最近一次抓取（${PT.fmtDate(Date.parse("2026-12-16T05:44:50+08:00"), true)}）：`), text);
  assert.match(PT.fmtDate(sum.t, true), /2026.12.16.*05:44/);
  assert.match(text, /全站 9 件調價、3 件漲、6 件跌、2 件新增、5 件下架$/);
});

test("chainSummary on old-only data says —", () => {
  const old = CHAIN_MIXED.split("\n").slice(0, 3).join("\n");
  const sum = PT.chainSummary(PT.parseTable(old));
  assert.equal(sum.changed, null);
  assert.match(PT.fmtChainSummary(sum), /：—（調價統計從 v0\.9\.0 之後的抓取開始記錄）$/);
  assert.equal(PT.chainSummary([]), null);
  assert.equal(PT.fmtChainSummary(null), "還沒有抓取資料。");
});
