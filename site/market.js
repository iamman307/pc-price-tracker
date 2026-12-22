/* 行情：data/index/chain.csv（各分類）、unit.csv + series.json（各型號） */
(function () {
  "use strict";
  const { $, el } = App;
  const DAYS = 30;
  // [group in series.json, chip, category slug]
  const GROUPS = [["cpu", "CPU", "cpu"], ["gpu", "顯示卡", "vga"], ["dram", "記憶體", "ram"], ["ssd", "SSD", "m-2-ssd"],
    ["hdd", "HDD", "2-5-3-5-hdd"]];
  const now = Date.now(), since = now - DAYS * 86400000;

  /** the part of the points that the % is about, as change against its first value */
  const trendOf = (points) => PT.relative(PT.clip(points, since));

  /** time axis and height shared by the small lines of one list */
  function scale(trends, least) {
    const first = trends.filter((t) => t.length).map((t) => t[0].t);
    return { from: Math.min(...first, now - 86400000), to: now, span: PT.spanOf(trends, least) };
  }

  /** a row that opens its chart right below itself */
  function opener(cls, cells, fill) {
    const box = el("div", { class: "open", hidden: "" });
    const b = el("button", { type: "button", class: cls, "aria-expanded": "false" }, cells);
    b.addEventListener("click", () => {
      const open = box.hidden;
      box.hidden = !open;
      b.setAttribute("aria-expanded", String(open));
      box.replaceChildren();
      if (open) fill(box);
    });
    return el("li", null, b, box);
  }

  function drawInto(box, chart, ...below) {
    const c = el("div");
    box.append(c, ...below.filter(Boolean));
    App.chart(c, chart);  // needs its width, so after it is on the page
  }

  // -- 各分類走勢 -----------------------------------------------------------------

  function categories(rows, names) {
    const slugs = [...new Set(rows.map((r) => r.category))].sort((a, b) => PT.coreRank(a) - PT.coreRank(b));
    if (!slugs.length) return App.showError("還沒有行情資料。");
    const list = slugs.map((slug) => {
      const points = PT.pointsOf(rows, "category", slug, "index");
      return { slug, points, trend: trendOf(points), change: PT.changeOver(points, now, DAYS) };
    });
    const core = list.filter((x) => PT.isCore(x.slug)), rest = list.filter((x) => !PT.isCore(x.slug));
    const o = scale(list.map((x) => x.trend), 0.01);
    const coreScale = Object.assign({}, o, { span: PT.spanOf(core.map((x) => x.trend), 0.01) });

    const row = (x, wide) => {
      const name = PT.catLabel(x.slug, names[x.slug]), moves = PT.movesSince(rows, x.slug, since);
      const last = rows.filter((r) => r.category === x.slug).pop();
      const li = opener("trend", [
        el("span", { class: "n" }, name),
        App.spark(x.trend, wide ? o : coreScale),
        el("span", { class: "v" }, x.change ? App.move(x.change.pct) : "—"),
        el("span", { class: "c" }, moves ? `↑${moves.up} ↓${moves.down}` : ""),
      ], (box) => drawInto(box, { points: PT.relative(x.points), fmt: PT.fmtPct, pad: 0.01 },
        x.change && !x.change.partial ? el("p", null, PT.fmtDay(x.points[0].t, now) + " 起 ", App.move(x.points[x.points.length - 1].v / x.points[0].v - 1)) : null,
        el("p", { class: "muted" }, (last.matched ? `${last.matched} 件一起比。` : "")
          + (moves ? `${x.change && x.change.partial ? "記錄以來" : `最近 ${DAYS} 天`}漲價 ${moves.up} 次、降價 ${moves.down} 次。` : "")),
        el("a", { href: "index.html" + PT.writeState({ q: "", cat: x.slug, view: "all", sort: "page" }) }, PT.spaced(`看${name}清單`))));
      if (wide) li.className = "wide";
      return li;
    };
    $("cats").replaceChildren(...core.map((x) => row(x, false)));
    if (rest.length) {
      $("cats-more").hidden = false;
      $("cats-more").textContent = `再看其他 ${rest.length} 類`;
      $("cats-more").addEventListener("click", () => {
        $("cats").append(...rest.map((x) => row(x, true)));
        $("cats-more").hidden = true;
      });
    }
    const partial = list.some((x) => x.change && x.change.partial);
    const first = Math.min(...list.filter((x) => x.points.length).map((x) => x.points[0].t));
    $("cats-hint").textContent = (partial ? PT.fmtDay(first, now) + " 起" : `最近 ${DAYS} 天`)
      + "，同一件商品的平均漲跌；右邊是漲價、降價的次數。" + PT.fmtChainSummary(PT.chainSummary(rows));
  }

  // -- 型號行情 -------------------------------------------------------------------

  function models(rows, meta) {
    const byGroup = {};
    for (const [id, m] of Object.entries(meta)) (byGroup[m.group] = byGroup[m.group] || []).push(id);
    const have = GROUPS.filter(([g]) => byGroup[g]);
    if (!have.length) return;

    const load = (id) => {
      const m = meta[id], mine = rows.filter((r) => r.series === id), row = mine[mine.length - 1] || {};
      const points = PT.unitTrend(mine, id, m), last = PT.lastValue(points);
      const live = typeof row.value === "number", st = live ? PT.priceStanding(points, last.v, { now }) : null;
      return { m, points, live, row, value: last && last.v, trend: trendOf(points),
        change: PT.changeOver(points, now, DAYS), st, lab: PT.standingLabel(st, m.unit, now) };
    };

    const row = (x, o, slug) => {
      const { m, lab } = x, few = PT.sampleText(x.row.n, m.stat), offer = PT.bundleOffer(x.row);
      const li = opener("model", [
        el("span", null, el("span", { class: "t" }, m.label),
          el("span", { class: "marks" }, lab && ["low", "mid", "high"].includes(lab.cls) ? App.badge(lab) : null,
            few || null, App.tag(x.row.kind))),
        App.spark(x.trend, o),
        el("span", { class: "p" }, x.live
          ? [el("b", null, PT.fmtUnit(x.value, m.unit)), el("small", null, x.change ? App.move(x.change.pct) : "—"),
            offer ? el("small", { class: "muted" }, offer) : null]
          : [el("small", null, "目前沒賣"), x.value ? el("small", null, "最後 " + PT.fmtUnit(x.value, m.unit)) : null]),
      ], (box) => drawInto(box, { points: x.points, fmt: (v) => PT.fmtUnit(v, m.unit), pad: (x.value || 1) * 0.02 },
        lab ? el("p", null, lab.facts + "。") : null,
        el("p", { class: "muted" }, m.stat === "min" ? "同型號最便宜的一款。"
          : `${x.row.n} 款的中位數。之前的價格是用同一批商品的漲跌換算的，所以上架、下架別款不會影響這條線。`),
        x.live ? el("a", { href: "index.html" + PT.writeState({ q: PT.unitQuery(m.label), cat: slug, view: "all", sort: "priceAsc" }) },
          PT.spaced(`看${PT.unitQuery(m.label) || "HDD"}清單`)) : null));
      if (!x.live) li.className = "gone";
      return li;
    };

    const chips = App.choices($("groups"), have, "chip", (g) => {
      show(g);
      history.replaceState(null, "", "#" + g);
    });
    const show = (g) => {
      const slug = GROUPS.find((x) => x[0] === g)[2];
      const list = byGroup[g].map(load).sort((a, b) =>
        (b.live - a.live) || a.m.label.localeCompare(b.m.label, "zh-Hant", { numeric: true }));
      const o = scale(list.map((x) => x.trend), 0.03);
      $("models").replaceChildren(...list.map((x) => row(x, o, slug)));
      const judged = list.filter((x) => x.st), learning = judged.filter((x) => x.st.status === "learning" && x.st.since != null);
      const day = learning.length ? PT.fmtDay(PT.learnedAt(Math.min(...learning.map((x) => x.st.since))), now) : "";
      $("models-hint").textContent = (list.some((x) => x.change && x.change.partial) ? "" : `漲跌是最近 ${DAYS} 天。`)
        + (!learning.length ? "" : learning.length === judged.length ? `記錄還不夠久，${day} 起會標出「接近最低／平常價／偏貴」。`
          : `有 ${learning.length} 款記錄不到 ${PT.STANDING.MIN_DAYS} 天，還沒標高低。`);
      chips.sync(g);
      chips.reveal(g);
    };
    const asked = location.hash.slice(1);
    show(have.some(([g]) => g === asked) ? asked : have[0][0]);
  }

  async function init() {
    let chain, unit, meta, cats = {};
    try {
      [chain, unit, meta] = await Promise.all([
        App.getText("index/chain.csv"), App.getText("index/unit.csv"), App.getJSON("index/series.json")]);
    } catch (e) {
      return App.showError("行情資料讀取失敗，請檢查網路後再試一次。（" + e.message + "）");
    }
    try { cats = await App.getJSON("categories.json"); } catch (e) { /* the slugs are shown instead */ }
    const rows = PT.parseTable(chain);
    App.setUpdated((PT.chainSummary(rows) || {}).ts);
    categories(rows, Object.fromEntries(Object.entries(cats).map(([name, slug]) => [slug, name])));
    models(PT.parseTable(unit), meta);
  }

  init();
})();
