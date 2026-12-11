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
