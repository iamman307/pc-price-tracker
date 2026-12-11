/* Shared page helpers (browser only). */
(function () {
  "use strict";
  const DATA = "data/";

  // -- offline cache notice (headers set by sw.js) -------------------------
  const stale = { reason: null, cachedAt: null, dataAt: null };

  function renderStale() {
    if (!stale.reason) return;
    let box = document.getElementById("offline");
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

  function showError(msg) {
    const box = document.getElementById("status");
    if (!box) return;
    box.hidden = false;
    box.className = "status error";
    box.textContent = msg;
  }

  function setUpdated(fetchedAt) {
    const f = document.getElementById("updated");
    if (f && fetchedAt) f.textContent = "資料更新：" + PT.fmtDate(Date.parse(fetchedAt), true);
    const t = Date.parse(fetchedAt || "");
    if (isFinite(t)) { stale.dataAt = t; renderStale(); }
  }

  // -- PWA: install the service worker (relative path: works under a sub-path)
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      try {
        navigator.serviceWorker.register("sw.js").catch(() => { /* the site works without it */ });
      } catch (e) { /* e.g. blocked in private mode */ }
    });
  }

  window.App = { getJSON, getText, el, showError, setUpdated };
})();
