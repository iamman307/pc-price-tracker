/* 品項頁：item.html?id=<id> */
(function () {
  "use strict";
  const { el } = App;
  const $ = (id) => document.getElementById(id);

  function cssVar(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  /** 小標籤：圖示＋文字（色盲友善，不只靠顏色） */
  function standingBadge(lab) {
    return el("span", { class: "standing " + lab.cls },
      el("span", { class: "ic", "aria-hidden": "true" }, lab.icon), lab.text);
  }

  function drawChart(series, st, nowMs, standing) {
    const box = $("chart");
    if (typeof uPlot === "undefined") {
      box.replaceChildren(el("p", { class: "note", text: "圖表元件載入失敗，請看下方紀錄。" }));
      return;
    }
    const [xs, ys] = PT.stepData(series, nowMs);
    // markers: first time the historical min / max was reached
    const minMark = xs.map((x) => (x * 1000 === st.minAt ? st.min : null));
    const maxMark = xs.map((x) => (x * 1000 === st.maxAt ? st.max : null));
    // 淡色水平參考線：歷史最低；資料累積中或沒有變過就不畫
    const refs = standing && standing.min !== standing.max && standing.status !== "learning";
    const extra = refs ? [xs.map(() => standing.min)] : [];
    const muted = cssVar("--muted"), line = cssVar("--line");
    const axis = { stroke: muted, grid: { stroke: line }, ticks: { stroke: line } };
    const opts = {
      width: box.clientWidth || 320,
      height: 260,
      tzDate: (ts) => uPlot.tzDate(new Date(ts * 1000), "Asia/Taipei"),
      scales: { x: { time: true } },
      axes: [axis, Object.assign({}, axis, { size: 64, values: (u, v) => v.map((n) => PT.fmtPrice(n)) })],
      series: [
        {},
        { label: "價格", stroke: cssVar("--accent"), width: 2,
          paths: uPlot.paths.stepped({ align: 1 }), points: { show: false },
          value: (u, v) => PT.fmtPrice(v) },
        { label: "最低", stroke: cssVar("--down"), fill: cssVar("--down"), paths: () => null,
          points: { show: true, size: 9 }, value: (u, v) => (v == null ? "" : PT.fmtPrice(v)) },
        { label: "最高", stroke: cssVar("--up"), fill: cssVar("--up"), paths: () => null,
          points: { show: true, size: 9 }, value: (u, v) => (v == null ? "" : PT.fmtPrice(v)) },
      ].concat(refs ? [
        { label: "歷史最低線", stroke: cssVar("--ref-low"), width: 1, dash: [6, 4],
          points: { show: false }, value: (u, v) => (v == null ? "" : PT.fmtPrice(v)) },
      ] : []),
      legend: { live: true },
      cursor: { drag: { x: false, y: false } },
    };
    box.replaceChildren();
    const plot = new uPlot(opts, [xs, ys, minMark, maxMark, ...extra], box);
    let t;
    window.addEventListener("resize", () => {
      clearTimeout(t);
      t = setTimeout(() => plot.setSize({ width: box.clientWidth, height: 260 }), 150);
    });
  }

  function fillHistory(series) {
    const rows = [];
    for (let i = series.length - 1; i >= 0; i--) {
      const p = series[i], prev = series[i - 1];
      const d = prev ? p.price - prev.price : null;
      rows.push(el("tr", null,
        el("td", null, PT.fmtDate(p.t, true)),
        el("td", { class: "num" }, PT.fmtPrice(p.price)),
        el("td", { class: "num " + (d > 0 ? "up" : d < 0 ? "down" : "") },
          d == null ? "首次記錄" : (d > 0 ? "+" : "") + d.toLocaleString() + "（" + PT.fmtPct(d / prev.price) + "）")));
    }
    $("history").replaceChildren(...rows);
  }

  async function init() {
    const id = new URLSearchParams(location.search).get("id");
    if (!id) return App.showError("網址缺少品項 id。");

    let latest, item, slug, active = true, key = id;
    try {
      latest = await App.getJSON("latest.json");
    } catch (e) {
      return App.showError("讀取資料失敗：" + e.message);
    }
    App.setUpdated(latest.fetched_at);
    const slugOf = Object.fromEntries((latest.categories || []).map((c) => [c.name, c.slug]));
    item = (latest.items || []).find((i) => i.id === id);
    if (!item) {
      // the name was edited since this link was made: the product kept its older id
      try { key = (await App.getJSON("aliases.json"))[id] || id; } catch (e) { /* no aliases yet */ }
      item = (latest.items || []).find((i) => i.id === key);
    }
    if (item) {
      slug = slugOf[item.category];
    } else {
      // delisted: look it up in the catalogue
      try {
        const [items, cats] = await Promise.all([App.getJSON("items.json"), App.getJSON("categories.json")]);
        const rec = items[key];
        if (!rec) return App.showError("找不到這個品項。");
        item = { id: key, name: rec.name, category: rec.category, flags: [] };
        slug = cats[rec.category];
        active = false;
      } catch (e) {
        return App.showError("找不到這個品項：" + e.message);
      }
    }
    if (!slug) return App.showError("找不到品項的分類資料。");

    let rows;
    try {
      rows = PT.parseCsv(await App.getText("prices/" + slug + ".csv"));
    } catch (e) {
      return App.showError("讀取價格紀錄失敗：" + e.message);
    }
    const series = PT.seriesFor(rows, key);
    if (!series.length) return App.showError("這個品項還沒有價格紀錄。");

    const nowMs = Date.now();
    const st = PT.stats(series, nowMs, 30);
    document.title = item.name + "｜價格走勢";
    $("name").textContent = item.name;
    $("cat").textContent = item.category + (item.group ? " · " + item.group : "") + (active ? "" : "（已下架）");
    $("now").textContent = PT.fmtPrice(st.current);
    $("nowSub").textContent = active
      ? (PT.isSale(item) ? "下殺中 " : "") + (PT.isSuspect(item) ? "變動過大待確認" : "")
      : "最後價格";
    $("min").textContent = PT.fmtPrice(st.min);
    $("minAt").textContent = PT.fmtDate(st.minAt);
    $("max").textContent = PT.fmtPrice(st.max);
    $("maxAt").textContent = PT.fmtDate(st.maxAt);
    if (st.change.partial) $("chgLabel").textContent = "記錄以來漲跌";
    $("chg").textContent = PT.fmtPct(st.change.pct);
    $("chg").className = "v " + (st.change.pct > 0 ? "up" : st.change.pct < 0 ? "down" : "");
    $("chgSub").textContent = PT.fmtPrice(st.change.from) + " → " + PT.fmtPrice(st.change.to);
    $("detail").hidden = false;

    // 現價在自己歷史中的位置（時間加權）。latest.json 標了 suspect 時，最後一筆變動不計入歷史
    const suspectLast = active && PT.isSuspect(item);
    const pts = series.map((p, i) => ({ t: p.t, value: p.price,
      suspect: suspectLast && i === series.length - 1 }));
    const standing = PT.priceStanding(pts, st.current, { now: nowMs });
    const lab = PT.standingLabel(standing, "NT$", nowMs);
    if (lab) {
      $("standing").replaceChildren(standingBadge(lab));
      $("standingDetail").textContent = lab.facts;
      $("standingDetail").hidden = false;
    }
    $("since").textContent = "從 " + PT.fmtDate(series[0].t) + " 開始記錄。";

    drawChart(series, st, nowMs, standing);
    fillHistory(series);
  }

  init();
})();
