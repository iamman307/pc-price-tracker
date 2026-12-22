/* Shared page helpers and the pieces every page is made of (browser only). */
(function () {
  "use strict";
  const DATA = "data/";
  const $ = (id) => document.getElementById(id);

  // -- offline cache notice (headers set by sw.js) -------------------------
  const stale = { reason: null, cachedAt: null, dataAt: null };

  function renderStale() {
    if (!stale.reason) return;
    let box = $("offline");
    if (!box) {
      box = document.createElement("p");
      box.id = "offline";
      box.className = "offline";
      box.setAttribute("role", "status");
      (document.querySelector("header") || document.body).append(box);
    }
    box.textContent = PT.staleNotice(stale.reason, stale.dataAt, stale.cachedAt);
  }

  function noteStale(r) {
    const reason = r.headers.get("x-pcpt-stale");
    if (!reason) return;
    // "offline" wins over "timeout"/"error"; keep the oldest copy's time
    if (!stale.reason || reason === "offline") stale.reason = reason;
    const at = Date.parse(r.headers.get("x-pcpt-cached-at") || "");
    if (isFinite(at) && (stale.cachedAt == null || at < stale.cachedAt)) stale.cachedAt = at;
    renderStale();
  }

  async function load(path) {
    const r = await fetch(DATA + path, { cache: "no-cache" });
    if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
    noteStale(r);
    return r;
  }

  async function getJSON(path) {
    return (await load(path)).json();
  }

  async function getText(path) {
    return (await load(path)).text();
  }

  function el(tag, attrs, ...children) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k === "class") e.className = v;
      else if (k === "text") e.textContent = v;
      else e.setAttribute(k, v);
    }
    for (const c of children.flat()) {
      if (c == null || c === false) continue;
      e.append(c instanceof Node ? c : document.createTextNode(String(c)));
    }
    return e;
  }

  /** an error above the page's content; no text = clear it */
  function showError(msg) {
    const box = $("status");
    if (!box) return;
    box.hidden = !msg;
    box.className = "status error";
    box.textContent = msg || "";
  }

  /**
   * "12/22 03:50 檢查過". The data time only moves when a price changed, so the time of the
   * last successful check comes from checked.json (written at deploy, see pages.yml).
   */
  async function setUpdated(fetchedAt) {
    const t = Date.parse(fetchedAt || "");
    if (isFinite(t)) { stale.dataAt = t; renderStale(); }
    let checked = NaN;
    try { checked = Date.parse((await getJSON("checked.json")).checked_at); } catch (e) { /* older deploy, offline */ }
    const best = Math.max(isFinite(checked) ? checked : 0, isFinite(t) ? t : 0);
    const f = $("updated"), info = PT.freshness(best || null, Date.now());
    if (f && info) {
      f.textContent = (info.stale ? "⚠ " : "") + info.text;
      f.classList.toggle("late", info.stale);
    }
  }

  // -- pieces ------------------------------------------------------------------

  /** ▲ 1.2% in the direction's colour; screen readers get a word instead of the triangle */
  function move(pct, exact) {
    const text = PT.fmtMove(pct, exact), cls = PT.moveClass(pct, exact);
    if (!/^[▲▼] /.test(text)) return el("span", { class: cls }, text);
    return el("span", { class: cls }, el("span", { "aria-hidden": "true" }, text.slice(0, 2)),
      el("span", { class: "sr" }, text[0] === "▲" ? "漲 " : "跌 "), text.slice(2));
  }

  function tag(text, grey) {
    return text ? el("span", { class: grey ? "tag grey" : "tag" }, text) : null;
  }

  function badge(lab) {
    return lab && el("span", { class: "badge " + lab.cls },
      lab.icon ? el("span", { class: "ic", "aria-hidden": "true" }, lab.icon) : null, lab.text);
  }

  /**
   * "12/16 ▼ 11.0%" and the shop's price before that change. Not just "原 $8,150": on the
   * build page that reads as what the part cost when it was bought.
   */
  function moveLines(m) {
    return m ? [el("small", null, el("span", { class: "muted" }, PT.fmtDay(m.at, Date.now()) + " "), move(m.pct, true)),
      el("small", { class: "muted" }, "調價前 " + PT.fmtPrice(m.from))] : [];
  }

  /** spec lists are one long word to a browser: let them wrap after a slash */
  const breakable = (spec) => spec.replace(/\//g, "/\u200b");

  /**
   * One listing as a link. x: {id, name, price, move: {from, pct, at} | null, lead, shopPrev, flags, over, below}
   * lead goes in front of the grey spec line, over is a small line above the title, below is
   * what stands under the price instead of the last change.
   */
  function itemRow(x) {
    const n = PT.splitName(x.name);
    return el("li", null, el("a", { class: "item", href: "item.html?id=" + encodeURIComponent(x.id) },
      x.over ? el("span", { class: "k" }, x.over) : null,
      el("span", { class: "m" }, el("span", { class: "t" }, n.title),
        el("span", { class: "r" }, [x.lead, breakable(n.spec)].filter(Boolean).join("｜"))),
      // the words that qualify the price stand next to it
      el("span", { class: "p" }, el("b", null, tag(n.bundle), PT.isSale(x) ? tag("下殺") : null,
        PT.isSuspect(x) ? tag("待確認", true) : null, PT.fmtPrice(x.price)), x.below || moveLines(x.move),
        x.shopPrev != null ? el("small", { class: "muted" }, "標示前價 " + PT.fmtPrice(x.shopPrev)) : null)));
  }

  /** a row of buttons where one is pressed: {buttons, sync(value): press it, reveal(value): scroll the row to it} */
  function choices(box, list, cls, onPick) {
    const buttons = list.map(([value, text]) => {
      const b = el("button", { type: "button", class: cls }, text);
      b.addEventListener("click", () => onPick(value));
      return [value, b];
    });
    box.replaceChildren(...buttons.map((x) => x[1]));
    return {
      buttons: Object.fromEntries(buttons),
      sync: (value) => { for (const [v, b] of buttons) b.setAttribute("aria-pressed", String(v === value)); },
      reveal: (value) => {
        const b = (buttons.find((x) => x[0] === value) || [])[1] || box.lastElementChild;
        const r = b.getBoundingClientRect(), row = box.getBoundingClientRect();
        if (r.left < row.left || r.right > row.right) box.scrollLeft += r.left - row.left - (row.width - r.width) / 2;
      },
    };
  }

  /** small trend line; the numbers next to it say the same, so it is hidden from screen readers */
  function spark(points, o) {
    const NS = "http://www.w3.org/2000/svg", W = 100, H = 28;
    const svg = document.createElementNS(NS, "svg");
    for (const [k, v] of [["class", "spark"], ["viewBox", `0 0 ${W} ${H}`], ["preserveAspectRatio", "none"], ["aria-hidden", "true"]]) {
      svg.setAttribute(k, v);
    }
    for (const [cls, d] of [["base", `M0 ${H / 2}H${W}`], ["line", PT.sparkPath(points, Object.assign({ w: W, h: H }, o))]]) {
      const path = document.createElementNS(NS, "path");
      path.setAttribute("class", cls);
      path.setAttribute("d", d);
      svg.append(path);
    }
    return svg;
  }

  // -- PWA: install the service worker (relative path: works under a sub-path)
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      try {
        navigator.serviceWorker.register("sw.js").catch(() => { /* the site works without it */ });
      } catch (e) { /* e.g. blocked in private mode */ }
    });
  }

  window.App = { $, getJSON, getText, el, showError, setUpdated, move, tag, badge, itemRow, breakable, choices, spark };
})();
