/* 行情指數：data/index/chain.csv、unit.csv、series.json */
(function () {
  "use strict";
  const { el } = App;
  const $ = (id) => document.getElementById(id);
  const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const GROUPS = [
    ["dram", "DRAM", "桌上型記憶體，DDR5／DDR4 分開；每 GB 取中位數，另列 16G×2 套條中位數。"],
    ["ssd", "SSD", "NVMe（標準 M.2 PCIe）與 SATA 分開；每 GB 取中位數，另列 1TB、2TB 中位數。"],
    ["hdd", "HDD", "只算「傳統內接硬碟」分類（不含硬碟座、讀卡機、外接盒），每 TB 取中位數。"],
    ["gpu", "GPU", "依晶片型號（含顯存容量）分組，取各家族中位數。品名沒寫顯存時：只有一種顯存的型號歸入該容量，有多種顯存的型號不歸類。"],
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

  /** "↑3 ↓5"：符號＋文字，顏色只是輔助；舊資料 "—" */
  function movesCell(row) {
    const m = PT.movesOf(row);
    if (!m) return el("td", { class: "num moves", title: "v0.9.0 之前的資料沒有調價統計" }, "—");
    return el("td", { class: "num moves",
      title: `同款漲 ${m.up}、跌 ${m.down}（持平不計）；新增 ${m.added}、下架 ${m.removed}` },
      el("span", { class: m.up ? "up" : null }, `↑${m.up}`), " ",
      el("span", { class: m.down ? "down" : null }, `↓${m.down}`));
  }

  /** "⚠ 樣本少（n=N）" 小標 */
  function fewBadge(n) {
    const w = PT.sampleWarning(n);
    return w ? el("span", { class: "few", title: `樣本少於 ${PT.MIN_SAMPLES} 個，中位數／最低價容易因單一品項上下架而跳動，不顯示 30 日漲跌` }, w) : null;
  }

  function pctCell(ch) {
    if (!ch) return el("td", { class: "num" }, "—");
    const cls = ch.pct > 0 ? "up" : ch.pct < 0 ? "down" : "";
    return el("td", { class: "num " + cls, title: ch.partial ? "資料未滿 30 日，自第一筆起算" : null },
      PT.fmtPct(ch.pct) + (ch.partial ? "*" : ""));
  }

  /** 小標籤：圖示＋文字（色盲友善，不只靠顏色） */
  function standingBadge(lab) {
    if (!lab) return null;
    return el("span", { class: "standing " + lab.cls, title: lab.detail },
      el("span", { class: "ic", "aria-hidden": "true" }, lab.icon), lab.text);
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
        movesCell(lastRow),
        el("td", { class: "num" }, lastRow && lastRow.matched ? String(lastRow.matched) : "—"));
      return { slug, tr };
    });
    tbody.replaceChildren(...trs.map((x) => x.tr));
    $("chain-summary").textContent = PT.fmtChainSummary(PT.chainSummary(rows));
    if (!trs.length) {
      $("chain-chart").replaceChildren(el("p", { class: "note", text: "還沒有指數資料。" }));
      return;
    }
    const pick = trs.find((x) => x.slug === "ram") || trs.find((x) => /ram|ssd|mem/.test(x.slug)) || trs[0];
    show(pick.slug, pick.tr);
  }

  function unitSection(rows, meta, now) {
    const tabs = $("unit-tabs"), tbody = $("unit-table");
    const byGroup = {}, standings = {};
    for (const [id, m] of Object.entries(meta)) (byGroup[m.group] = byGroup[m.group] || []).push(id);
    const available = GROUPS.filter(([g]) => (byGroup[g] || []).length);
    const nOf = {};
    const showSeries = (id, tr, lab) => {
      const m = meta[id];
      $("unit-title").replaceChildren(`${m.label}（${m.stat === "min" ? "最低價" : "中位數"}，${m.unit}）`,
        ...(PT.fewSamples(nOf[id]) ? [" ", fewBadge(nOf[id])] : []));
      const box = $("unit-standing");
      if (lab) {
        const since = standings[id] && standings[id].since;
        box.replaceChildren(standingBadge(lab), " ",
          lab.detail,
          since != null ? `。歷史從 ${PT.fmtYMD(since)} 開始記錄` : "");
        box.hidden = false;
      } else {
        box.replaceChildren();
        box.hidden = true;
      }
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
        const live = !!(last && last.v != null);
        // 現值在自己歷史中的位置（時間加權）；已無在架的序列不判斷
        const st = live ? PT.priceStanding(pts, last.v, { now }) : null;
        standings[id] = st;
        nOf[id] = lastRow ? lastRow.n : 0;
        return { id, pts, live, n: nOf[id], lab: PT.standingLabel(st, meta[id].unit) };
      })
        // 已併入其他序列（retired，例如沒寫顯存的顯卡）且沒資料的不列出；歷史仍在 unit.csv
        .filter((s) => s.live || !meta[s.id].retired)
        .sort((a, b) => (b.live - a.live) || meta[a.id].label.localeCompare(meta[b.id].label, "zh-Hant", { numeric: true }));
      const trs = list.map((s) => {
        const tr = el("tr", s.live ? null : { class: "gone" },
          el("td", null, rowButton(meta[s.id].label, () => showSeries(s.id, tr, s.lab)),
            PT.fewSamples(s.n) ? el("br") : null, fewBadge(s.n)),
          el("td", { class: "num" },
            s.live ? PT.fmtUnit(s.pts[s.pts.length - 1].v, meta[s.id].unit) : "已無在架",
            s.lab ? el("br") : null, standingBadge(s.lab),
            s.lab && s.lab.pct ? el("span", { class: "standing-pct" }, s.lab.pct) : null),
          // 樣本少時中位數／最低價會因單一品項上下架跳動，30 日漲跌不顯示
          pctCell(PT.fewSamples(s.n) ? null : PT.changeOver(s.pts, now, 30)),
          el("td", { class: "num" }, s.n ? String(s.n) : "—"));
        return { id: s.id, tr, lab: s.lab };
      });
      tbody.replaceChildren(...trs.map((x) => x.tr));
      if (trs.length) showSeries(trs[0].id, trs[0].tr, trs[0].lab);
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
