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

   Alongside, each chain row counts what moved since the previous fetch:
   ``up``/``down`` = matched items that got dearer/cheaper (unchanged ones are
   not counted; suspect items are left out like above), ``added``/``removed`` =
   items listed for the first time / no longer listed. The very first fetch has
   no previous one, so these are empty there.

Files under data/index/:
    chain.csv    ts,category,matched,ratio,index,up,down,added,removed
                 one row per category per fetch; rows written before v0.9.0 have
                 only the first five columns (read by header, never by position)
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
CHAIN_HEADER = ["ts", "category", "matched", "ratio", "index", "up", "down", "added", "removed"]
UNIT_HEADER = ["ts", "series", "value", "n"]

# which coolpc category feeds which unit group (matched on the category name)
UNIT_CATEGORIES = {
    "dram": (re.compile(r"記憶體|RAM", re.I), None),
    "ssd": (re.compile(r"固態硬碟|SSD", re.I), None),
    # only the internal-HDD category ("2.5/3.5 傳統內接硬碟HDD"); "USB週邊｜硬碟座｜讀卡機"
    # sells enclosures whose names say "支援20TB", which would read as a 20TB disk
    "hdd": (re.compile(r"內接硬碟|HDD", re.I),
            re.compile(r"硬碟座|讀卡機|USB|外接|固態|SSD|隨身|NAS", re.I)),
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
class Moves:
    """What moved in one category since the previous fetch."""
    up: int = 0
    down: int = 0
    added: int = 0
    removed: int = 0


def chain_moves(prev_prices: dict[str, int], items: list[dict], slug_of: dict[str, str],
                prev_slug_of_id: dict[str, str] | None = None) -> dict[str, Moves]:
    """Per category slug: matched items up/down (same set as ``chain_ratios``), new and delisted items.

    ``prev_slug_of_id`` maps the ids of the previous fetch to their category slug;
    delisted items are only counted when their category is known there.
    """
    out: dict[str, Moves] = {}
    seen = set()
    for it in items:
        seen.add(it["id"])
        slug = slug_of.get(it.get("category", ""))
        if not slug:
            continue
        old = prev_prices.get(it["id"])
        if not old:
            if it.get("price") and it["price"] > 0:
                out.setdefault(slug, Moves()).added += 1
            continue
        if old <= 0 or not _usable(it) or it["price"] == old:
            continue
        m = out.setdefault(slug, Moves())
        if it["price"] > old:
            m.up += 1
        else:
            m.down += 1
    for iid in prev_prices:
        if iid in seen:
            continue
        slug = (prev_slug_of_id or {}).get(iid)
        if slug:
            out.setdefault(slug, Moves()).removed += 1
    return out


@dataclass
class ChainRow:
    ts: str
    category: str
    matched: int
    ratio: float | None
    index: float | None
    moves: Moves | None = None  # None on the very first fetch (nothing to compare with)

    def csv(self) -> str:
        r = "" if self.ratio is None else f"{self.ratio:.6f}"
        i = "" if self.index is None else f"{self.index:.4f}"
        m = self.moves
        mv = ",,," if m is None else f"{m.up},{m.down},{m.added},{m.removed}"
        return f"{self.ts},{self.category},{self.matched},{r},{i},{mv}"


def chain_step(ts: str, prev: dict | None, items: list[dict], slugs: list[str],
               slug_of: dict[str, str], prev_slug_of_id: dict[str, str] | None = None,
               ) -> tuple[list[ChainRow], dict[str, float]]:
    """One period of the chain index for every current category.

    ``prev`` is the previous state ({"prices", "chain"}) or None on the first run.
    ``prev_slug_of_id`` (id -> category slug of the previous fetch) is only used
    to file delisted items under their category.
    Returns the rows to append and the carried index values.
    """
    prev_chain = dict((prev or {}).get("chain") or {})
    prev_prices = (prev or {}).get("prices") or {}
    ratios = chain_ratios(prev_prices, items, slug_of) if prev else {}
    moves = chain_moves(prev_prices, items, slug_of, prev_slug_of_id) if prev else None
    rows, values = [], dict(prev_chain)
    for slug in slugs:
        mv = None if moves is None else moves.get(slug, Moves())
        if slug not in prev_chain:
            values[slug] = BASE
            rows.append(ChainRow(ts, slug, 0, None, BASE, mv))
            continue
        rs = ratios.get(slug, [])
        if len(rs) < MIN_MATCHED:
            rows.append(ChainRow(ts, slug, len(rs), None, None, mv))
            continue
        med = statistics.median(rs)
        values[slug] = prev_chain[slug] * med
        rows.append(ChainRow(ts, slug, len(rs), med, values[slug], mv))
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
    """Append rows; rows already there for the same ts (a half-finished earlier run) are replaced.

    A file written with an older, shorter header (the new header only adds columns
    at the end) gets the new header line; its old rows are kept as they are, so
    their new columns read as empty.
    """
    old = path.read_text(encoding="utf-8").splitlines() if path.exists() else [",".join(header)]
    want = ",".join(header)
    if not old or not old[0]:
        old = [want] + old[1:]
    elif old[0] != want:
        have = old[0].split(",")
        if header[:len(have)] != have:
            raise DataError(f"{path.name} 的表頭 {old[0]!r} 與預期 {want!r} 不相容")
        old = [want] + old[1:]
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


def compute(latest: dict, prev_state: dict | None, catalog: dict | None = None,
            category_slugs: dict[str, str] | None = None) -> Result:
    """``catalog`` is ``data/items.json`` (id -> {category, ...}) and ``category_slugs`` is
    ``data/categories.json`` (name -> slug); together they file delisted items under
    their category. Without ``catalog`` delisted items are not counted."""
    ts = latest.get("fetched_at")
    items = latest.get("items") or []
    if not ts or not items:
        raise DataError("latest.json 沒有資料")
    if prev_state and prev_state.get("fetched_at") == ts:
        return Result([], [], {}, prev_state, False)

    cats = latest.get("categories") or []
    slug_of = {c["name"]: c["slug"] for c in cats}
    all_slugs = {**(category_slugs or {}), **slug_of}
    prev_slug_of_id = {iid: all_slugs.get(v.get("category", "")) for iid, v in (catalog or {}).items()
                       if isinstance(v, dict) and all_slugs.get(v.get("category", ""))}
    rows, chain_values = chain_step(ts, prev_state, items, [c["slug"] for c in cats], slug_of,
                                    prev_slug_of_id)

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


# GPU series written before v0.9.0 for listings without VRAM ("gpu-rtx-5060").
# Those listings now join the chip's only VRAM size ("gpu-rtx-5060-8g") or are
# left out (chips with several sizes), so these ids get no new data.
_GPU_NO_VRAM_RE = re.compile(r"^gpu-(?!.*-\d+g$)")


def retire_series(meta: dict) -> dict:
    """Mark series that can no longer get data as ``retired`` (the page hides them;
    their history stays in unit.csv)."""
    for sid, m in meta.items():
        if _GPU_NO_VRAM_RE.match(sid) and not m.get("retired"):
            meta[sid] = {**m, "retired": True}
    return meta


def run(data_dir: Path, dry_run: bool = False) -> Result:
    latest_path = data_dir / "latest.json"
    if not latest_path.exists():
        raise DataError(f"找不到 {latest_path}，請先執行 scraper.update")
    latest = json.loads(latest_path.read_text(encoding="utf-8"))
    catalog, category_slugs = (
        json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
        for p in (data_dir / "items.json", data_dir / "categories.json"))
    out = data_dir / "index"
    state_path = out / "state.json"
    prev = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else None
    res = compute(latest, prev, catalog, category_slugs)
    if not res.processed:
        print(f"{latest.get('fetched_at')} 已算過，略過")
        return res

    have = [r for r in res.chain_rows if r.index is not None and r.ratio is not None]
    print(f"同款指數 {len(res.chain_rows)} 個分類（{len(have)} 個有足夠同款），單位化行情變動 {len(res.unit_lines)} 筆")
    for r in res.chain_rows:
        if r.ratio is not None:
            print(f"  {r.category}: {r.index:.2f}（同款 {r.matched}，中位比 {r.ratio:.4f}）")
    mv = [r.moves for r in res.chain_rows if r.moves is not None]
    if mv:
        up, down = sum(m.up for m in mv), sum(m.down for m in mv)
        print(f"本次調價 {up + down} 件（漲 {up}、跌 {down}），新增 {sum(m.added for m in mv)}、"
              f"下架 {sum(m.removed for m in mv)}")
    if dry_run:
        return res

    if res.chain_rows:
        _append_csv(out / "chain.csv", CHAIN_HEADER, [r.csv() for r in res.chain_rows])
    if res.unit_lines:
        _append_csv(out / "unit.csv", UNIT_HEADER, res.unit_lines)
    meta_path = out / "series.json"
    old_meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    merged = retire_series(dict(sorted({**old_meta, **res.series_meta}.items())))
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
