/* 行情指數：data/index/chain.csv、unit.csv、series.json */
(function () {
  "use strict";
  const { el } = App;
  const $ = (id) => document.getElementById(id);
  const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const GROUPS = [
    ["dram", "DRAM", "桌上型記憶體，DDR5／DDR4 分開；每 GB 取中位數，另列 16G×2 套條中位數。"],
    ["ssd", "SSD", "NVMe（標準 M.2 PCIe）與 SATA 分開；每 GB 取中位數，另列 1TB、2TB 中位數。"],
    ["hdd", "HDD", "傳統內接硬碟，每 TB 取中位數。"],
    ["gpu", "GPU", "依晶片型號（含記憶體容量）分組，取各家族中位數。"],
    ["cpu", "CPU", "同型號盒裝／散裝／MPK 視為同一款，取最低價。"],
  ];
  const plots = {};

  function draw(boxId, points, opt) {
    const box = $(boxId);
    if (plots[boxId]) { plots[boxId].destroy(); delete plots[boxId]; }
    const vals = points.filter((p) => p.v != null);
    if (typeof uPlot === "undefined" || !vals.length) {
      box.replaceChildren(el("p", { class: "note",
        text: vals.length ? "圖表元件載入失敗。" : "還沒有足夠的資料（需要至少兩次抓取）。" }));
      return;
    }
    const xs = points.map((p) => p.t / 1000), ys = points.map((p) => p.v);
    const nowS = Date.now() / 1000;
    if (opt.stepped && ys[ys.length - 1] != null && nowS > xs[xs.length - 1]) {
      xs.push(nowS); ys.push(ys[ys.length - 1]);
    }
    const muted = css("--muted"), line = css("--line");
    const axis = { stroke: muted, grid: { stroke: line }, ticks: { stroke: line } };
    box.replaceChildren();
    plots[boxId] = new uPlot({
      width: box.clientWidth || 320, height: 220,
      tzDate: (ts) => uPlot.tzDate(new Date(ts * 1000), "Asia/Taipei"),
      axes: [axis, Object.assign({}, axis, { size: 72, values: (u, v) => v.map((n) => PT.fmtUnit(n, opt.unit)) })],
      series: [{}, { label: opt.label, stroke: css("--accent"), width: 2,
        paths: opt.stepped ? uPlot.paths.stepped({ align: 1 }) : undefined,
        points: { show: vals.length < 40 }, spanGaps: false,
        value: (u, v) => PT.fmtUnit(v, opt.unit) }],
      cursor: { drag: { x: false, y: false } },
    }, [xs, ys], box);
  }

  function pctCell(ch) {
    if (!ch) return el("td", { class: "num" }, "—");
    const cls = ch.pct > 0 ? "up" : ch.pct < 0 ? "down" : "";
    return el("td", { class: "num " + cls, title: ch.partial ? "資料未滿 30 日，自第一筆起算" : null },
      PT.fmtPct(ch.pct) + (ch.partial ? "*" : ""));
  }

  function rowButton(text, onClick) {
    const b = el("button", { type: "button", class: "linkish" }, text);
    b.addEventListener("click", onClick);
    return b;
  }

  function setSelected(tbody, tr) {
    for (const r of tbody.children) r.removeAttribute("aria-selected");
    if (tr) tr.setAttribute("aria-selected", "true");
  }

  function chainSection(rows, names, now) {
    const slugs = [...new Set(rows.map((r) => r.category))];
    const tbody = $("chain-table");
    const show = (slug, tr) => {
      $("chain-title").textContent = (names[slug] || slug) + "（起始 = 100）";
      draw("chain-chart", PT.pointsOf(rows, "category", slug, "index"), { label: "指數", unit: "index" });
      setSelected(tbody, tr);
    };
    const trs = slugs.map((slug) => {
      const pts = PT.pointsOf(rows, "category", slug, "index");
      const last = PT.lastValue(pts);
      const lastRow = rows.filter((r) => r.category === slug).pop();
      const tr = el("tr", null,
        el("td", null, rowButton(names[slug] || slug, () => show(slug, tr))),
        el("td", { class: "num" }, last ? PT.fmtUnit(last.v, "index") : "—"),
        pctCell(PT.changeOver(pts, now, 30)),
        el("td", { class: "num" }, lastRow && lastRow.matched ? String(lastRow.matched) : "—"));
      return { slug, tr };
    });
    tbody.replaceChildren(...trs.map((x) => x.tr));
    if (!trs.length) {
      $("chain-chart").replaceChildren(el("p", { class: "note", text: "還沒有指數資料。" }));
      return;
    }
    const pick = trs.find((x) => x.slug === "ram") || trs.find((x) => /ram|ssd|mem/.test(x.slug)) || trs[0];
    show(pick.slug, pick.tr);
  }

  function unitSection(rows, meta, now) {
    const tabs = $("unit-tabs"), tbody = $("unit-table");
    const byGroup = {};
    for (const [id, m] of Object.entries(meta)) (byGroup[m.group] = byGroup[m.group] || []).push(id);
    const available = GROUPS.filter(([g]) => (byGroup[g] || []).length);
    const showSeries = (id, tr) => {
      const m = meta[id];
      $("unit-title").textContent = `${m.label}（${m.stat === "min" ? "最低價" : "中位數"}，${m.unit}）`;
      draw("unit-chart", PT.pointsOf(rows, "series", id, "value"), { label: m.label, unit: m.unit, stepped: true });
      setSelected(tbody, tr);
    };
    const showGroup = (g, btn) => {
      for (const b of tabs.children) b.setAttribute("aria-selected", String(b === btn));
      $("unit-hint").textContent = (GROUPS.find((x) => x[0] === g) || [])[2] || "";
      const ids = (byGroup[g] || []).slice();
      const list = ids.map((id) => {
        const pts = PT.pointsOf(rows, "series", id, "value");
        const last = pts[pts.length - 1];
        const lastRow = rows.filter((r) => r.series === id).pop();
        return { id, pts, live: last && last.v != null, n: lastRow ? lastRow.n : 0 };
      }).sort((a, b) => (b.live - a.live) || meta[a.id].label.localeCompare(meta[b.id].label, "zh-Hant", { numeric: true }));
      const trs = list.map((s) => {
        const tr = el("tr", s.live ? null : { class: "gone" },
          el("td", null, rowButton(meta[s.id].label, () => showSeries(s.id, tr))),
          el("td", { class: "num" }, s.live ? PT.fmtUnit(s.pts[s.pts.length - 1].v, meta[s.id].unit) : "已無在架"),
          pctCell(PT.changeOver(s.pts, now, 30)),
          el("td", { class: "num" }, s.n ? String(s.n) : "—"));
        return { id: s.id, tr };
      });
      tbody.replaceChildren(...trs.map((x) => x.tr));
      if (trs.length) showSeries(trs[0].id, trs[0].tr);
    };
    const btns = available.map(([g, label]) => {
      const b = el("button", { type: "button", role: "tab", class: "tab" }, label);
      b.addEventListener("click", () => showGroup(g, b));
      return b;
    });
    tabs.replaceChildren(...btns);
    if (btns.length) showGroup(available[0][0], btns[0]);
    else $("unit-chart").replaceChildren(el("p", { class: "note", text: "還沒有單位化行情資料。" }));
  }

  async function init() {
    let chain, unit, meta, cats = {};
    try {
      [chain, unit, meta] = await Promise.all([
        App.getText("index/chain.csv"), App.getText("index/unit.csv"), App.getJSON("index/series.json")]);
    } catch (e) {
      return App.showError("還沒有行情資料（排程執行後才會出現），或讀取失敗：" + e.message);
    }
    try { cats = await App.getJSON("categories.json"); } catch (e) { /* labels fall back to slugs */ }
    const names = {};
    for (const [name, slug] of Object.entries(cats)) names[slug] = name;
    const chainRows = PT.parseTable(chain), unitRows = PT.parseTable(unit);
    const lastTs = chainRows.length ? chainRows[chainRows.length - 1].ts : null;
    App.setUpdated(lastTs);
    const now = Date.now();
    chainSection(chainRows, names, now);
    unitSection(unitRows, meta, now);
    let t;
    window.addEventListener("resize", () => {
      clearTimeout(t);
      t = setTimeout(() => {
        for (const [id, p] of Object.entries(plots)) p.setSize({ width: $(id).clientWidth, height: 220 });
      }, 150);
    });
  }

  init();
})();
