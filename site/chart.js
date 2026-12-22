/* The line chart of the market, build and item pages (uPlot). A line of text above it
 * shows the value under the finger or the mouse. */
(function () {
  "use strict";
  const { el } = App;
  const DAY = 86400, MONTH = 30 * DAY, YEAR = 365 * DAY;
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const live = new Set();

  /**
   * Draw into box. opt: {points: [{t, v}] oldest first (v null = no data), fmt(v), pad}
   * pad is the least room above and below the line, in the unit of v.
   */
  function line(box, opt) {
    const read = el("p", { class: "read" }), plotBox = el("div", { class: "plot" });
    box.replaceChildren(read, plotBox);
    if (!opt.points.some((p) => p.v != null)) {
      read.textContent = "還沒有資料。";
      return;
    }
    if (typeof uPlot === "undefined") {
      read.textContent = "圖表載入失敗，請連上網路後再開一次。";
      return;
    }
    const data = PT.stepData(opt.points, Date.now());
    const range = PT.yRange(data[1], opt.pad);
    const idle = matchMedia("(hover: hover)").matches ? "滑鼠移到圖上，看每一天的數字" : "按住圖左右滑，看每一天的數字";

    const show = (u) => {
      const i = u.cursor.idx, v = i == null ? null : data[1][i];
      if (i == null || u.cursor.left < 0) read.textContent = idle;
      else read.replaceChildren(PT.fmtDay(data[0][i] * 1000, Date.now()) + "　", el("b", null, v == null ? "沒有資料" : opt.fmt(v)));
    };
    const chart = { box: plotBox, plot: null };
    chart.draw = () => {
      if (chart.plot) chart.plot.destroy();
      const font = "12px system-ui, sans-serif", grid = { stroke: css("--line"), width: 1 };
      const width = plotBox.clientWidth || 320;
      chart.plot = new uPlot({
        width, height: 200, padding: [8, 6, 0, 0], legend: { show: false },
        tzDate: (ts) => uPlot.tzDate(new Date(ts * 1000), "Asia/Taipei"),
        scales: { x: { time: true }, y: { range: () => range } },
        axes: [
          { stroke: css("--muted"), font, grid: { show: false }, ticks: { show: false }, size: 26, gap: 6, space: 58,
            incrs: [1, 2, 3, 5, 7, 10, 14].map((d) => d * DAY).concat([1, 2, 3, 6].map((m) => m * MONTH), YEAR, 2 * YEAR),
            values: (u, xs) => xs.map((x) => PT.fmtDay(x * 1000, Date.now())) },
          { stroke: css("--muted"), font, grid, ticks: { show: false }, gap: 6, space: 38,
            size: (u, labels) => 14 + 7 * Math.max(0, ...(labels || []).map((s) => s.length)),
            values: (u, ys) => ys.map(opt.fmt) },
        ],
        series: [{}, { stroke: css("--accent"), width: 2, paths: uPlot.paths.stepped({ align: 1 }), points: { show: false } }],
        cursor: { y: false, drag: { x: false, y: false }, points: { size: 10, width: 2, stroke: css("--bg"), fill: css("--accent") } },
        hooks: { setCursor: [show] },
      }, data, plotBox);
      const over = chart.plot.over;
      const follow = (e) => {
        if (e.pointerType === "mouse") return;  // uPlot follows the mouse by itself
        const r = over.getBoundingClientRect();
        chart.plot.setCursor({ left: Math.max(0, Math.min(r.width - 1, e.clientX - r.left)), top: 1 });
      };
      over.addEventListener("pointerdown", follow);
      over.addEventListener("pointermove", follow);
    };
    read.textContent = idle;
    chart.draw();
    live.add(chart);
  }

  /** forget charts whose box is gone or hidden for good */
  function each(fn) {
    for (const c of live) {
      if (!document.contains(c.box)) live.delete(c);
      else if (c.box.clientWidth) fn(c);
    }
  }
  let timer;
  window.addEventListener("resize", () => {
    clearTimeout(timer);
    timer = setTimeout(() => each((c) => c.plot.setSize({ width: c.box.clientWidth, height: 200 })), 150);
  });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => each((c) => c.draw()));

  App.chart = line;
})();
