/* 我的主機：data/builds.json + data/builds_history.csv */
(function () {
  "use strict";
  const { $, el } = App;

  const moveOf = (it) => (it.prev && it.prev !== it.price
    ? { from: it.prev, pct: (it.price - it.prev) / it.prev, at: Date.parse(it.at) } : null);

  /** "▼ 9.9%" and "當初 $8,050" */
  function bought(p) {
    const b = PT.boughtFor(p);
    return b ? [b.pct == null ? null : el("small", null, App.move(b.pct, true)), el("small", { class: "muted" }, b.text)] : [];
  }

  /**
   * withThen: some part has a purchase price. Then every row compares with that and leaves out
   * the shop's last change: two percentages under one price were read as the same thing.
   */
  function partRow(p, withThen) {
    const qty = p.qty > 1 ? ` × ${p.qty}` : "";
    if (p.found) {
      const it = p.item;
      return App.itemRow({ id: it.id, name: it.name, price: p.subtotal, move: moveOf(it), below: withThen ? bought(p) : null,
        over: p.part + qty + (p.substitute ? PT.spaced(`｜原價屋沒有${p.label}了，改用${p.substitute_label}`) : "") });
    }
    const alts = p.alternatives || [];
    return el("li", null, el("div", { class: "item" },
      el("span", { class: "k" }, p.part + qty),
      el("span", { class: "t" }, p.label),
      el("span", { class: "r" }, "原價屋目前沒有這款" + (p.last ? `，最後看到 ${PT.fmtPrice(p.last.price)}（${PT.fmtDay(Date.parse(p.last.at), Date.now())}）` : "")),
      el("span", { class: "p" }, el("b", null, "—"), bought(p))),
    alts.length ? el("p", { class: "hint" }, "接近的款式") : null,
    alts.length ? el("ul", { class: "rows" }, alts.map((a) => App.itemRow({ id: a.id, name: a.name, price: a.price, move: moveOf(a) }))) : null);
  }

  /** "比 2025 年初買的 $38,467 貴 $26,631（▲ 69.2%）" */
  function compare(b) {
    if (b.diff == null) return null;
    const then = PT.spaced(`${b.purchased || "當初"}買的 `) + PT.fmtPrice(b.purchase_total) + " ";
    if (!b.diff) return el("p", { class: "change" }, PT.spaced("跟" + then) + "一樣。");
    const more = b.diff > 0;
    return el("p", { class: "change" }, PT.spaced("比" + then),
      el("span", { class: "nowrap " + (more ? "up" : "down") }, `${more ? "貴" : "便宜"} ${PT.fmtPrice(Math.abs(b.diff))}（${PT.fmtMove(b.pct)}）`));
  }

  function build(b, history) {
    const [xs, full, part] = PT.buildChartData(history.filter((r) => r.build === b.id));
    const points = xs.map((x, i) => ({ t: x * 1000, v: full[i] }));
    const missing = part.filter((v) => v != null).length;
    const subs = b.parts.filter((p) => p.found && p.substitute).map((p) => p.part);
    const chart = el("div");
    $("builds").append(el("section", null,
      el("h2", null, b.name),
      el("p", { class: "now" }, el("b", null, PT.fmtPrice(b.total))),
      b.complete === false ? el("p", { class: "change shortfall" }, PT.buildShortfall(b)) : compare(b),
      subs.length ? el("p", { class: "hint" }, `現在重買一台的價格，含 ${subs.length} 項替代品（${subs.join("、")}）。`)
        : b.complete === false ? null : el("p", { class: "hint" }, "現在重買一台的價格。"),
      el("ul", { class: "rows" }, b.parts.map((p) => partRow(p, b.parts.some((x) => x.purchase_price != null)))),
      el("h3", null, "總價走勢"),
      chart,
      missing ? el("p", { class: "hint" }, `有 ${missing} 天缺零件，總價不能比，沒有畫出來。`) : null));
    App.chart(chart, { points, fmt: PT.fmtPrice, pad: b.total * 0.02 });
  }

  async function init() {
    let doc, history = [];
    try {
      doc = await App.getJSON("builds.json");
    } catch (e) {
      return App.showError("配單資料讀取失敗，請檢查網路後再試一次。（" + e.message + "）");
    }
    App.setUpdated(doc.prices_at);
    try { history = PT.parseTable(await App.getText("builds_history.csv")); } catch (e) { /* no history yet */ }
    if (!(doc.builds || []).length) return App.showError("config/builds.yml 還沒有配單。");
    for (const b of doc.builds) build(b, history);
  }

  init();
})();
