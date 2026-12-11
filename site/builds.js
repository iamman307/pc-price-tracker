/* 配單估價：data/builds.json + data/builds_history.csv */
(function () {
  "use strict";
  const { el } = App;
  const $ = (id) => document.getElementById(id);
  const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();

  function itemLink(it, text) {
    return el("a", { href: "item.html?id=" + encodeURIComponent(it.id) }, text || it.name);
  }

  function partRow(p) {
    if (p.found) {
      return el("tr", null,
        el("td", null, el("div", { class: "k" }, p.part), itemLink(p.item),
          p.qty > 1 ? el("div", { class: "note" }, "× " + p.qty) : null),
        el("td", { class: "num" }, PT.fmtPrice(p.subtotal)));
    }
    const alts = (p.alternatives || []).map((a) =>
      el("li", null, itemLink(a), " ", el("span", { class: "note" }, PT.fmtPrice(a.price))));
    return el("tr", null,
      el("td", null, el("div", { class: "k" }, p.part),
        el("div", null, p.label),
        el("div", { class: "up" }, "原價屋已無此品項"),
        alts.length ? el("div", { class: "note" }, "同分類最接近：") : null,
        alts.length ? el("ul", { class: "alts" }, alts) : null),
      el("td", { class: "num" }, "—"));
  }

  function drawHistory(box, rows) {
    if (typeof uPlot === "undefined" || rows.length < 1) {
      box.replaceChildren(el("p", { class: "note", text: rows.length ? "圖表元件載入失敗。" : "還沒有歷史資料。" }));
      return;
    }
    // incomplete days go in their own series: a missing part must not read as a price drop
    const data = PT.buildChartData(rows);
    const muted = css("--muted"), line = css("--line");
    const axis = { stroke: muted, grid: { stroke: line }, ticks: { stroke: line } };
    const plot = new uPlot({
      width: box.clientWidth || 320, height: 220,
      tzDate: (ts) => uPlot.tzDate(new Date(ts * 1000), "Asia/Taipei"),
      axes: [axis, Object.assign({}, axis, { size: 70, values: (u, v) => v.map((n) => PT.fmtPrice(n)) })],
      series: [{},
        { label: "配單總價", stroke: css("--accent"), width: 2, points: { show: rows.length < 40 },
          value: (u, v) => (v == null ? "—" : PT.fmtPrice(v)) },
        { label: "缺件時（不可比）", stroke: muted, width: 1, dash: [4, 4], points: { show: true },
          value: (u, v) => (v == null ? "—" : PT.fmtPrice(v)) }],
      cursor: { drag: { x: false, y: false } },
    }, data, box);
    let t;
    window.addEventListener("resize", () => {
      clearTimeout(t);
      t = setTimeout(() => plot.setSize({ width: box.clientWidth, height: 220 }), 150);
    });
  }

  function card(b, history) {
    const shortfall = PT.buildShortfall(b);
    const diffCls = b.diff > 0 ? "up" : b.diff < 0 ? "down" : "";
    const chart = el("div", { class: "chart" });
    const node = el("section", { class: "build" },
      el("h2", { class: "title" }, b.name),
      shortfall ? el("p", { class: "shortfall" }, shortfall) : null,
      el("div", { class: "stats" },
        el("div", { class: "stat" }, el("div", { class: "k" }, shortfall ? "已找到零件合計" : "現在重組價"),
          el("div", { class: "v" }, PT.fmtPrice(b.total)),
          el("div", { class: "s" }, shortfall ? `${b.parts_found}/${b.parts_total} 項，不是完整價格`
            : `${b.parts_total} 個零件`)),
        b.purchase_total ? el("div", { class: "stat" }, el("div", { class: "k" }, "當初購入"),
          el("div", { class: "v" }, PT.fmtPrice(b.purchase_total)),
          el("div", { class: "s" }, b.purchased || "")) : null,
        b.diff != null ? el("div", { class: "stat" }, el("div", { class: "k" }, "差額"),
          el("div", { class: "v " + diffCls }, (b.diff > 0 ? "+" : "") + PT.fmtPrice(b.diff).replace("$-", "-$")),
          el("div", { class: "s" }, PT.fmtPct(b.pct))) : null),
      el("table", { class: "parts" },
        el("thead", null, el("tr", null, el("th", null, "零件"), el("th", { class: "num" }, "現價"))),
        el("tbody", null, b.parts.map(partRow))),
      el("h3", { class: "sub" }, "配單總價走勢（每天一筆；虛線是缺件的日子，總價偏低、不能比）"),
      chart);
    return { node, chart, rows: history.filter((r) => r.build === b.id) };
  }

  async function init() {
    let doc;
    try {
      doc = await App.getJSON("builds.json");
    } catch (e) {
      return App.showError("還沒有配單資料（排程執行後才會出現），或讀取失敗：" + e.message);
    }
    App.setUpdated(doc.prices_at);
    let history = [];
    try {
      history = PT.parseTable(await App.getText("builds_history.csv"));
    } catch (e) { /* no history yet */ }
    const cards = (doc.builds || []).map((b) => card(b, history));
    $("builds").replaceChildren(...cards.map((c) => c.node));
    for (const c of cards) drawHistory(c.chart, c.rows);
  }

  init();
})();
