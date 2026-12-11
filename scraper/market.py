"""Market indices (PLAN §3.4).

Usage (after ``python -m scraper.update``):
    python -m scraper.market            # update data/index/
    python -m scraper.market --dry-run  # print, write nothing

A. Matched-model chain index, one per category. For every fetch, take the
   items that were listed both last time and this time (same id), compute
   p_t / p_{t-1}, take the median, and multiply it onto the previous value.
   The first fetch a category is seen is 100. Items flagged ``suspect`` are
   left out. With fewer than 5 matched items the period has no value (the
   index carries over unchanged to the next period).

B. Unit prices for categories whose spec can be parsed:
   DRAM (desktop DDR5/DDR4, NT$/GB median, and the 16G×2 kit median),
   SSD (NVMe/SATA NT$/GB median, and the 1TB/2TB median), HDD (NT$/TB median),
   GPU (median per chip family, e.g. "RTX 4060 Ti 8G"),
   CPU (lowest price per model; boxed/tray/MPK listings count as one model).
   Bundle-only prices (搭機價, 組裝價, 任搭 ...) and suspect items are left out.

Files under data/index/:
    chain.csv    ts,category,matched,ratio,index   one row per category per fetch
    unit.csv     ts,series,value,n                 change-only (value or n changed)
    series.json  {series: {label, group, unit, stat}}
    state.json   last processed fetch: prices, chain values, unit values

Exit codes: 0 ok, 1 no data.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from dataclasses import dataclass, field
from pathlib import Path

from scraper import specs
from scraper.update import SUSPECT, _atomic_write, _dump_json, _gh_output

BASE = 100.0
MIN_MATCHED = 5
CHAIN_HEADER = ["ts", "category", "matched", "ratio", "index"]
UNIT_HEADER = ["ts", "series", "value", "n"]

# which coolpc category feeds which unit group (matched on the category name)
UNIT_CATEGORIES = {
    "dram": (re.compile(r"記憶體|RAM", re.I), None),
    "ssd": (re.compile(r"固態硬碟|SSD", re.I), None),
    "hdd": (re.compile(r"硬碟|HDD", re.I), re.compile(r"外接|固態|SSD|隨身|NAS", re.I)),
    "gpu": (re.compile(r"顯示卡|VGA", re.I), None),
    "cpu": (re.compile(r"處理器|CPU", re.I), None),
}


class DataError(RuntimeError):
    pass


def unit_group(category: str) -> str | None:
    for group, (inc, exc) in UNIT_CATEGORIES.items():
        if inc.search(category) and not (exc and exc.search(category)):
            return group
    return None


def _usable(it: dict) -> bool:
    return bool(it.get("price")) and it["price"] > 0 and SUSPECT not in (it.get("flags") or [])


# ---------------------------------------------------------------- A. chain index

def chain_ratios(prev_prices: dict[str, int], items: list[dict],
                 slug_of: dict[str, str]) -> dict[str, list[float]]:
    """p_t / p_{t-1} of every item listed both times, grouped by category slug."""
    out: dict[str, list[float]] = {}
    for it in items:
        slug = slug_of.get(it.get("category", ""))
        old = prev_prices.get(it["id"])
        if not slug or not old or old <= 0 or not _usable(it):
            continue
        out.setdefault(slug, []).append(it["price"] / old)
    return out


@dataclass
class ChainRow:
    ts: str
    category: str
    matched: int
    ratio: float | None
    index: float | None

    def csv(self) -> str:
        r = "" if self.ratio is None else f"{self.ratio:.6f}"
        i = "" if self.index is None else f"{self.index:.4f}"
        return f"{self.ts},{self.category},{self.matched},{r},{i}"


def chain_step(ts: str, prev: dict | None, items: list[dict], slugs: list[str],
               slug_of: dict[str, str]) -> tuple[list[ChainRow], dict[str, float]]:
    """One period of the chain index for every current category.

    ``prev`` is the previous state ({"prices", "chain"}) or None on the first run.
    Returns the rows to append and the carried index values.
    """
    prev_chain = dict((prev or {}).get("chain") or {})
    ratios = chain_ratios((prev or {}).get("prices") or {}, items, slug_of) if prev else {}
    rows, values = [], dict(prev_chain)
    for slug in slugs:
        if slug not in prev_chain:
            values[slug] = BASE
            rows.append(ChainRow(ts, slug, 0, None, BASE))
            continue
        rs = ratios.get(slug, [])
        if len(rs) < MIN_MATCHED:
            rows.append(ChainRow(ts, slug, len(rs), None, None))
            continue
        med = statistics.median(rs)
        values[slug] = prev_chain[slug] * med
        rows.append(ChainRow(ts, slug, len(rs), med, values[slug]))
    return rows, values


# ---------------------------------------------------------------- B. unit prices

@dataclass
class Series:
    id: str
    label: str
    group: str
    unit: str
    stat: str  # "median" | "min"
    samples: list[float] = field(default_factory=list)

    def value(self) -> float | None:
        if not self.samples:
            return None
        v = min(self.samples) if self.stat == "min" else statistics.median(self.samples)
        return round(v, 2)


def series_slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def unit_series(items: list[dict]) -> dict[str, Series]:
    out: dict[str, Series] = {}

    def add(sid, label, group, unit, stat, v):
        s = out.get(sid) or out.setdefault(sid, Series(sid, label, group, unit, stat))
        s.samples.append(v)

    for it in items:
        if not _usable(it) or specs.is_bundle_price(it["name"]):
            continue
        group = unit_group(it.get("category", ""))
        name, grp, price = it["name"], it.get("group", ""), it["price"]
        if group == "dram":
            gen = specs.ddr_generation(name, grp)
            cap = specs.dram_capacity(name)
            if gen not in (4, 5) or not cap or specs.dram_form(grp, name) != "desktop":
                continue
            total, per, n = cap
            add(f"dram-ddr{gen}-gb", f"DDR{gen} 桌上型 每 GB", "dram", "NT$/GB", "median", price / total)
            if (per, n) == (16, 2):
                add(f"dram-ddr{gen}-16gx2", f"DDR{gen} 16G×2 套條", "dram", "NT$", "median", price)
        elif group == "ssd":
            iface = specs.ssd_interface(grp, name)
            gb = specs.storage_capacity_gb(name)
            if not iface or not gb:
                continue
            tag = "NVMe" if iface == "nvme" else "SATA"
            add(f"ssd-{iface}-gb", f"{tag} SSD 每 GB", "ssd", "NT$/GB", "median", price / gb)
            cls = specs.capacity_class(gb)
            if cls:
                add(f"ssd-{iface}-{cls.lower()}", f"{tag} SSD {cls}", "ssd", "NT$", "median", price)
        elif group == "hdd":
            gb = specs.storage_capacity_gb(name)
            if gb and gb >= 500:
                add("hdd-tb", "傳統硬碟 每 TB", "hdd", "NT$/TB", "median", price / (gb / 1000))
        elif group == "gpu":
            fam = specs.gpu_family(name, grp)
            if fam:
                add("gpu-" + series_slug(fam), fam, "gpu", "NT$", "median", price)
        elif group == "cpu":
            model = specs.cpu_model(name)
            if model:
                add("cpu-" + series_slug(model), model, "cpu", "NT$", "min", price)
    return out


# ---------------------------------------------------------------- I/O

def _fmt(v: float | None) -> str:
    if v is None:
        return ""
    return f"{v:.2f}".rstrip("0").rstrip(".")


def _append_csv(path: Path, header: list[str], lines: list[str]) -> None:
    """Append rows; rows already there for the same ts (a half-finished earlier run) are replaced."""
    old = path.read_text(encoding="utf-8").splitlines() if path.exists() else [",".join(header)]
    stamps = {l.split(",", 1)[0] for l in lines}
    keep = [l for l in old if l and l.split(",", 1)[0] not in stamps]
    _atomic_write(path, "\n".join(keep + lines) + "\n")


@dataclass
class Result:
    chain_rows: list[ChainRow]
    unit_lines: list[str]
    series_meta: dict
    state: dict
    processed: bool  # False when this fetch was already processed

    @property
    def changed(self) -> bool:
        return bool(self.chain_rows or self.unit_lines)


def compute(latest: dict, prev_state: dict | None) -> Result:
    ts = latest.get("fetched_at")
    items = latest.get("items") or []
    if not ts or not items:
        raise DataError("latest.json 沒有資料")
    if prev_state and prev_state.get("fetched_at") == ts:
        return Result([], [], {}, prev_state, False)

    cats = latest.get("categories") or []
    slug_of = {c["name"]: c["slug"] for c in cats}
    rows, chain_values = chain_step(ts, prev_state, items, [c["slug"] for c in cats], slug_of)

    series = unit_series(items)
    prev_unit = (prev_state or {}).get("unit") or {}
    unit_now = {sid: [s.value(), len(s.samples)] for sid, s in sorted(series.items())}
    lines = []
    for sid, (v, n) in unit_now.items():
        if prev_unit.get(sid) != [v, n]:
            lines.append(f"{ts},{sid},{_fmt(v)},{n}")
    for sid in sorted(set(prev_unit) - set(unit_now)):
        if prev_unit[sid][1]:  # tell the page the series has no data any more (once)
            lines.append(f"{ts},{sid},,0")
    unit_state = dict(unit_now)
    for sid in set(prev_unit) - set(unit_now):
        unit_state[sid] = [None, 0]

    meta = {sid: {"label": s.label, "group": s.group, "unit": s.unit, "stat": s.stat}
            for sid, s in sorted(series.items())}
    state = {
        "fetched_at": ts,
        "chain": {k: round(v, 6) for k, v in sorted(chain_values.items())},
        "unit": dict(sorted(unit_state.items())),
        "prices": {it["id"]: it["price"] for it in sorted(items, key=lambda x: x["id"])
                   if it.get("price")},
    }
    return Result(rows, lines, meta, state, True)


def run(data_dir: Path, dry_run: bool = False) -> Result:
    latest_path = data_dir / "latest.json"
    if not latest_path.exists():
        raise DataError(f"找不到 {latest_path}，請先執行 scraper.update")
    latest = json.loads(latest_path.read_text(encoding="utf-8"))
    out = data_dir / "index"
    state_path = out / "state.json"
    prev = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else None
    res = compute(latest, prev)
    if not res.processed:
        print(f"{latest.get('fetched_at')} 已算過，略過")
        return res

    have = [r for r in res.chain_rows if r.index is not None and r.ratio is not None]
    print(f"同款指數 {len(res.chain_rows)} 個分類（{len(have)} 個有足夠同款），單位化行情變動 {len(res.unit_lines)} 筆")
    for r in res.chain_rows:
        if r.ratio is not None:
            print(f"  {r.category}: {r.index:.2f}（同款 {r.matched}，中位比 {r.ratio:.4f}）")
    if dry_run:
        return res

    if res.chain_rows:
        _append_csv(out / "chain.csv", CHAIN_HEADER, [r.csv() for r in res.chain_rows])
    if res.unit_lines:
        _append_csv(out / "unit.csv", UNIT_HEADER, res.unit_lines)
    meta_path = out / "series.json"
    old_meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    merged = dict(sorted({**old_meta, **res.series_meta}.items()))
    if merged != old_meta:
        _atomic_write(meta_path, _dump_json(merged))
    # state.json last: a crash before this point redoes the period next run (rows are replaced)
    _atomic_write(state_path, json.dumps(res.state, ensure_ascii=False, separators=(",", ":")) + "\n")
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m scraper.market", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", default="data", type=Path)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    try:
        res = run(args.data_dir, args.dry_run)
    except DataError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    _gh_output(market_changed=str(res.processed and res.changed and not args.dry_run).lower())
    return 0


if __name__ == "__main__":
    sys.exit(main())
