/* Pure helpers shared by the pages; also loaded by tests/js under Node. */
(function (root) {
  "use strict";
  const DAY = 86400000;
  const PT = {};

  const nfkc = (s) => String(s || "").normalize("NFKC");

  // ---------------------------------------------------------------- names

  // same list as BUNDLE_LABELS in scraper/match.py; tests/fixtures/bundle_labels.json checks both
  const BUNDLE = [
    [/任搭主機板/, "任搭主機板"], [/任搭/, "任搭價"], [/限搭機/, "限搭機"], [/限搭.*(NAS|QNAP)/i, "限搭 NAS"],
    [/限搭/, "限搭"], [/搭機/, "搭機價"], [/裝機價/, "裝機價"], [/組裝價|限組裝/, "組裝價"], [/限整機/, "限整機"],
    [/筆電.*搭購/, "筆電搭購"], [/套裝.*搭購/, "套裝搭購"], [/主機搭購/, "主機搭購"], [/搭購/, "搭購價"],
  ];
  const PROMO_NOTICE = /任搭(?:優惠|到)/g;

  /** "任搭價", "限搭機" ... when the price needs another purchase, else null */
  PT.bundleLabel = (name) => {
    const s = nfkc(name).replace(PROMO_NOTICE, "");
    const hit = BUNDLE.find(([rx]) => rx.test(s));
    return hit ? hit[1] : null;
  };

  // the bundle words with the brackets around them, e.g. "~任搭價~", "【限搭NAS主機】", "限搭機" in front of {
  const BUNDLE_TEXT = new RegExp(
    "[【(〈~\\[]\\s*[^【】()〈〉~\\[\\]]*(?:任搭(?!優惠|到)|限搭|搭機|組裝價|裝機價|限組裝|限整機|搭購)[^【】()〈〉~\\[\\]]*[】)〉~\\]]?"
    + "|(?:限搭機|任搭價|裝機價|搭機價|組裝價|限組裝|限整機)~?", "g");

  /** Length of the leading part that names the product: up to the first spec list. */
  function titleEnd(s) {
    const close = { "(": ")", "【": "】", "〈": "〉", "[": "]" };
    for (let i = 0; i < s.length; i++) {
      const c = s[i];
      if (c === "/" || c === "〈" || c === "*") {
        // "32G(16G*2)" is inside brackets and skipped below; a bare "*" starts a remark
        if (i > 0) return i;
      } else if (close[c]) {
        const end = s.indexOf(close[c], i + 1);
        const inner = s.slice(i + 1, end < 0 ? s.length : end);
        if (i > 0 && (inner.includes("/") || end < 0)) return i;
        if (end >= 0) i = end;
      }
    }
    return s.length;
  }

  const tidy = (s) => s.replace(/[【】{}〈〉~\[\]]/g, " ").replace(/\(\s*\)/g, " ").replace(/\s*\/[\s/]*/g, "/")
    .replace(/\s+/g, " ").replace(/^[\s/]+|[\s/]+$/g, "");

  /**
   * A listing name split for display: {title, spec, bundle}. title is the brand and
   * model, spec the rest; nothing is dropped except brackets and the words that
   * became the bundle label. Names that cannot be split come back whole as title.
   */
  PT.splitName = (name) => {
    const bundle = PT.bundleLabel(name);
    let s = nfkc(name);
    if (bundle) s = s.replace(BUNDLE_TEXT, " ");
    const m = /\{([^{}]*)\}?/.exec(s);
    let title, spec;
    if (m) {
      const pre = s.slice(0, m.index).trim(), post = s.slice(m.index + m[0].length);
      const inner = m[1].trim();
      // {AX5U6000C3616G-DCLAWH} after a full name is a part number, {NV3 2TB} is the model
      const partNo = pre && /^[A-Z0-9][A-Z0-9().\-_/+]*$/i.test(inner) && (/\d/.test(pre) || pre.length >= 12);
      if (partNo) {
        const n = titleEnd(pre);
        title = pre.slice(0, n);
        spec = pre.slice(n) + " / " + inner + " " + post;
      } else {
        const n = titleEnd(inner);
        title = pre + " " + inner.slice(0, n);
        spec = inner.slice(n) + " " + post;
      }
    } else {
      const n = titleEnd(s.trim());
      title = s.trim().slice(0, n);
      spec = s.trim().slice(n);
    }
    title = tidy(title);
    spec = tidy(spec);
    return title ? { title, spec, bundle } : { title: tidy(s) || nfkc(name), spec: "", bundle };
  };

  // ---------------------------------------------------------------- search

  // any one of a row found in a listing makes the others findable too
  const SYNONYMS = [
    ["華碩", "asus"], ["微星", "msi"], ["技嘉", "gigabyte"], ["華擎", "asrock"], ["映泰", "biostar"],
    ["金士頓", "kingston"], ["美光", "crucial", "micron"], ["三星", "samsung"], ["希捷", "seagate"], ["威騰", "wd"],
    ["東芝", "toshiba"], ["鎧俠", "kioxia"], ["海盜船", "corsair"], ["威剛", "adata"], ["十銓", "team"],
    ["芝奇", "gskill"], ["科賦", "klevv"], ["創見", "transcend"], ["致態", "zhitai"], ["佰維", "biwin"],
    ["酷碼", "cooler master"], ["銀欣", "silverstone"], ["海韻", "seasonic"], ["振華", "super flower"], ["全漢", "fsp"],
    ["安鈦克", "antec"], ["曜越", "thermaltake"], ["利民", "thermalright"], ["貓頭鷹", "noctua"],
    ["九州風神", "deepcool"], ["聯力", "lian li"], ["追風者", "phanteks"], ["喬思伯", "jonsbo"], ["恩傑", "nzxt"],
    ["君主", "montech"], ["保銳", "enermax"], ["美洲獅", "cougar"], ["快睿", "cryorig"],
    ["藍寶石", "sapphire"], ["撼訊", "powercolor"], ["索泰", "zotac"], ["映眾", "inno3d"], ["麗臺", "leadtek"],
    ["羅技", "logitech"], ["雷蛇", "razer"], ["宏碁", "acer"], ["戴爾", "dell"], ["聯想", "lenovo"], ["惠普", "hp"],
    ["明基", "benq"], ["優派", "viewsonic"], ["飛利浦", "philips"], ["群暉", "synology"], ["威聯通", "qnap"],
    ["華芸", "asustor"], ["英特爾", "intel"], ["顯示卡", "顯卡"], ["固態硬碟", "ssd"], ["處理器", "cpu"],
    ["電源供應器", "電供", "psu"], ["主機板", "主板"], ["螢幕", "顯示器"],
  ];

  /** one spelling for capacities, kits, DDR and Wi-Fi, so "32GB(16GBx2)D5-6000" and "32g 16g*2 ddr5-6000" agree */
  const canon = (s) => nfkc(s).toLowerCase().replace(/(^|[^a-z0-9])d([345])-(?=\d{4})/g, "$1ddr$2-")
    .replace(/(\d)\s*gb?(?![a-z0-9]*[a-z]{2})/g, "$1g ").replace(/(\d)\s*tb?(?![a-z])/g, "$1t ")
    .replace(/(\dg)\s*[x*×]\s*(?=\d)/g, "$1*").replace(/wi-fi/g, "wifi").replace(/g\.skill/g, "gskill");
  const latin = (s) => s.match(/[a-z]+|\d+(?:\.\d+)?/g) || [];
  const CJK = /[\u3400-\u9fff]+/g;

  const ROW_OF = new Map(SYNONYMS.flatMap((row) => row.map((w) => [w, row])));
  const words = (test) => [...ROW_OF.keys()].filter(test).join("|");
  const SYN_CJK = new RegExp(words((w) => !/[a-z]/.test(w)), "g");
  const SYN_LATIN = new RegExp(" (" + words((w) => /[a-z]/.test(w)) + ")(?= )", "g");
  const canonOnce = new Map();  // groups and categories repeat thousands of times
  const canonCached = (s) => {
    let c = canonOnce.get(s);
    if (c === undefined) canonOnce.set(s, (c = canon(s)));
    return c;
  };

  /** {cjk, tok}: what a listing can be found by (name, group and category) */
  PT.searchKey = (item) => {
    let text = canon(item.name) + " | " + canonCached((item.group || "") + " | " + (item.category || ""));
    // R5 9600X <-> Ryzen 5 9600X
    text = text.replace(/(^|[^a-z0-9])r([3579])([\s-]*\d{4})/g, "$1r$2$3 ryzen $2 $3");
    if (/m\.2[^|]*pcie/.test(text)) text += " nvme";
    let cjk = text.replace(/\s+/g, ""), tok = " " + latin(text).join(" ") + " ";
    const rows = new Set((cjk.match(SYN_CJK) || []).concat(Array.from(tok.matchAll(SYN_LATIN), (m) => m[1]))
      .map((w) => ROW_OF.get(w)));
    for (const row of rows) {
      for (const w of row) { if (/[a-z]/.test(w)) tok += w + " "; else cjk += "|" + w; }
    }
    return { cjk, tok };
  };

  // "5070 Ti", "2 TB", "27 吋": a unit or suffix typed apart belongs to the number before it
  const GLUED = /^(ti|super|xt|xtx|gre|tb?|gb?|w|hz|吋|[x*×]\d)$/;

  /**
   * query -> [{cjk: [..], tok: " 5070 ti"}], one entry per term. A term that ends in a
   * number gets a closing space: "16G*2" must not find "16G ... 2497MHz".
   */
  PT.queryTerms = (query) => {
    const parts = [];
    for (const w of nfkc(query).toLowerCase().split(/\s+/).filter(Boolean)) {
      const last = parts[parts.length - 1];
      const joins = last && ((GLUED.test(w) && /\d(gb?)?$/.test(last)) || (w === "super" && /\dti$/.test(last)));
      if (joins) parts[parts.length - 1] += w;
      else parts.push(w);
    }
    return parts.map((w) => {
      const c = canon(w).trim();
      const t = latin(c.replace(CJK, " "));
      return { cjk: c.match(CJK) || [], tok: t.length ? " " + t.join(" ") + (/\d$/.test(t[t.length - 1]) ? " " : "") : "" };
    }).filter((t) => t.cjk.length || t.tok);
  };

  const keys = new WeakMap();
  const keyOf = (item) => {
    let k = keys.get(item);
    if (!k) keys.set(item, (k = PT.searchKey(item)));
    return k;
  };

  /**
   * Every term must be found: letters and numbers as whole tokens in order, only the
   * end of a word may be missing ("thermalr", and "5070" also finds "5070 Ti", but
   * "5070 ti" does not find "5070 ... Edition").
   */
  PT.matchQuery = (item, query) => {
    const terms = typeof query === "string" ? PT.queryTerms(query) : query;
    if (!terms.length) return true;
    const k = keyOf(item);
    return terms.every((t) => t.cjk.every((c) => k.cjk.includes(c)) && (!t.tok || k.tok.includes(t.tok)));
  };

  /** listings matching the query; while a number is still being typed ("507") its beginning is enough */
  PT.search = (items, query) => {
    const terms = PT.queryTerms(query);
    const hits = items.filter((it) => PT.matchQuery(it, terms));
    if (hits.length || !terms.some((t) => t.tok.endsWith(" "))) return hits;
    const loose = terms.map((t) => ({ cjk: t.cjk, tok: t.tok.trimEnd() }));
    return items.filter((it) => PT.matchQuery(it, loose));
  };

  /** the categories he buys from, in display order: [slug, short label] */
  PT.CORE = [["cpu", "CPU"], ["vga", "顯示卡"], ["ram", "記憶體"], ["m-2-ssd", "SSD"], ["2-5-3-5-hdd", "HDD"],
    ["mb", "主機板"], ["cat-2ae6c4", "電源"], ["cat-fe6b47", "螢幕"]];

  // ---------------------------------------------------------------- listings

  /** the last price change we saw ourselves: {from, to, pct, at, dir} or null */
  PT.lastMove = (item) => {
    const from = item.our_prev_price;
    if (from == null || from === item.price || !item.changed_at) return null;
    return { from, to: item.price, pct: (item.price - from) / from, at: Date.parse(item.changed_at),
      dir: item.price > from ? "up" : "down" };
  };

  /** the previous price printed by the shop, when we did not see that change (its date is unknown) */
  PT.shopPrev = (item) =>
    (item.prev_price != null && item.prev_price !== item.price && item.prev_price !== item.our_prev_price
      ? item.prev_price : null);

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

  const DATE_PARTS = new Intl.DateTimeFormat("en-US", { timeZone: "Asia/Taipei", hourCycle: "h23",
    year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  const dateParts = (ms) => Object.fromEntries(DATE_PARTS.formatToParts(new Date(ms)).map((x) => [x.type, x.value]));

  /** "12/16" in Asia/Taipei; with the year when it is not the year of `now` */
  PT.fmtDay = (ms, now) => {
    const p = dateParts(ms);
    const md = `${p.month}/${p.day}`;
    return now != null && dateParts(now).year !== p.year ? `${p.year}/${md}` : md;
  };

  /** "12/22 03:50" in Asia/Taipei, 24-hour */
  PT.fmtDayTime = (ms) => {
    const p = dateParts(ms);
    return `${p.month}/${p.day} ${p.hour}:${p.minute}`;
  };

  /** header line: when the shop was last checked, and whether that is suspiciously long ago */
  PT.freshness = (checkedAt, now) => {
    if (checkedAt == null || !isFinite(checkedAt)) return null;
    const stale = now - checkedAt > 30 * 3600000;  // two runs a day; GitHub delays them by hours
    return { stale, text: PT.fmtDayTime(checkedAt) + (stale ? " 之後沒更新" : " 檢查過") };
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

  /** "▼ 1.8%" / "▲ 0.4%" / "持平": symbol and text, the colour is only an extra */
  PT.fmtMove = (pct) => {
    if (pct == null || !isFinite(pct)) return "—";
    const p = Math.round(pct * 1000) / 10;
    return p === 0 ? "持平" : (p > 0 ? "▲ " : "▼ ") + Math.abs(p).toFixed(1) + "%";
  };
  PT.moveClass = (pct) => {
    const p = Math.round((pct || 0) * 1000);
    return p > 0 ? "up" : p < 0 ? "down" : "flat";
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
   * Thresholds of priceStanding: days of history needed for a verdict, the range
   * (max/min - 1) below which a price counts as flat, how close to the lowest price
   * is "near", and the rank (%) up to which it is dear.
   */
  PT.STANDING = { MIN_DAYS: 14, FLAT: 0.02, NEAR_LOW: 0.01, HIGH_RANK: 25 };

  /**
   * Where the current price sits in its own history, weighted by TIME (not by row
   * count): each point's value holds from its ts until the next point's ts (the last
   * one until opts.now). Price CSVs only log changes, so a price that held for 3
   * weeks must weigh more than one that held for a day.
   *
   * points: [{ts, value}] (ts: ISO string or ms; `t`/`v`/`price` also accepted).
   * A point flagged suspect (`suspect: true` or flags incl. "suspect"), or with
   * value <= 0 / empty, is left out together with the time it was in effect.
   * opts.windowDays: only the last N days (default: all history).
   * opts.now: end of the last interval in ms (default Date.now()).
   *
   * status:
   *   "learning"  observed for less than 14 days
   *   "flat"      highest and lowest price are less than 2% apart
   *   "low"       within 1% of the lowest price
   *   "high"      rank <= 25: it has been dearer than now for hardly any time
   *   "mid"       everything else, i.e. the usual price
   *   null        `current` is not a positive number
   * rank = share of time (%) the price was above now, plus half of the time it was
   * exactly as now. Counting the equal time half matters: a price that is back to
   * normal after a sale was never higher, but it is the usual price, not a dear one.
   * minAt / maxAt: when the price last became the lowest / highest.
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

    const spans = [];
    for (let i = 0; i < pts.length; i++) {
      const p = pts[i];
      const end = i + 1 < pts.length ? pts[i + 1].t : now;
      if (!p.bad && end > from) spans.push({ v: p.v, t: Math.max(p.t, from), ms: Math.max(0, Math.min(end, now) - Math.max(p.t, from)) });
    }
    const total = spans.reduce((a, x) => a + x.ms, 0);
    const out = { status: null, rank: null, min: null, minAt: null, max: null, maxAt: null,
      since: spans.length ? spans[0].t : null, spanDays: total / DAY };
    for (const x of spans) {
      if (out.min == null || x.v <= out.min) { out.min = x.v; out.minAt = x.t; }
      if (out.max == null || x.v >= out.max) { out.max = x.v; out.maxAt = x.t; }
    }
    const cur = current == null || current === "" ? NaN : Number(current);
    if (!isFinite(cur) || cur <= 0) return out;
    const S = PT.STANDING;
    if (total <= 0 || out.spanDays < S.MIN_DAYS) {
      out.status = "learning";
      return out;
    }
    const time = (test) => spans.reduce((a, x) => a + (test(x.v) ? x.ms : 0), 0);
    out.rank = ((time((v) => v > cur) + time((v) => v === cur) / 2) / total) * 100;
    const lo = Math.min(out.min, cur), hi = Math.max(out.max, cur);
    out.status = hi / lo - 1 < S.FLAT ? "flat"
      : cur <= lo * (1 + S.NEAR_LOW) ? "low"
        : out.rank <= S.HIGH_RANK ? "high" : "mid";
    return out;
  };

  /**
   * Badge for a priceStanding result: {cls, icon, text, facts} or null. Text + icon on
   * purpose (not colour only); `facts` are the numbers behind it, always shown next to it.
   */
  PT.standingLabel = (st, unit, now) => {
    if (!st || !st.status) return null;
    const d = Math.floor(st.spanDays || 0);
    const range = st.min == null || st.min === st.max ? ""
      : `記錄以來最低 ${PT.fmtUnit(st.min, unit || "NT$")}（${PT.fmtDay(st.minAt, now)}）、` +
        `最高 ${PT.fmtUnit(st.max, unit || "NT$")}（${PT.fmtDay(st.maxAt, now)}）`;
    const same = `記錄 ${Math.max(1, d)} 天，價格沒變過`;
    if (st.status === "learning") {
      return { cls: "learning", icon: "⏳", text: d >= 1 ? `才記錄 ${d} 天` : "剛開始記錄",
        facts: (range || same) + `；滿 ${PT.STANDING.MIN_DAYS} 天才判斷高低` };
    }
    const k = { flat: ["＝", "持平"], low: ["▼", "接近最低"], mid: ["◆", "平常價"], high: ["▲", "偏貴"] }[st.status];
    return { cls: st.status, icon: k[0], text: k[1], facts: range || same };
  };

  // ---------------------------------------------------------------- market page

  /**
   * 型號行情的漲跌。取中位數的序列用 idx（同一批品項的漲跌），因為多上架一張貴的卡中位數
   * 也會動；取最低價的（CPU）直接比最低價，那就是買得到的價格。
   * rows 是該序列在 unit.csv 的列；v0.10.0 以前的列沒有 idx。
   */
  PT.unitChange = (rows, id, meta, now, days) => {
    const useIdx = meta.stat === "median" && rows.some((r) => r.series === id && typeof r.idx === "number");
    const last = PT.pointsOf(rows, "series", id, "value").pop();
    if (!last || last.v == null) return null;
    return PT.changeOver(PT.pointsOf(rows, "series", id, useIdx ? "idx" : "value").filter((p) => p.v != null), now, days);
  };

  /** 取中位數的序列，樣本少於這個值時標「樣本少」（取最低價的本來就常常只有一款） */
  PT.MIN_SAMPLES = 3;

  /** "⚠ 樣本少（n=1）" 或 null；n = 0 是已無在架，另外處理 */
  PT.sampleWarning = (n, stat) =>
    (stat === "median" && typeof n === "number" && n > 0 && n < PT.MIN_SAMPLES ? `⚠ 樣本少（n=${n}）` : null);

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

  /** sort helpers for the list; "recent" only makes sense on listings with a lastMove */
  PT.sorters = {
    page: null,
    priceAsc: (a, b) => a.price - b.price,
    priceDesc: (a, b) => b.price - a.price,
    recent: (a, b) => {
      const x = PT.lastMove(a), y = PT.lastMove(b);
      return (y ? y.at : 0) - (x ? x.at : 0);
    },
  };

  if (typeof module === "object" && module.exports) module.exports = PT;
  else root.PT = PT;
})(this);
