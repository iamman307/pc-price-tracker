/* Shared page helpers (browser only). */
(function () {
  "use strict";
  const DATA = "data/";

  async function getJSON(path) {
    const r = await fetch(DATA + path, { cache: "no-cache" });
    if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
    return r.json();
  }

  async function getText(path) {
    const r = await fetch(DATA + path, { cache: "no-cache" });
    if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
    return r.text();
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
  }

  window.App = { getJSON, getText, el, showError, setUpdated };
})();
