// Caching-strategy helpers of site/sw.js (pure functions in site/sw-lib.js).
const test = require("node:test");
const assert = require("node:assert/strict");
const SW = require("../../site/sw-lib.js");
const PT = require("../../site/lib.js");

const SCOPE = "https://iamman307.github.io/pc-price-tracker/";
const u = (p) => SCOPE + p;

// -- classify / cache keys -----------------------------------------------------

test("classify: price data is network-first", () => {
  for (const p of ["data/latest.json", "data/items.json", "data/builds.json", "data/index/series.json",
                   "data/prices/ram.csv", "data/index/chain.csv", "data/builds_history.csv",
                   "data/prices/%E8%A8%98%E6%86%B6%E9%AB%94.csv"]) {
    assert.equal(SW.classify(u(p), SCOPE), "data", p);
  }
});

test("classify: app shell is stale-while-revalidate", () => {
  for (const p of ["", "index.html", "item.html?id=abc", "style.css", "lib.js", "sw-lib.js",
                   "manifest.webmanifest", "icons/icon-192.png"]) {
    assert.equal(SW.classify(u(p), SCOPE), "shell", p);
  }
  assert.equal(SW.classify("https://cdn.jsdelivr.net/npm/uplot@1.6.32/dist/uPlot.iife.min.js", SCOPE), "shell");
});

test("classify: everything else is left to the browser", () => {
  assert.equal(SW.classify(u("sw.js"), SCOPE), null);                     // the worker itself
  assert.equal(SW.classify(u("data/README.md"), SCOPE), null);
  assert.equal(SW.classify(u("data/latest.json"), SCOPE, "POST"), null);  // only GET
  assert.equal(SW.classify("https://iamman307.github.io/other-repo/index.html", SCOPE), null);  // outside scope
  assert.equal(SW.classify("https://example.com/x.js", SCOPE), null);     // unknown CDN
  assert.equal(SW.classify("http://cdn.jsdelivr.net/npm/x@1.0.0/x.js", SCOPE), null);  // not https
});

test("classify works under a sub-path and at the root", () => {
  assert.equal(SW.classify("https://x.test/data/latest.json", "https://x.test/"), "data");
  assert.equal(SW.classify("https://x.test/pc-price-tracker/data/latest.json", "https://x.test/"), null);
});

test("cacheKey drops ?query for shell pages only", () => {
  assert.equal(SW.cacheKey(u("item.html?id=abc#x"), "shell", SCOPE), u("item.html"));
  assert.equal(SW.cacheKey(u("data/latest.json?x=1"), "data", SCOPE), u("data/latest.json?x=1"));
  const cdn = "https://cdn.jsdelivr.net/npm/uplot@1.6.32/dist/uPlot.min.css?v=1";
  assert.equal(SW.cacheKey(cdn, "shell", SCOPE), cdn);
});

test("app shell list is relative (no leading slash)", () => {
  assert.ok(SW.SHELL.includes("./") && SW.SHELL.includes("index.html"));
  for (const p of SW.SHELL) assert.ok(!p.startsWith("/") && !p.includes("://"), p);
});

// -- versions -------------------------------------------------------------------

test("cache name carries the version; old versions are cleared", () => {
  const cur = SW.cacheName("0.7.0");
  assert.equal(cur, "pcpt-v0.7.0");
  assert.deepEqual(SW.staleCaches(["pcpt-v0.6.0", cur, "pcpt-v0.7.0-rc", "other-app"], cur),
                   ["pcpt-v0.6.0", "pcpt-v0.7.0-rc"]);
  assert.deepEqual(SW.staleCaches([cur], cur), []);
});

// -- network-first ------------------------------------------------------------------

const resp = (body, status = 200) => new Response(body, { status });
const later = (ms, v, fail) => new Promise((res, rej) => setTimeout(() => (fail ? rej(v) : res(v)), ms));

test("network-first: fresh network answer wins", async () => {
  const r = await SW.networkFirst({ network: () => later(5, resp("net")), cached: async () => resp("old"),
                                    timeoutMs: 100 });
  assert.equal(r.source, "network");
  assert.equal(await r.response.text(), "net");
});

test("network-first: offline falls back to the cache at once", async () => {
  const t0 = Date.now();
  const r = await SW.networkFirst({ network: () => later(5, new TypeError("offline"), true),
                                    cached: async () => resp("old"), timeoutMs: 1000 });
  assert.equal(r.source, "offline");
  assert.equal(await r.response.text(), "old");
  assert.ok(Date.now() - t0 < 500, "did not wait for the timeout");
});

test("network-first: slow network -> cache after the timeout", async () => {
  const r = await SW.networkFirst({ network: () => later(300, resp("net")), cached: async () => resp("old"),
                                    timeoutMs: 20 });
  assert.equal(r.source, "timeout");
  assert.equal(await r.response.text(), "old");
});

test("network-first: slow network and empty cache -> keep waiting", async () => {
  const r = await SW.networkFirst({ network: () => later(60, resp("net")), cached: async () => undefined,
                                    timeoutMs: 10 });
  assert.equal(r.source, "network");
  assert.equal(await r.response.text(), "net");
});

test("network-first: HTTP error uses the cache, or passes the error through", async () => {
  let r = await SW.networkFirst({ network: async () => resp("x", 503), cached: async () => resp("old"),
                                  timeoutMs: 100 });
  assert.equal(r.source, "error");
  r = await SW.networkFirst({ network: async () => resp("x", 404), cached: async () => undefined, timeoutMs: 100 });
  assert.equal(r.source, "network");
  assert.equal(r.response.status, 404);
});

test("network-first: offline with nothing cached rejects", async () => {
  await assert.rejects(SW.networkFirst({ network: async () => { throw new TypeError("offline"); },
                                        cached: async () => undefined, timeoutMs: 10 }), TypeError);
  // also after the timeout already fired
  await assert.rejects(SW.networkFirst({ network: () => later(40, new TypeError("late"), true),
                                        cached: async () => undefined, timeoutMs: 5 }), /late/);
});

test("network-first: default timeout is 4 seconds", async () => {
  let waited = null;
  await SW.networkFirst({ network: async () => resp("net"), cached: async () => undefined,
                          setTimer: (fn, ms) => { waited = ms; return 1; }, clearTimer: () => {} });
  assert.equal(waited, 4000);
  assert.equal(SW.DATA_TIMEOUT_MS, 4000);
});

test("network-first: a broken cache lookup counts as empty", async () => {
  const r = await SW.networkFirst({ network: () => later(30, resp("net")),
                                    cached: async () => { throw new Error("quota"); }, timeoutMs: 5 });
  assert.equal(r.source, "network");
});

// -- stale-while-revalidate ----------------------------------------------------------

test("stale-while-revalidate: cached copy now, network refreshes in background", async () => {
  let fetched = false;
  const r = await SW.staleWhileRevalidate({ network: () => later(20, resp("new")).then((x) => { fetched = true; return x; }),
                                            cached: async () => resp("old") });
  assert.equal(r.source, "cache");
  assert.equal(await r.response.text(), "old");
  assert.equal(fetched, false);
  await r.revalidate;
  assert.equal(fetched, true);
});

test("stale-while-revalidate: nothing cached -> network; offline revalidation is harmless", async () => {
  let r = await SW.staleWhileRevalidate({ network: async () => resp("new"), cached: async () => undefined });
  assert.equal(r.source, "network");
  r = await SW.staleWhileRevalidate({ network: () => later(5, new TypeError("offline"), true),
                                      cached: async () => resp("old") });
  assert.equal(r.source, "cache");
  await assert.rejects(r.revalidate);
});

test("cacheable / withHeaders", async () => {
  assert.equal(SW.cacheable(resp("a")), true);
  assert.equal(SW.cacheable(resp("a", 500)), false);
  assert.equal(SW.cacheable({ ok: false, type: "opaque" }), true);
  assert.equal(SW.cacheable(undefined), false);
  const r = SW.withHeaders(new Response("x", { status: 200, headers: { "content-type": "text/csv" } }),
                           { [SW.STALE_HEADER]: "offline" });
  assert.equal(r.headers.get("x-pcpt-stale"), "offline");
  assert.equal(r.headers.get("content-type"), "text/csv");
  assert.equal(await r.text(), "x");
});

// -- banner text (lib.js) -----------------------------------------------------------

test("staleNotice tells the user the data is old", () => {
  const t = Date.parse("2026-12-11T18:17:00+08:00");
  assert.equal(PT.staleNotice("offline", t), "目前離線，顯示的是 " + PT.fmtDate(t, true) + " 的資料");
  assert.match(PT.staleNotice("offline", null, t), /存下的資料$/);
  assert.match(PT.staleNotice("offline"), /^目前離線，顯示的是 先前存下的資料$/);
  assert.match(PT.staleNotice("timeout", t), /^網路回應太慢/);
  assert.match(PT.staleNotice("error", t), /^暫時連不上網站/);
});
