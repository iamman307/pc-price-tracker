/* 商品頁：item.html?id=<id> */
(function () {
  "use strict";
  const { $, el } = App;
  const now = Date.now();

  /** {item, slug, active}: from the current list, or from the catalogue when it was delisted */
  async function find(id) {
    const latest = await App.getJSON("latest.json");
    App.setUpdated(latest.fetched_at);
    const slugs = Object.fromEntries((latest.categories || []).map((c) => [c.name, c.slug]));
    const byId = (x) => (latest.items || []).find((i) => i.id === x);
    let key = id, item = byId(id);
    if (!item) {
      // the name was edited since this link was made: the product kept its older id
      try { key = (await App.getJSON("aliases.json"))[id] || id; } catch (e) { /* no aliases yet */ }
      item = byId(key);
    }
    if (item) return { item, slug: slugs[item.category], active: true };
    const [items, cats] = await Promise.all([App.getJSON("items.json"), App.getJSON("categories.json")]);
    const rec = items[key];
    return rec ? { item: { id: key, name: rec.name, category: rec.category, flags: [] }, slug: cats[rec.category], active: false } : null;
  }

  /** where today's price sits between the lowest and the highest one */
  function drawRange(st) {
    if (st.min == null || st.min === st.max || st.current == null) return;
    const at = Math.max(0, Math.min(1, (st.current - st.min) / (st.max - st.min))) * 100;
    const end = (what, v, t) => el("span", null, `${what} ${PT.fmtDay(t, now)}`, el("b", null, PT.fmtPrice(v)));
    $("range").replaceChildren(
      el("div", { class: "track", "aria-hidden": "true" }, el("i", { style: `left:${at.toFixed(1)}%` })),
      el("div", { class: "ends" }, end("記錄以來最低", st.min, st.minAt), end("最高", st.max, st.maxAt)));
    $("range").hidden = false;
  }

  function historyRows(series) {
    return series.map((p, i) => {
      const prev = series[i - 1];
      return el("tr", null,
        el("td", null, PT.fmtDate(p.t, true)),
        el("td", { class: "num" }, PT.fmtPrice(p.price)),
        el("td", { class: "num" }, prev ? App.move((p.price - prev.price) / prev.price, true) : "開始記錄"));
    }).reverse();
  }

  async function init() {
    const id = new URLSearchParams(location.search).get("id");
    if (!id) return App.showError("網址少了商品編號。");
    let found, series;
    try {
      found = await find(id);
      if (!found || !found.slug) return App.showError("找不到這個商品。");
      series = PT.seriesFor(PT.parseCsv(await App.getText("prices/" + found.slug + ".csv")), found.item.id);
    } catch (e) {
      return App.showError("資料讀取失敗，請檢查網路後再試一次。（" + e.message + "）");
    }
    if (!series.length) return App.showError("這個商品還沒有價格紀錄。");
    const { item, slug, active } = found;
    const n = PT.splitName(item.name), suspect = PT.isSuspect(item);
    const price = series[series.length - 1].price;

    document.title = n.title + "｜零件價格追蹤";
    $("name").replaceChildren(n.title, " ", App.tag(n.bundle) || "", " ", PT.isSale(item) ? App.tag("下殺") : "");
    $("spec").textContent = [PT.catLabel(slug, item.category), item.group, App.breakable(n.spec)].filter(Boolean).join("｜");
    $("now").textContent = PT.fmtPrice(price);

    // a price that is probably a typo does not count as history
    const points = series.map((p, i) => ({ t: p.t, v: p.price, suspect: suspect && active && i === series.length - 1 }));
    const st = PT.priceStanding(points, price, { now }), lab = active ? PT.standingLabel(st, "NT$", now) : null;
    if (lab) $("badge").replaceChildren(App.badge(lab));
    const change = PT.changeOver(points, now, 30), first = PT.fmtDay(series[0].t, now);
    if (series.length === 1) $("change").textContent = `${first} 開始記錄，價格沒變過。`;
    else {
      $("change").replaceChildren(change.partial ? first + " 起 " : "最近 30 天 ", App.move(change.pct, true),
        change.from === change.to ? "" : `（${PT.fmtPrice(change.from)} → ${PT.fmtPrice(change.to)}）`);
    }
    drawRange(st);

    const shop = PT.lastMove(item) ? null : PT.shopPrev(item);
    const sale = (item.flags || []).find((f) => f.startsWith("下殺"));
    $("notes").replaceChildren(...[
      active ? null : ["warn", "原價屋已經沒有這款，上面是最後看到的價格。"],
      n.bundle ? ["warn", `${n.bundle}：要跟其他東西一起買才有這個價格。`] : null,
      active && suspect ? ["warn", "這次變動超過 60%，可能是標錯，先不算進歷史。"] : null,
      sale ? [null, `原價屋標示：${sale}`] : null,
      shop != null ? [null, `原價屋標示前價 ${PT.fmtPrice(shop)}，不知道是哪天調的。`] : null,
      active && st.status === "learning" ? [null, `記錄滿 14 天才判斷高低，${PT.fmtDay(PT.learnedAt(st.since || series[0].t), now)} 起會標出來。`] : null,
    ].filter(Boolean).map(([cls, text]) => el("li", { class: cls }, text)));
    $("full").textContent = "原價屋的品名：" + item.name;
    $("history").replaceChildren(...historyRows(series));
    $("detail").hidden = false;
    App.chart($("chart"), { points, fmt: PT.fmtPrice, pad: price * 0.02 });
  }

  // back to the list as it was left, when it was one of our pages
  $("back").addEventListener("click", (e) => {
    if (history.length > 1 && document.referrer.startsWith(new URL("./", location.href).href)) {
      e.preventDefault();
      history.back();
    }
  });
  init();
})();
