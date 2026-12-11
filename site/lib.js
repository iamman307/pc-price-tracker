/* Pure helpers shared by the pages; also loaded by tests/js under Node. */
(function (root) {
  "use strict";
  const DAY = 86400000;
  const PT = {};

  PT.normalize = (s) => String(s || "").normalize("NFKC").toLowerCase();

  /** every whitespace-separated term must appear in the item name */
  PT.matchQuery = (item, query) => {
    const terms = PT.normalize(query).split(/\s+/).filter(Boolean);
    if (!terms.length) return true;
    const name = PT.normalize(item.name);
    return terms.every((t) => name.includes(t));
  };

  PT.trend = (item) => {
    if (item.prev_price == null || item.prev_price === item.price) return null;
    return item.price > item.prev_price ? "up" : "down";
  };

  PT.isSale = (item) => (item.flags || []).some((f) => f.startsWith("下殺"));
  PT.isSuspect = (item) => (item.flags || []).includes("suspect");

  PT.fmtPrice = (n) => (n == null ? "—" : "$" + Number(n).toLocaleString("en-US"));

  PT.fmtPct = (x) => {
    if (x == null || !isFinite(x)) return "—";
    const p = (x * 100).toFixed(1);
    return (x > 0 ? "+" : "") + p + "%";
  };

  PT.fmtDate = (ms, withTime) => {
    const opt = { timeZone: "Asia/Taipei", year: "numeric", month: "2-digit", day: "2-digit" };
    if (withTime) Object.assign(opt, { hour: "2-digit", minute: "2-digit", hour12: false });
    return new Date(ms).toLocaleString("zh-TW", opt);
  };

  /** "ts,id,price" CSV -> [{ts, t, id, price}] (header skipped, blank lines ignored) */
  PT.parseCsv = (text) => {
    const out = [];
    const lines = String(text || "").split(/\r?\n/);
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i].trim();
      if (!line || (i === 0 && line.startsWith("ts,"))) continue;
      const [ts, id, price] = line.split(",");
      const t = Date.parse(ts);
      const p = Number(price);
      if (!id || !isFinite(t) || !isFinite(p)) continue;
      out.push({ ts, t, id, price: p });
    }
    return out;
  };

  /** generic header CSV (no quoting) -> array of objects; numeric-looking cells become numbers */
  PT.parseTable = (text) => {
    const lines = String(text || "").split(/\r?\n/).filter((l) => l.trim());
    if (!lines.length) return [];
    const head = lines[0].split(",");
    return lines.slice(1).map((line) => {
      const cells = line.split(",");
      const o = {};
      head.forEach((h, i) => {
        const v = cells[i] == null ? "" : cells[i];
        o[h] = v !== "" && /^-?\d+(\.\d+)?$/.test(v) ? Number(v) : v;
      });
      return o;
    });
  };

  /** price points of one item, oldest first */
  PT.seriesFor = (rows, id) =>
    rows.filter((r) => r.id === id).map((r) => ({ t: r.t, price: r.price })).sort((a, b) => a.t - b.t);

  /** price in effect at time t (last point at or before t), or null */
  PT.priceAt = (series, t) => {
    let found = null;
    for (const p of series) {
      if (p.t <= t) found = p;
      else break;
    }
    return found;
  };

  /**
   * Historical min/max (first time reached) and change over the last `days`.
   * If the item is younger than `days`, the change is measured from its first
   * price and `partial` is true.
   */
  PT.stats = (series, nowMs, days = 30) => {
    if (!series.length) return null;
    let min = series[0], max = series[0];
    for (const p of series) {
      if (p.price < min.price) min = p;
      if (p.price > max.price) max = p;
    }
    const cur = series[series.length - 1];
    const since = nowMs - days * DAY;
    let base = PT.priceAt(series, since);
    let partial = false;
    if (!base) {
      base = series[0];
      partial = true;
    }
    return {
      current: cur.price,
      min: min.price, minAt: min.t,
      max: max.price, maxAt: max.t,
      change: { from: base.price, to: cur.price, pct: (cur.price - base.price) / base.price,
                since: partial ? base.t : since, partial },
    };
  };

  /** uPlot data for a stepped line, extended to `nowMs` so the last step is visible */
  PT.stepData = (series, nowMs) => {
    const xs = series.map((p) => p.t / 1000);
    const ys = series.map((p) => p.price);
    if (series.length && nowMs / 1000 > xs[xs.length - 1]) {
      xs.push(nowMs / 1000);
      ys.push(ys[ys.length - 1]);
    }
    return [xs, ys];
  };

  /** builds_history.csv row complete? (rows from before the `complete` column: all parts found) */
  PT.rowComplete = (r) => {
    if (r.complete === "true" || r.complete === true) return true;
    if (r.complete === "false" || r.complete === false) return false;
    return r.parts_found === r.parts_total;
  };

  /** uPlot data for a build's daily totals: [xs, complete totals, incomplete totals] (null = gap) */
  PT.buildChartData = (rows) => {
    const sorted = rows.slice().sort((a, b) => String(a.date).localeCompare(String(b.date)));
    const xs = sorted.map((r) => Date.parse(r.date + "T12:00:00+08:00") / 1000);
    const full = sorted.map((r) => (PT.rowComplete(r) ? r.total : null));
    const part = sorted.map((r) => (PT.rowComplete(r) ? null : r.total));
    return [xs, full, part];
  };

  /** headline for an incomplete build quote, or null when every part was found */
  PT.buildShortfall = (b) => {
    if (b.complete !== false) return null;
    const missing = (b.missing && b.missing.length ? b.missing
      : (b.parts || []).filter((p) => !p.found).map((p) => p.part)).join("、");
    return `已找到 ${b.parts_found}/${b.parts_total} 項，合計 ${PT.fmtPrice(b.total)}` +
      `（缺：${missing}${b.purchase_total ? "，無法與當初比較" : ""}）`;
  };

  /**
   * Points of one key from a long-format table (rows from parseTable):
   * [{t, v}] oldest first; an empty cell becomes v = null (no data that period).
   */
  PT.pointsOf = (rows, keyField, key, valueField) =>
    rows.filter((r) => r[keyField] === key)
      .map((r) => ({ t: Date.parse(r.ts), v: typeof r[valueField] === "number" ? r[valueField] : null }))
      .filter((p) => isFinite(p.t))
      .sort((a, b) => a.t - b.t);

  /** last point with a value, or null */
  PT.lastValue = (points) => {
    for (let i = points.length - 1; i >= 0; i--) if (points[i].v != null) return points[i];
    return null;
  };

  /**
   * Change of the latest value against the value in effect `days` ago.
   * Younger series are measured from their first value (partial = true).
   * Returns null when there is no value, or the series has gone dark.
   */
  PT.changeOver = (points, nowMs, days = 30) => {
    const vals = points.filter((p) => p.v != null);
    const last = points[points.length - 1];
    if (!vals.length || !last || last.v == null) return null;
    const since = nowMs - days * DAY;
    let base = null;
    for (const p of vals) {
      if (p.t <= since) base = p;
      else break;
    }
    const partial = !base;
    if (!base) base = vals[0];
    const cur = vals[vals.length - 1];
    return { from: base.v, to: cur.v, pct: (cur.v - base.v) / base.v, since: partial ? base.t : since, partial };
  };

  /** format a market value by its unit (series.json "unit", or "index") */
  PT.fmtUnit = (v, unit) => {
    if (v == null) return "—";
    if (unit === "index") return Number(v).toFixed(1);
    if (unit === "NT$") return PT.fmtPrice(Math.round(v));
    const m = /^NT\$\/(.+)$/.exec(unit || "");
    if (m) return "$" + Number(v).toLocaleString("en-US", { maximumFractionDigits: v < 100 ? 2 : 0 }) + "/" + m[1];
    return String(v);
  };

  /**
   * Banner text when data came from the offline cache (see sw.js).
   * reason: "offline" | "timeout" | "error"; dataAt: the data's own fetch time
   * (ms) if the page knows it, else cachedAt: when the copy was downloaded.
   */
  PT.staleNotice = (reason, dataAt, cachedAt) => {
    const when = dataAt != null && isFinite(dataAt) ? PT.fmtDate(dataAt, true) + " 的資料"
      : cachedAt != null && isFinite(cachedAt) ? PT.fmtDate(cachedAt, true) + " 存下的資料"
        : "先前存下的資料";
    if (reason === "timeout") return "網路回應太慢，先顯示 " + when + "（價格可能不是最新）";
    if (reason === "error") return "暫時連不上網站，顯示的是 " + when + "（價格可能不是最新）";
    return "目前離線，顯示的是 " + when;
  };

  /** sort helpers for the list */
  PT.sorters = {
    page: null,
    priceAsc: (a, b) => a.price - b.price,
    priceDesc: (a, b) => b.price - a.price,
    recent: (a, b) => String(b.changed_at || "").localeCompare(String(a.changed_at || "")),
  };

  if (typeof module === "object" && module.exports) module.exports = PT;
  else root.PT = PT;
})(this);
