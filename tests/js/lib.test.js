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

test("sale / suspect / formatting", () => {
  assert.ok(PT.isSale({ flags: ["下殺到 12/31"] }));
  assert.ok(PT.isSuspect({ flags: ["suspect"] }));
  assert.equal(PT.fmtPrice(38467), "$38,467");
  assert.equal(PT.fmtPct(0.1234), "+12.3%");
  assert.equal(PT.fmtPct(-0.05), "-5.0%");
  assert.deepEqual([PT.fmtMove(-0.1104), PT.fmtMove(0.004), PT.fmtMove(0.0004), PT.fmtMove(null)],
    ["▼ 11.0%", "▲ 0.4%", "持平", "—"]);
  assert.deepEqual([PT.moveClass(-0.11), PT.moveClass(0.004), PT.moveClass(0.0004)], ["down", "up", "flat"]);
  // one listing: 72,912 -> 72,888 is a price cut, however small
  assert.deepEqual([PT.fmtMove(-0.0003, true), PT.moveClass(-0.0003, true)], ["▼ 0.0%", "down"]);
  assert.deepEqual([PT.fmtMove(0, true), PT.moveClass(0, true)], ["持平", "flat"]);
  assert.equal(PT.spaced("看全部CPU，改用RTX 5060 Ti 8G最低價"), "看全部 CPU，改用 RTX 5060 Ti 8G 最低價");
});

test("dates are Asia/Taipei, 24-hour", () => {
  const t = Date.parse("2026-12-21T19:50:45Z");
  assert.equal(PT.fmtDayTime(t), "12/22 03:50");
  assert.equal(PT.fmtDay(t, now), "12/22");
  assert.equal(PT.fmtDay(t, Date.parse("2027-01-05T00:00:00Z")), "2026/12/22");
  assert.equal(PT.fmtDayTime(Date.parse("2026-12-21T16:05:00Z")), "12/22 00:05");
});

test("freshness: late after 30 hours", () => {
  const t = Date.parse("2026-12-22T03:50:00+08:00");
  assert.deepEqual(PT.freshness(t, t + 29 * 3600000), { stale: false, text: "12/22 03:50 檢查過" });
  assert.deepEqual(PT.freshness(t, t + 31 * 3600000), { stale: true, text: "12/22 03:50 之後沒更新" });
  assert.equal(PT.freshness(null, t), null);
  assert.equal(PT.freshness(NaN, t), null);
});

// ---- home page -------------------------------------------------------------------

const CATS = [{ name: "筆電｜平板｜穿戴配件", slug: "cat-2c008d" }, { name: "處理器 CPU", slug: "cpu" }, { name: "顯示卡VGA", slug: "vga" }];
const HOME = { q: "", cat: "", view: "down", sort: "page" };

test("readState / writeState: every state survives the address", () => {
  assert.deepEqual(PT.readState("", CATS), HOME);
  assert.equal(PT.writeState(HOME), "");
  const states = [{ view: "up" }, { cat: "vga", view: "all" }, { cat: "cpu", view: "all", sort: "priceAsc" }, { q: "5070 Ti" },
    { q: "9600X", cat: "cpu", sort: "priceDesc" }, { q: "金士頓 32G", view: "all" }].map((x) => Object.assign({}, HOME, x));
  for (const s of states) assert.deepEqual(PT.readState(PT.writeState(s), CATS), s, PT.writeState(s));
  // the order only belongs to a full list or a search
  assert.equal(PT.writeState(Object.assign({}, HOME, { sort: "priceAsc" })), "");
});

test("readState: links from before v0.12.0 and nonsense", () => {
  assert.equal(PT.readState("?cat=" + encodeURIComponent("處理器 CPU"), CATS).cat, "cpu");
  assert.deepEqual(PT.readState("?sort=recent", CATS), Object.assign({}, HOME, { view: "all", sort: "recent" }));
  assert.deepEqual(PT.readState("?cat=nope&view=x&sort=toString", CATS), HOME);
  assert.deepEqual(PT.readState("?cat=cpu", undefined), HOME);
});

test("pickMovers: one direction, the parts first, biggest change first", () => {
  const items = [{ id: "nb", category: "cat-2c008d", pct: -0.5 }, { id: "a", category: "cpu", pct: -0.02 }, { id: "b", category: "vga", pct: -0.11 },
    { id: "c", category: "vga", pct: 0.03 }];
  const ids = (cat, view) => PT.pickMovers(items, cat, view).map((l) => l.map((x) => x.id));
  assert.deepEqual(ids("", "down"), [["b", "a"], ["nb"]]);
  assert.deepEqual(ids("", "up"), [["c"], []]);
  assert.deepEqual(ids("cat-2c008d", "down"), [["nb"], []]);
  assert.deepEqual(ids("cpu", "up"), [[], []]);
});

test("categories: short labels and display order", () => {
  assert.deepEqual([PT.catLabel("cpu", "處理器 CPU"), PT.catLabel("ups", "UPS不斷電"), PT.catLabel("x")], ["CPU", "UPS不斷電", "x"]);
  assert.deepEqual(["ups", "vga", "cpu"].sort((a, b) => PT.coreRank(a) - PT.coreRank(b)), ["cpu", "vga", "ups"]);
});

// ---- charts ----------------------------------------------------------------------

test("clip / relative: the change since a day, starting from the value valid then", () => {
  const pts = [{ t: 0, v: 100 }, { t: 10, v: 110 }, { t: 20, v: 99 }];
  assert.deepEqual(PT.clip(pts, 15), [{ t: 15, v: 110 }, { t: 20, v: 99 }]);
  assert.deepEqual(PT.clip(pts, -5), pts);
  assert.deepEqual(PT.clip(pts, 30), [{ t: 30, v: 99 }]);
  assert.deepEqual(PT.relative(PT.clip(pts, 15)).map((p) => +p.v.toFixed(3)), [0, -0.1]);
  assert.deepEqual(PT.relative([{ t: 1, v: null }]), []);
});

test("stepData: every x carries the value that was valid there", () => {
  const [xs, ys] = PT.stepData([{ t: 0, v: 1 }, { t: 1000, v: 2 }], 2000, 4);
  assert.deepEqual(xs, [0, 0.5, 1, 1.5, 2]);
  assert.deepEqual(ys, [1, 1, 2, 2, 2]);
  assert.deepEqual(PT.stepData([{ t: 0, v: 1 }, { t: 1000, v: null }], 2000, 2)[1], [1, null, null]);
  assert.deepEqual(PT.stepData([], 2000), [[], []]);
  assert.deepEqual(PT.stepData([{ t: 5000, v: 7 }], 5000)[1], [7]);
});

test("yRange: never from zero, room above and below a flat price", () => {
  assert.deepEqual(PT.yRange([100, null, 100], 2), [98, 102]);
  assert.deepEqual(PT.yRange([100, 200], 2), [90, 210]);
  assert.deepEqual(PT.yRange([null], 2), [0, 1]);
});

test("sparkPath: stepped, on a shared scale, cut where the data stops", () => {
  const o = { from: 0, to: 100, span: 0.02, w: 100, h: 28 };
  assert.equal(PT.sparkPath([{ t: 0, v: 0 }, { t: 50, v: 0.01 }], o), "M0.0 14.0H50.0V8.0H100.0");
  assert.equal(PT.sparkPath([{ t: 0, v: 0 }, { t: 50, v: null }], o), "M0.0 14.0H50.0");
  assert.equal(PT.sparkPath([{ t: 0, v: -0.5 }], o), "M0.0 26.0H100.0");  // beyond the scale: at the edge
  assert.equal(PT.sparkPath([], o), "");
  assert.equal(PT.spanOf([[{ v: 0.01 }, { v: null }], [{ v: -0.03 }]], 0.02), 0.03);
  assert.equal(PT.spanOf([[]], 0.02), 0.02);
});

// ---- listings --------------------------------------------------------------------

test("lastMove: only changes we saw, whatever the shop's own mark says", () => {
  // real case: the shop still prints 43,990, but the last change was 30,990 -> 31,990 (dearer)
  const it = { price: 31990, prev_price: 43990, our_prev_price: 30990, changed_at: "2026-12-15T01:31:55+08:00" };
  const m = PT.lastMove(it);
  assert.deepEqual([m.dir, m.from, m.to], ["up", 30990, 31990]);
  assert.equal(PT.fmtDay(m.at, now), "12/15");
  // only the shop's mark: no arrow, the old price is shown as such
  const shop = { price: 100, prev_price: 120, our_prev_price: null, changed_at: "2026-12-12T00:16:00+08:00" };
  assert.equal(PT.lastMove(shop), null);
  assert.equal(PT.shopPrev(shop), 120);
  assert.equal(PT.shopPrev({ price: 100, prev_price: 110, our_prev_price: 110 }), null);
  assert.equal(PT.shopPrev({ price: 100, prev_price: null, our_prev_price: null }), null);
});

test("sorters", () => {
  const items = [{ price: 3, our_prev_price: 4, changed_at: "2026-12-11T10:17:00+08:00" },
                 { price: 1, our_prev_price: 2, changed_at: "2026-12-12T10:17:00+08:00" }];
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

test("boughtFor: what a part cost, against today's price", () => {
  const cpu = PT.boughtFor({ purchase_price: 8050, subtotal: 7250 });
  assert.equal(cpu.text, "當初 $8,050");
  assert.equal(PT.fmtMove(cpu.pct, true), "▼ 9.9%");
  assert.equal(PT.fmtMove(PT.boughtFor({ purchase_price: 3288, subtotal: 19000 }).pct, true), "▲ 477.9%");
  // not sold now: nothing to compare with
  assert.deepEqual(PT.boughtFor({ purchase_price: 13690, subtotal: null }), { text: "當初 $13,690", pct: null });
  // only the sum with another part is known: a percentage would be wrong
  assert.deepEqual(PT.boughtFor({ purchase_price: 2679, purchase_with: "散熱器", subtotal: 2390 }), { text: "當初和散熱器共 $2,679", pct: null });
  assert.equal(PT.boughtFor({ subtotal: 100 }), null);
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

// ---- priceStanding ---------------------------------------------------------------
const at = (daysAgo) => now - daysAgo * DAY;
const P = (daysAgo, value, extra) => Object.assign({ ts: at(daysAgo), value }, extra || {});
const status = (pts, cur) => PT.priceStanding(pts, cur, { now }).status;

test("priceStanding: rank is time-weighted, equal time counts half", () => {
  // 1000 for 29 days, 900 one day, 800 half a day, 850 since then
  const pts = [P(31, 1000), P(2, 900), P(1, 800), P(0.5, 850)];
  const st = PT.priceStanding(pts, 850, { now });
  assert.ok(Math.abs(st.rank - ((30 + 0.25) / 31) * 100) < 1e-9, String(st.rank));
  assert.deepEqual([st.min, st.minAt, st.max, st.maxAt], [800, at(1), 1000, at(31)]);
  assert.equal(st.since, at(31));
  assert.ok(Math.abs(st.spanDays - 31) < 1e-9);
});

test("priceStanding: ISO ts strings and {t, v} points work the same", () => {
  const iso = [{ ts: "2026-11-01T10:00:00+08:00", value: 100 }, { ts: "2026-11-20T10:00:00+08:00", value: 120 },
    { ts: "2026-12-20T10:00:00+08:00", value: 90 }];
  const tv = iso.map((p) => ({ t: Date.parse(p.ts), v: p.value }));
  assert.deepEqual(PT.priceStanding(iso, 110, { now }), PT.priceStanding(tv, 110, { now }));
});

test("priceStanding: back to normal after a sale is the usual price, not a dear one", () => {
  // before 0.11.0 this said 偏貴, because it had never been dearer
  assert.equal(status([P(60, 1000), P(20, 800), P(13, 1000)], 1000), "mid");
});

test("priceStanding: one price change is enough for a verdict", () => {
  // the 9600X: 8150 for 4 days, then 7250
  const st = PT.priceStanding([P(15, 8150), P(11, 7250)], 7250, { now });
  assert.equal(st.status, "low");
  assert.equal(PT.standingLabel(st, "NT$", now).facts, "記錄以來最低 $7,250（12/20）、最高 $8,150（12/16）");
  // just got dearer: high; the same price after two months: that is what it costs now
  assert.equal(status([P(20, 100), P(2, 110)], 110), "high");
  assert.equal(status([P(80, 100), P(60, 110)], 110), "mid");
});

test("priceStanding: a range below 2% is flat", () => {
  // NVMe 1TB: 6649 -> 6632.5 -> 6666 used to be 偏貴
  assert.equal(status([P(20, 6649), P(15, 6632.5), P(10, 6666)], 6666), "flat");
  assert.equal(status([P(20, 100)], 100), "flat");
  assert.equal(status([P(20, 100), P(10, 101.9)], 101.9), "flat");
  assert.equal(status([P(20, 100), P(5, 102)], 102), "high");
});

test("priceStanding: near the lowest means within 1%", () => {
  const pts = [P(40, 1000), P(30, 1200), P(20, 1100)];
  assert.equal(status(pts, 1010), "low");
  assert.equal(status(pts, 1011), "mid");
  assert.equal(status(pts, 900), "low");
  assert.equal(status(pts, 1300), "high");
});

test("priceStanding: no verdict before 14 days", () => {
  const mk = (days) => [P(days, 100), P(days / 2, 120)];
  const s13 = PT.priceStanding(mk(13.9), 120, { now });
  assert.deepEqual([s13.status, s13.rank], ["learning", null]);
  assert.notEqual(PT.priceStanding(mk(14), 120, { now }).status, "learning");
});

test("priceStanding: suspect and value <= 0 are left out with their time", () => {
  const dirty = [P(40, 100), P(35, 9999, { suspect: true }), P(34, 0), P(33, -5),
    P(32.5, 50, { flags: ["suspect"] }), P(32, null), P(30, 120), P(20, 110)];
  const b = PT.priceStanding(dirty, 105, { now });
  assert.deepEqual([b.min, b.max], [100, 120]);
  // the excluded days count nowhere: 100 for 5 d, 120 for 10, 110 for 20 -> 30 of 35
  assert.ok(Math.abs(b.rank - (30 / 35) * 100) < 1e-9, String(b.rank));
  assert.ok(Math.abs(b.spanDays - 35) < 1e-9);
});

test("priceStanding: windowDays only looks at the last N days", () => {
  const pts = [P(200, 100), P(30, 200), P(20, 210), P(10, 190)];
  const w = PT.priceStanding(pts, 191, { now, windowDays: 25 });
  assert.deepEqual([w.min, w.since, w.status], [190, at(25), "low"]);  // 200 still counts from the window start
  assert.ok(Math.abs(w.spanDays - 25) < 1e-9);
  assert.equal(status(pts, 191), "high");  // against 170 days at 100
});

test("priceStanding: empty, single point, bad current never throw", () => {
  const e = PT.priceStanding([], 100, { now });
  assert.deepEqual([e.status, e.rank, e.min, e.max, e.since, e.spanDays], ["learning", null, null, null, null, 0]);
  assert.equal(PT.priceStanding(undefined, 100, { now }).status, "learning");
  assert.equal(PT.priceStanding([{ ts: now, value: 500 }], 500, { now }).status, "learning");
  assert.equal(status([P(1, 500)], null), null);
  assert.equal(status([P(1, 500)], 0), null);
  assert.equal(PT.priceStanding([P(-1, 500)], 500, { now }).since, null);  // future points (clock skew)
});

test("standingLabel: text, icon and the numbers behind it", () => {
  const lab = (pts, cur) => PT.standingLabel(PT.priceStanding(pts, cur, { now }), "NT$", now);
  const pts = [P(40, 1000), P(30, 1200), P(3, 1100)];
  assert.deepEqual([lab(pts, 1000).icon, lab(pts, 1000).text], ["▼", "接近最低"]);
  assert.deepEqual([lab(pts, 1100).icon, lab(pts, 1100).text], ["◆", "平常價"]);
  assert.deepEqual([lab(pts, 1300).icon, lab(pts, 1300).text], ["▲", "偏貴"]);
  assert.deepEqual([lab([P(20, 500)], 500).text, lab([P(20, 500)], 500).facts], ["持平", "記錄 20 天，價格沒變過"]);
  assert.equal(PT.standingLabel(null), null);
  assert.equal(PT.standingLabel(PT.priceStanding([P(1, 500)], null, { now })), null);
  assert.match(PT.standingLabel(PT.priceStanding(pts, 1100, { now }), "NT$/GB", now).facts, /最低 \$1,000\/GB/);
});

test("standingLabel: learning never says cheap or expensive", () => {
  const lab = PT.standingLabel(PT.priceStanding([P(3.5, 500), P(1, 480)], 480, { now }), "NT$", now);
  assert.deepEqual([lab.cls, lab.text], ["learning", "才記錄 3 天"]);
  assert.equal(lab.facts, "記錄以來最低 $480（12/30）、最高 $500（12/28）；滿 14 天才判斷高低");
  const fresh = PT.standingLabel(PT.priceStanding([P(0.2, 500)], 500, { now }), "NT$", now);
  assert.equal(PT.fmtDay(PT.learnedAt(at(3.5)), now), "2027/01/11");
  assert.deepEqual([fresh.text, fresh.facts], ["剛開始記錄", "記錄 1 天，價格沒變過；滿 14 天才判斷高低"]);
});
