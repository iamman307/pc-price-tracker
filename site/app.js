/* 首頁：搜尋、分類篩選、清單 */
(function () {
  "use strict";
  const PAGE = 100;
  const { el } = App;
  const $ = (id) => document.getElementById(id);
  let all = [];
  let shown = PAGE;

  function row(it) {
    // ▲▼ only for a change we saw ourselves; the shop's own old price has no date
    const mv = PT.lastMove(it), shop = mv ? null : PT.shopPrev(it), bundle = PT.bundleLabel(it.name);
    return el("li", null,
      el("a", { href: "item.html?id=" + encodeURIComponent(it.id) },
        el("span", { class: "name" }, it.name,
          bundle ? el("span", { class: "badge sale", text: bundle }) : null,
          PT.isSale(it) ? el("span", { class: "badge sale", text: "下殺" }) : null,
          PT.isSuspect(it) ? el("span", { class: "badge suspect", title: "單次變動超過 60%，可能是誤植", text: "待確認" }) : null),
        el("span", { class: "meta" }, it.category + (it.group ? " · " + it.group : "")),
        el("span", { class: "price" },
          el("span", { class: "now " + (mv ? mv.dir : "") }, PT.fmtPrice(it.price)),
          mv ? el("span", { class: "prev " + mv.dir }, `${PT.fmtMove(mv.pct)}（${PT.fmtDay(mv.at, Date.now())}）`) : null,
          shop != null ? el("span", { class: "prev" }, "原標 " + PT.fmtPrice(shop)) : null)));
  }

  const CORE_RANK = new Map(PT.CORE.map(([slug], i) => [slug, i]));
  const slugOf = {};
  const rank = (it) => (CORE_RANK.has(slugOf[it.category]) ? CORE_RANK.get(slugOf[it.category]) : 99);

  function filtered() {
    const q = $("q").value, cat = $("cat").value, sort = $("sort").value;
    let items = PT.search(cat ? all.filter((it) => it.category === cat) : all, q);
    if (sort === "recent") items = items.filter(PT.lastMove);  // new listings are not price changes
    const sorter = PT.sorters[sort];
    if (sorter) items = items.slice().sort(sorter);
    // a search shows the parts first, then prebuilt PCs and laptops that contain them
    else if (q.trim() && !cat) items = items.slice().sort((a, b) => rank(a) - rank(b));
    return items;
  }

  function render(resetPaging) {
    if (resetPaging) shown = PAGE;
    const items = filtered();
    $("count").textContent = `共 ${items.length.toLocaleString()} 筆`;
    $("list").replaceChildren(...items.slice(0, shown).map(row));
    $("more").hidden = items.length <= shown;
    const p = new URLSearchParams();
    if ($("q").value) p.set("q", $("q").value);
    if ($("cat").value) p.set("cat", $("cat").value);
    if ($("sort").value !== "page") p.set("sort", $("sort").value);
    history.replaceState(null, "", p.toString() ? "?" + p : location.pathname);
  }

  async function init() {
    let latest;
    try {
      latest = await App.getJSON("latest.json");
    } catch (e) {
      App.showError("還沒有資料（排程第一次執行後才會出現），或讀取失敗：" + e.message);
      return;
    }
    all = latest.items || [];
    App.setUpdated(latest.fetched_at);
    for (const c of latest.categories || []) {
      slugOf[c.name] = c.slug;
      $("cat").append(el("option", { value: c.name }, c.name));
    }
    const p = new URLSearchParams(location.search);
    $("q").value = p.get("q") || "";
    if (p.get("cat")) $("cat").value = p.get("cat");
    if (p.get("sort") && PT.sorters.hasOwnProperty(p.get("sort"))) $("sort").value = p.get("sort");

    let timer;
    $("q").addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => render(true), 120); });
    $("cat").addEventListener("change", () => render(true));
    $("sort").addEventListener("change", () => render(true));
    $("more").addEventListener("click", () => { shown += PAGE; render(false); });
    render(true);
  }

  init();
})();
