/* 找零件：近 7 天的調價、搜尋、全部商品 */
(function () {
  "use strict";
  const { $, el } = App;
  const PAGE = 100;
  const state = { q: "", cat: "", view: "down", sort: "page" };
  let cats = [], movers = [], listings = null, loading = null;
  let shown = PAGE, run = 0;
  let chips, views, other;

  const catName = (slug) => PT.catLabel(slug, (cats.find((c) => c.slug === slug) || {}).name);

  // -- data --------------------------------------------------------------------

  /** every listing (2 MB): only for a search or 全部商品 */
  function loadListings() {
    loading = loading || App.getJSON("latest.json").then((d) => {
      const slug = Object.fromEntries((d.categories || []).map((c) => [c.name, c.slug]));
      listings = (d.items || []).map((it) => Object.assign(it, { slug: slug[it.category] }));
      return d;
    }).catch((e) => { loading = null; throw e; });
    return loading;
  }

  // -- rows --------------------------------------------------------------------

  const moverRow = (x) => App.itemRow({ id: x.id, name: x.name, price: x.to, lead: state.cat ? "" : catName(x.category),
    move: { from: x.from, pct: x.pct, at: Date.parse(x.at) } });

  function listingRow(it) {
    const move = PT.lastMove(it);
    return App.itemRow(Object.assign({}, it, { move, lead: state.cat ? "" : catName(it.slug),
      shopPrev: move ? null : PT.shopPrev(it) }));
  }

  const group = (text) => el("li", { class: "group" }, text);

  /** {heading or hint, rows: [() => node]} for the current state */
  function content() {
    const q = state.q.trim();
    if (!q && state.view !== "all") {
      const [parts, rest] = PT.pickMovers(movers, state.cat, state.view);
      const rows = parts.map((x) => () => moverRow(x));
      if (rest.length) rows.push(() => group("其他分類"), ...rest.map((x) => () => moverRow(x)));
      return { hint: `跟 7 天前比，${state.view === "up" ? "漲" : "降"}最多的排前面。`, rows };
    }
    let items = PT.search(state.cat ? listings.filter((it) => it.slug === state.cat) : listings, q);
    if (state.sort === "recent") items = items.filter(PT.lastMove);  // new listings are not price changes
    const sorter = PT.sorters[state.sort];
    // the parts first, then prebuilt PCs and laptops that contain them
    items = items.slice().sort(sorter || ((a, b) => PT.coreRank(a.slug) - PT.coreRank(b.slug)));
    const rows = [];
    let last = null;
    for (const it of items) {
      // browsing one category keeps the shop's own groups
      if (!q && state.cat && !sorter && it.group !== last) rows.push(((name) => () => group(name))(last = it.group));
      rows.push(() => listingRow(it));
    }
    const n = items.length.toLocaleString("en-US");
    return { heading: state.sort === "recent" ? `${n} 件調過價` : q ? `找到 ${n} 件` : `${n} 件`, rows };
  }

  /** what to do when there is nothing to list */
  function emptyBox() {
    const q = state.q.trim(), cat = state.cat ? catName(state.cat) : "";
    const button = (text, change) => {
      const b = el("button", { type: "button", class: "more" }, text);
      b.addEventListener("click", () => set(change));
      return b;
    };
    if (q) {
      return [el("p", null, cat ? PT.spaced(`${cat}裡沒有「${q}」。`) : `沒有「${q}」。換個型號或品牌試試，例如 5070 Ti、DDR5 32G、金士頓。`),
        cat ? button("找全部分類", { cat: "" }) : null];
    }
    if (state.view === "all") return [el("p", null, "還沒有商品資料。")];
    return [el("p", null, PT.spaced(`${cat}最近 7 天沒有${state.view === "up" ? "漲價" : "降價"}。`)),
      button(PT.spaced(`看全部${cat || "商品"}`), { view: "all" })];
  }

  // -- controls ------------------------------------------------------------------

  function buildControls() {
    const have = PT.CORE.filter(([slug]) => cats.some((c) => c.slug === slug));
    chips = App.choices($("cats"), [["", "全部"], ...have], "chip", (cat) => set({ cat }));
    other = el("select", { class: "chip", "aria-label": "其他分類" }, el("option", { value: "" }, "其他分類"),
      cats.filter((c) => !PT.isCore(c.slug)).map((c) => el("option", { value: c.slug }, c.name)));
    other.addEventListener("change", () => set({ cat: other.value }));
    $("cats").append(other);
    views = App.choices($("views"), [["down", ""], ["up", ""], ["all", "全部商品"]], null, (view) => set({ view }));
  }

  function syncControls() {
    const q = state.q.trim(), all = !!q || state.view === "all";
    $("clear").hidden = !$("q").value;
    chips.sync(state.cat);
    other.value = PT.isCore(state.cat) ? "" : state.cat;
    other.classList.toggle("on", !!other.value);
    for (const [view, name] of [["down", "7 天降價"], ["up", "7 天漲價"]]) {
      views.buttons[view].textContent = `${name} ${PT.pickMovers(movers, state.cat, view).flat().length}`;
    }
    views.sync(state.view);
    $("views").hidden = !!q;
    $("sort").hidden = !all;
    $("sort").value = state.sort;
  }

  // -- render --------------------------------------------------------------------

  function draw() {
    const { heading, hint, rows } = content();
    $("heading").className = hint ? "hint" : "";
    $("heading").textContent = rows.length ? heading || hint : "";
    $("list").replaceChildren(...rows.slice(0, shown).map((f) => f()));
    $("more").hidden = rows.length <= shown;
    $("more").textContent = `再看 ${Math.min(PAGE, rows.length - shown)} 件`;
    $("empty").hidden = rows.length > 0;
    if (!rows.length) $("empty").replaceChildren(...emptyBox().filter(Boolean));
  }

  async function render() {
    const mine = ++run;
    syncControls();
    if ((state.q.trim() || state.view === "all") && !listings) {
      $("heading").textContent = "載入商品清單…";
      $("list").replaceChildren();
      $("more").hidden = $("empty").hidden = true;
      try {
        await loadListings();
      } catch (e) {
        if (mine === run) { $("heading").textContent = ""; App.showError("商品清單讀取失敗，請檢查網路後再試一次。（" + e.message + "）"); }
        return;
      }
      if (mine !== run) return;  // something else was picked in the meantime
    }
    App.showError("");
    draw();
  }

  /** change the state, keep it in the address, draw */
  function set(change) {
    const searching = !!state.q.trim();
    Object.assign(state, change);
    if (searching && !state.q.trim()) state.sort = "page";  // the order was for that search
    shown = PAGE;
    const url = PT.writeState(state) || location.pathname;
    // a search is a step of its own, so "back" leaves the search and not the app
    if (state.q.trim() && !searching && !inSearchStep()) history.pushState({ search: true }, "", url);
    else history.replaceState(history.state, "", url);
    render();
  }

  const inSearchStep = () => !!(history.state && history.state.search);

  /** what the search box says; Zhuyin that is not a word yet does not count */
  const typed = () => $("q").value.replace(/[\u3105-\u312f\u02c7\u02ca\u02cb\u02d9]/g, "");

  /** take over the state in the address: at the start and after "back" */
  function restore() {
    Object.assign(state, PT.readState(location.search, cats));
    shown = PAGE;
    $("q").value = state.q;
  }

  async function init() {
    let data;
    try {
      data = await App.getJSON("index/movers.json");
      App.setUpdated(data.as_of);
    } catch (e) {
      // no list of changes: the full list has the categories too
      try {
        data = await loadListings();
        App.setUpdated(data.fetched_at);
      } catch (e2) {
        return App.showError("資料讀取失敗，請檢查網路後再試一次。（" + e2.message + "）");
      }
    }
    cats = data.categories || [];
    movers = data.as_of ? data.items : [];
    buildControls();
    const early = typed();  // someone was faster than the data
    restore();
    if (!data.as_of) state.view = "all";
    if (early.trim()) {
      $("q").value = early;
      set({ q: early });
    } else render();
    chips.reveal(state.cat);

    let timer;
    const search = () => { clearTimeout(timer); set({ q: typed() }); };
    $("q").addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(search, listings ? 120 : 250); });
    $("q").addEventListener("focus", () => { loadListings().catch(() => {}); });  // ready before the first word is typed
    $("q").addEventListener("keydown", (e) => { if (e.key === "Enter") { search(); $("q").blur(); } });
    $("clear").addEventListener("click", () => {
      $("q").value = "";
      if (inSearchStep()) history.back();  // popstate draws
      else search();
      $("q").focus();
    });
    $("sort").addEventListener("change", () => set({ sort: $("sort").value }));
    $("more").addEventListener("click", () => { shown += PAGE; draw(); });
    window.addEventListener("popstate", () => { restore(); render(); });
  }

  init();
})();
