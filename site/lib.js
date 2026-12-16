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

  /** YYYY-MM-DD in Asia/Taipei */
  PT.fmtYMD = (ms) => {
    const parts = {};
    for (const x of new Intl.DateTimeFormat("en-US", { timeZone: "Asia/Taipei", year: "numeric",
      month: "2-digit", day: "2-digit" }).formatToParts(new Date(ms))) parts[x.type] = x.value;
    return `${parts.year}-${parts.month}-${parts.day}`;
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

  /**
   * Thresholds of priceStanding. pctCheaper is the share of observed time (0–100)
   * during which the price was strictly higher than now.
   */
  PT.STANDING = { LOW: 80, HIGH: 20, MIN_DAYS: 14, MIN_LEVELS: 3 };

  /**
   * Where the current price sits in its own history, weighted by TIME (not by
   * row count): each point's value holds from its ts until the next point's ts
   * (the last one until opts.now). Price CSVs only log changes, so a price that
   * held for 3 weeks must weigh more than one that held for a day.
   *
   * points: [{ts, value}] (ts: ISO string or ms; `t`/`v`/`price` also accepted).
   * A point flagged suspect (`suspect: true` or flags incl. "suspect"), or with
   * value <= 0 / empty, is left out together with the time it was in effect.
   * opts.windowDays: only the last N days (default: all history).
   * opts.now: end of the last interval in ms (default Date.now()).
   *
   * status: "low" (pctCheaper >= 80) / "mid" / "high" (pctCheaper <= 20), or
   * "learning" when less than 14 days were observed or fewer than 3 distinct
   * prices were seen (no verdict then, pctCheaper is null); null when `current`
   * is not a positive number. min/median/max cover the same time span; median
   * is time-weighted. since = first counted point (ms), spanDays = observed days.
   */
  PT.priceStanding = (points, current, opts) => {
    const o = opts || {};
    const now = o.now != null && isFinite(o.now) ? Number(o.now) : Date.now();
    const from = o.windowDays > 0 ? now - o.windowDays * DAY : -Infinity;
    const pts = [];
    for (const p of points || []) {
      if (!p) continue;
      const rawT = p.ts !== undefined ? p.ts : p.t;
      const t = typeof rawT === "number" ? rawT : Date.parse(rawT);
      if (!isFinite(t) || t > now) continue;
      const raw = p.value !== undefined ? p.value : p.v !== undefined ? p.v : p.price;
      const v = raw == null || raw === "" ? NaN : Number(raw);
      const suspect = p.suspect === true || (Array.isArray(p.flags) && p.flags.includes("suspect"));
      pts.push({ t, v, bad: suspect || !isFinite(v) || v <= 0 });
    }
    pts.sort((a, b) => a.t - b.t);

    const spans = [], samples = [];
    for (let i = 0; i < pts.length; i++) {
      const p = pts[i];
      const end = i + 1 < pts.length ? pts[i + 1].t : now;
      if (p.bad || end <= from) continue;
      samples.push(p);
      const s = Math.max(p.t, from), e = Math.min(end, now);
      if (e > s) spans.push({ v: p.v, ms: e - s });
    }
    const total = spans.reduce((a, x) => a + x.ms, 0);
    const vals = samples.map((p) => p.v);
    const out = {
      status: null, pctCheaper: null,
      min: vals.length ? Math.min(...vals) : null,
      median: null,
      max: vals.length ? Math.max(...vals) : null,
      since: samples.length ? Math.max(samples[0].t, from) : null,
      nSamples: samples.length,
      spanDays: total / DAY,
      levels: new Set(vals).size,
    };
    if (total > 0) {
      const sorted = spans.slice().sort((a, b) => a.v - b.v);
      let acc = 0;
      for (const x of sorted) {
        acc += x.ms;
        if (acc >= total / 2) { out.median = x.v; break; }
      }
    } else if (vals.length) {
      out.median = vals[vals.length - 1];
    }
    const cur = current == null || current === "" ? NaN : Number(current);
    if (!isFinite(cur) || cur <= 0) return out;
    if (total <= 0 || out.spanDays < PT.STANDING.MIN_DAYS || out.levels < PT.STANDING.MIN_LEVELS) {
      out.status = "learning";
      return out;
    }
    const above = spans.reduce((a, x) => a + (x.v > cur ? x.ms : 0), 0);
    out.pctCheaper = (above / total) * 100;
    out.status = out.pctCheaper >= PT.STANDING.LOW ? "low"
      : out.pctCheaper <= PT.STANDING.HIGH ? "high" : "mid";
    return out;
  };

  /** "NT$" amounts with thousands separators; per-unit values keep their unit */
  PT.fmtNT = (v, unit) => {
    if (v == null || !isFinite(v)) return "—";
    if (unit === "index") return Number(v).toFixed(1);
    const m = /^NT\$\/(.+)$/.exec(unit || "");
    if (m) return "NT$" + Number(v).toLocaleString("en-US", { maximumFractionDigits: v < 100 ? 2 : 0 }) + "/" + m[1];
    return "NT$" + Math.round(v).toLocaleString("en-US");
  };

  /**
   * Badge for a priceStanding result: {cls, icon, text, detail} or null.
   * Text + icon on purpose (not colour only). Learning never says cheap/expensive.
   */
  PT.standingLabel = (st, unit) => {
    if (!st || !st.status) return null;
    if (st.status === "learning") {
      const d = Math.floor(st.spanDays || 0);
      return { cls: "learning", icon: "⏳",
        text: d >= 1 ? `資料累積中（已 ${d} 天）` : "資料累積中（未滿 1 天）",
        detail: `已觀察${d >= 1 ? " " + d + " 天" : "不到 1 天"}、${st.levels || 0} 個價位；` +
          `滿 ${PT.STANDING.MIN_DAYS} 天且有 ${PT.STANDING.MIN_LEVELS} 個以上不同價位後才會給判斷` };
    }
    const k = { low: ["▼", "接近低點"], mid: ["◆", "價位中等"], high: ["▲", "偏貴"] }[st.status];
    const p = st.pctCheaper;
    // round toward the middle so the shown % never crosses the 20/80 thresholds
    const shown = Math.min(99, Math.max(1, p >= 50 ? Math.floor(p) : Math.ceil(p)));
    const pct = p >= 100 ? "比過去所有時間都便宜"
      : p <= 0 ? "過去沒有比現在更貴的時候"
        : `比過去 ${shown}% 的時間便宜`;
    return { cls: st.status, icon: k[0], text: k[1], pct,
      range: `最低 ${PT.fmtNT(st.min, unit)}／中位 ${PT.fmtNT(st.median, unit)}／最高 ${PT.fmtNT(st.max, unit)}`,
      detail: `${pct}（最低 ${PT.fmtNT(st.min, unit)}／中位 ${PT.fmtNT(st.median, unit)}／最高 ${PT.fmtNT(st.max, unit)}）` };
  };

  // ---------------------------------------------------------------- market page (v0.9.0)

  /** 單位化行情：最新一筆樣本數少於這個值，就標「樣本少」並不顯示 30 日漲跌 */
  PT.MIN_SAMPLES = 3;

  /** n 是 1 ~ MIN_SAMPLES-1（0 或空白＝已無在架，另外處理） */
  PT.fewSamples = (n) => typeof n === "number" && isFinite(n) && n > 0 && n < PT.MIN_SAMPLES;

  /** "⚠ 樣本少（n=1）" 或 null */
  PT.sampleWarning = (n) => (PT.fewSamples(n) ? `⚠ 樣本少（n=${n}）` : null);

  /**
   * chain.csv 一列的調價計數 {up, down, added, removed}；
   * v0.9.0 之前的舊列（欄位不存在或空白）回傳 null。
   */
  PT.movesOf = (row) => {
    if (!row) return null;
    const keys = ["up", "down", "added", "removed"];
    if (!keys.every((k) => typeof row[k] === "number" && isFinite(row[k]))) return null;
    const o = {};
    for (const k of keys) o[k] = row[k];
    return o;
  };

  /** "↑3 ↓5"（只算同款漲跌）；舊資料 "—" */
  PT.fmtMoves = (row) => {
    const m = PT.movesOf(row);
    return m ? `↑${m.up} ↓${m.down}` : "—";
  };

  /**
   * 最近一次抓取的全站加總：{ts, t, up, down, added, removed, changed}；
   * 那次的列都是舊格式時計數欄為 null。沒有資料回傳 null。
   */
  PT.chainSummary = (rows) => {
    let ts = null, t = -Infinity;
    for (const r of rows || []) {
      const x = Date.parse(r.ts);
      if (isFinite(x) && x > t) { t = x; ts = r.ts; }
    }
    if (ts == null) return null;
    const out = { ts, t, up: null, down: null, added: null, removed: null, changed: null };
    for (const r of rows) {
      if (r.ts !== ts) continue;
      const m = PT.movesOf(r);
      if (!m) continue;
      for (const k of ["up", "down", "added", "removed"]) out[k] = (out[k] || 0) + m[k];
    }
    if (out.up != null) out.changed = out.up + out.down;
    return out;
  };

  /** 表格上方的總覽句 */
  PT.fmtChainSummary = (sum) => {
    if (!sum) return "還沒有抓取資料。";
    const when = PT.fmtDate(sum.t, true);
    if (sum.changed == null) return `最近一次抓取（${when}）：—（調價統計從 v0.9.0 之後的抓取開始記錄）`;
    return `最近一次抓取（${when}）：全站 ${sum.changed} 件調價、${sum.up} 件漲、${sum.down} 件跌、` +
      `${sum.added} 件新增、${sum.removed} 件下架`;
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
