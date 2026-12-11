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

// ---- priceStanding（PR8：現在價位在歷史區間的位置） ------------------------
const at = (daysAgo) => now - daysAgo * DAY;
const P = (daysAgo, value, extra) => Object.assign({ ts: at(daysAgo), value }, extra || {});

test("priceStanding: time-weighted, not per row", () => {
  // 1000 held 29 days, 900 one day, 800 one day; now 850 since the last day
  const pts = [P(31, 1000), P(2, 900), P(1, 800), P(0.5, 850)];
  const st = PT.priceStanding(pts, 850, { now });
  // time above 850: 1000 for 29 d + 900 for 1 d = 30 of 31 days
  assert.ok(Math.abs(st.pctCheaper - (30 / 31) * 100) < 1e-9, String(st.pctCheaper));
  // per-row it would be 2 of 4 rows = 50%
  assert.notEqual(Math.round(st.pctCheaper), 50);
  assert.equal(st.status, "low");
  assert.deepEqual([st.min, st.max, st.nSamples, st.levels], [800, 1000, 4, 4]);
  assert.equal(st.median, 1000);  // time-weighted median
  assert.equal(st.since, at(31));
  assert.ok(Math.abs(st.spanDays - 31) < 1e-9);
});

test("priceStanding: ISO ts strings and {t, v} points work the same", () => {
  const iso = [{ ts: "2026-11-01T10:00:00+08:00", value: 100 }, { ts: "2026-11-20T10:00:00+08:00", value: 120 },
    { ts: "2026-12-20T10:00:00+08:00", value: 90 }];
  const tv = iso.map((p) => ({ t: Date.parse(p.ts), v: p.value }));
  assert.deepEqual(PT.priceStanding(iso, 110, { now }), PT.priceStanding(tv, 110, { now }));
});

test("priceStanding: thresholds 80 / 20", () => {
  // 10 days each at 100, 200, 300, 400, 500 -> 50 days total
  const pts = [P(50, 500), P(40, 400), P(30, 300), P(20, 200), P(10, 100)];
  const s = (cur) => PT.priceStanding(pts, cur, { now });
  assert.equal(s(150).pctCheaper, 80); assert.equal(s(150).status, "low");
  assert.equal(s(250).pctCheaper, 60); assert.equal(s(250).status, "mid");
  assert.equal(s(450).pctCheaper, 20); assert.equal(s(450).status, "high");
  assert.equal(s(350).status, "mid");
});

test("priceStanding: learning boundary 13 vs 14 days", () => {
  const mk = (days) => [P(days, 100), P(days * 2 / 3, 110), P(days / 3, 90)];
  const s13 = PT.priceStanding(mk(13), 95, { now });
  assert.equal(s13.status, "learning");
  assert.equal(s13.pctCheaper, null);
  const s14 = PT.priceStanding(mk(14), 95, { now });
  assert.notEqual(s14.status, "learning");
  assert.ok(s14.pctCheaper > 0);
});

test("priceStanding: learning boundary 2 vs 3 price levels", () => {
  const two = [P(40, 100), P(20, 120), P(10, 100)];
  assert.equal(PT.priceStanding(two, 100, { now }).levels, 2);
  assert.equal(PT.priceStanding(two, 100, { now }).status, "learning");
  const three = [P(40, 100), P(20, 120), P(10, 110)];
  assert.equal(PT.priceStanding(three, 110, { now }).levels, 3);
  assert.notEqual(PT.priceStanding(three, 110, { now }).status, "learning");
});

test("priceStanding: suspect and value <= 0 are left out with their time", () => {
  const clean = [P(40, 100), P(30, 120), P(20, 110)];
  const dirty = [P(40, 100), P(35, 9999, { suspect: true }), P(34, 0), P(33, -5),
    P(32.5, 50, { flags: ["suspect"] }), P(32, null), P(30, 120), P(20, 110)];
  const a = PT.priceStanding(clean, 105, { now });
  const b = PT.priceStanding(dirty, 105, { now });
  assert.deepEqual([b.min, b.max, b.levels, b.nSamples], [100, 120, 3, 3]);
  // the 8 excluded days count nowhere: 100 for 5 d, 120 for 10, 110 for 20 -> 30 of 35
  assert.ok(Math.abs(b.pctCheaper - (30 / 35) * 100) < 1e-9, String(b.pctCheaper));
  assert.ok(Math.abs(a.pctCheaper - (30 / 40) * 100) < 1e-9);
  assert.ok(Math.abs(b.spanDays - 35) < 1e-9);
});

test("priceStanding: current above all-time max -> 0, below min -> 100", () => {
  const pts = [P(40, 100), P(30, 120), P(20, 110)];
  const hi = PT.priceStanding(pts, 130, { now });
  assert.deepEqual([hi.pctCheaper, hi.status], [0, "high"]);
  const lo = PT.priceStanding(pts, 90, { now });
  assert.deepEqual([lo.pctCheaper, lo.status], [100, "low"]);
});

test("priceStanding: windowDays only looks at the last N days", () => {
  // long cheap past (100), then 30 days at 200/210/190
  const pts = [P(200, 100), P(30, 200), P(20, 210), P(10, 190)];
  const all = PT.priceStanding(pts, 195, { now });
  const w = PT.priceStanding(pts, 195, { now, windowDays: 30 });
  assert.equal(all.status, "high");
  assert.equal(w.min, 190);
  assert.equal(w.since, at(30));
  assert.ok(Math.abs(w.spanDays - 30) < 1e-9);
  assert.ok(Math.abs(w.pctCheaper - (20 / 30) * 100) < 1e-9);
  // a point that started before the window still counts from the window start
  const w2 = PT.priceStanding(pts, 195, { now, windowDays: 25 });
  assert.equal(w2.since, at(25));
  assert.equal(w2.nSamples, 3);
});

test("priceStanding: empty, single point, bad current never throw", () => {
  const e = PT.priceStanding([], 100, { now });
  assert.deepEqual([e.status, e.pctCheaper, e.min, e.median, e.max, e.since, e.nSamples, e.spanDays],
    ["learning", null, null, null, null, null, 0, 0]);
  assert.equal(PT.priceStanding(undefined, 100, { now }).status, "learning");
  const one = PT.priceStanding([P(1, 500)], 500, { now });
  assert.deepEqual([one.status, one.nSamples, one.min, one.max], ["learning", 1, 500, 500]);
  const atNow = PT.priceStanding([{ ts: now, value: 500 }], 500, { now });
  assert.deepEqual([atNow.status, atNow.median], ["learning", 500]);
  assert.equal(PT.priceStanding([P(1, 500)], null, { now }).status, null);
  assert.equal(PT.priceStanding([P(1, 500)], 0, { now }).status, null);
  // future points (clock skew) are ignored
  assert.equal(PT.priceStanding([P(-1, 500)], 500, { now }).nSamples, 0);
});

test("priceStanding: synthetic 45-day series with many changes", () => {
  // changes every 3 days cycling 1000, 950, 1100, 1050, 980
  const cyc = [1000, 950, 1100, 1050, 980];
  const pts = [];
  for (let i = 0; i < 15; i++) pts.push(P(45 - i * 3, cyc[i % 5]));
  const st = PT.priceStanding(pts, 960, { now });
  // above 960: everything except 950 -> 4 of 5 equal slices
  assert.ok(Math.abs(st.pctCheaper - 80) < 1e-9, String(st.pctCheaper));
  assert.equal(st.status, "low");
  assert.equal(st.median, 1000);
  const lab = PT.standingLabel(st);
  assert.equal(lab.text, "接近低點");
  assert.equal(lab.icon, "▼");
  assert.match(lab.detail, /比過去 80% 的時間便宜（最低 NT\$950／中位 NT\$1,000／最高 NT\$1,100）/);
  assert.equal(PT.standingLabel(PT.priceStanding(pts, 1060, { now })).text, "偏貴");
  assert.equal(PT.standingLabel(PT.priceStanding(pts, 1020, { now })).text, "價位中等");
});

test("standingLabel: learning never says cheap or expensive", () => {
  const lab = PT.standingLabel(PT.priceStanding([P(3.5, 500), P(1, 480)], 480, { now }));
  assert.equal(lab.cls, "learning");
  assert.equal(lab.text, "資料累積中（已 3 天）");
  assert.doesNotMatch(lab.text + lab.detail, /便宜|貴|低點|中位|最高/);
  assert.equal(PT.standingLabel(PT.priceStanding([P(0.2, 500)], 500, { now })).text, "資料累積中（未滿 1 天）");
  assert.equal(PT.standingLabel(PT.priceStanding([P(1, 500)], null, { now })), null);
  assert.equal(PT.standingLabel(null), null);
});

test("standingLabel: shown % never crosses the thresholds", () => {
  const mk = (p) => PT.standingLabel({ status: p >= 80 ? "low" : p <= 20 ? "high" : "mid", pctCheaper: p,
    min: 1, median: 2, max: 3 });
  assert.match(mk(79.6).detail, /79%/);
  assert.match(mk(20.4).detail, /21%/);
  assert.match(mk(100).detail, /所有時間都便宜/);
  assert.match(mk(0).detail, /沒有比現在更貴/);
});

test("fmtNT and fmtYMD", () => {
  assert.equal(PT.fmtNT(12345), "NT$12,345");
  assert.equal(PT.fmtNT(3.456, "NT$/GB"), "NT$3.46/GB");
  assert.equal(PT.fmtNT(1234.5, "NT$/TB"), "NT$1,235/TB");
  assert.equal(PT.fmtNT(null), "—");
  assert.equal(PT.fmtYMD(Date.parse("2026-12-11T16:30:00Z")), "2026-12-12");
});
