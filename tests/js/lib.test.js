// Run with: node --test tests/js/*.test.js   (pytest runs it via tests/test_site.py)
const test = require("node:test");
const assert = require("node:assert/strict");
const PT = require("../../site/lib.js");

const DAY = 86400000;
const now = Date.parse("2026-12-31T12:00:00+08:00");

test("parseCsv skips header and bad lines", () => {
  const rows = PT.parseCsv("ts,id,price\n2026-12-11T10:17:00+08:00,a,100\n\nbad\n2026-12-12T10:17:00+08:00,b,x\n");
  assert.equal(rows.length, 1);
  assert.deepEqual([rows[0].id, rows[0].price], ["a", 100]);
  assert.equal(rows[0].t, Date.parse("2026-12-11T02:17:00Z"));
});

test("seriesFor filters by id and sorts", () => {
  const rows = PT.parseCsv("ts,id,price\n2026-12-12T10:17:00+08:00,a,90\n2026-12-11T10:17:00+08:00,a,100\n2026-12-11T10:17:00+08:00,b,5\n");
  assert.deepEqual(PT.seriesFor(rows, "a").map((p) => p.price), [100, 90]);
});

test("stats: min/max/30-day change", () => {
  const s = [
    { t: now - 60 * DAY, price: 1000 },
    { t: now - 40 * DAY, price: 1200 },  // in effect 30 days ago
    { t: now - 20 * DAY, price: 800 },
    { t: now - 5 * DAY, price: 900 },
  ];
  const st = PT.stats(s, now, 30);
  assert.equal(st.current, 900);
  assert.deepEqual([st.min, st.minAt], [800, now - 20 * DAY]);
  assert.deepEqual([st.max, st.maxAt], [1200, now - 40 * DAY]);
  assert.equal(st.change.from, 1200);
  assert.equal(st.change.partial, false);
  assert.ok(Math.abs(st.change.pct - -0.25) < 1e-9);
});

test("stats: young item measures from first price", () => {
  const s = [{ t: now - 3 * DAY, price: 500 }, { t: now - DAY, price: 550 }];
  const st = PT.stats(s, now, 30);
  assert.equal(st.change.partial, true);
  assert.equal(st.change.since, now - 3 * DAY);
  assert.ok(Math.abs(st.change.pct - 0.1) < 1e-9);
});

test("stats: min/max keep the first time reached", () => {
  const s = [{ t: 1, price: 5 }, { t: 2, price: 7 }, { t: 3, price: 5 }];
  const st = PT.stats(s, 10, 30);
  assert.equal(st.minAt, 1);
  assert.equal(PT.stats([], 10), null);
});

test("stepData extends last price to now", () => {
  const [xs, ys] = PT.stepData([{ t: 1000, price: 1 }, { t: 2000, price: 2 }], 5000);
  assert.deepEqual(xs, [1, 2, 5]);
  assert.deepEqual(ys, [1, 2, 2]);
});

test("matchQuery: NFKC, case-insensitive, all terms", () => {
  const it = { name: "金士頓 FURY Beast DDR5-6000 16G*2（黑）" };
  assert.ok(PT.matchQuery(it, "ddr5 16g"));
  assert.ok(PT.matchQuery(it, "ＤＤＲ５"));
  assert.ok(PT.matchQuery(it, "  "));
  assert.ok(!PT.matchQuery(it, "ddr4 16g"));
});

test("trend / sale / suspect / formatting", () => {
  assert.equal(PT.trend({ price: 10, prev_price: 12 }), "down");
  assert.equal(PT.trend({ price: 12, prev_price: 10 }), "up");
  assert.equal(PT.trend({ price: 12, prev_price: null }), null);
  assert.ok(PT.isSale({ flags: ["下殺到 12/31"] }));
  assert.ok(PT.isSuspect({ flags: ["suspect"] }));
  assert.equal(PT.fmtPrice(38467), "$38,467");
  assert.equal(PT.fmtPct(0.1234), "+12.3%");
  assert.equal(PT.fmtPct(-0.05), "-5.0%");
});

test("sorters", () => {
  const items = [{ price: 3, changed_at: "2026-12-11T10:17:00+08:00" },
                 { price: 1, changed_at: "2026-12-12T10:17:00+08:00" }];
  assert.deepEqual(items.slice().sort(PT.sorters.priceAsc).map((i) => i.price), [1, 3]);
  assert.deepEqual(items.slice().sort(PT.sorters.recent).map((i) => i.price), [1, 3]);
});

test("parseTable: header CSV to objects with numbers", () => {
  const rows = PT.parseTable("date,build,total,parts_found,parts_total\n2026-12-11,my-2025,35038,3,8\n\n");
  assert.deepEqual(rows, [{ date: "2026-12-11", build: "my-2025", total: 35038, parts_found: 3, parts_total: 8 }]);
  assert.deepEqual(PT.parseTable(""), []);
});

test("rowComplete: explicit column, old rows fall back to parts count", () => {
  assert.equal(PT.rowComplete({ complete: "true", parts_found: 6, parts_total: 8 }), true);
  assert.equal(PT.rowComplete({ complete: "false", parts_found: 8, parts_total: 8 }), false);
  assert.equal(PT.rowComplete({ parts_found: 8, parts_total: 8 }), true);
  assert.equal(PT.rowComplete({ parts_found: 7, parts_total: 8 }), false);
});

test("buildChartData: incomplete days are split out so they do not look like a drop", () => {
  const rows = PT.parseTable(
    "date,build,total,parts_found,parts_total,complete\n" +
    "2026-12-11,b,42000,8,8,true\n" +
    "2026-12-09,b,42500,8,8,true\n" +
    "2026-12-10,b,30000,6,8,false\n");
  const [xs, full, part] = PT.buildChartData(rows);
  assert.equal(xs.length, 3);
  assert.ok(xs[0] < xs[1] && xs[1] < xs[2]);
  assert.deepEqual(full, [42500, null, 42000]);
  assert.deepEqual(part, [null, 30000, null]);
});

test("buildShortfall: headline only when parts are missing", () => {
  const b = { complete: false, parts_found: 6, parts_total: 8, total: 42128, purchase_total: 50000,
              missing: ["顯示卡", "電源"] };
  assert.equal(PT.buildShortfall(b), "已找到 6/8 項，合計 $42,128（缺：顯示卡、電源，無法與當初比較）");
  assert.equal(PT.buildShortfall(Object.assign({}, b, { purchase_total: null })),
    "已找到 6/8 項，合計 $42,128（缺：顯示卡、電源）");
  assert.equal(PT.buildShortfall({ complete: false, parts_found: 1, parts_total: 2, total: 100,
    parts: [{ part: "CPU", found: true }, { part: "主機板", found: false }] }),
    "已找到 1/2 項，合計 $100（缺：主機板）");
  assert.equal(PT.buildShortfall({ complete: true }), null);
});
