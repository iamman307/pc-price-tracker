"""Market indices (PLAN §3.4).

Usage (after ``python -m scraper.update``):
    python -m scraper.market            # update data/index/
    python -m scraper.market --dry-run  # print, write nothing

A. Matched-model chain index, one per category. For every fetch, take the
   items that were listed both last time and this time (same id), compute
   p_t / p_{t-1}, take the GEOMETRIC MEAN, and multiply it onto the previous
   value (a chained Jevons index, the usual choice for the lowest level of a
   consumer price index). The first fetch a category is seen is 100. With fewer
   than 5 matched items the period has no value (the index carries over
   unchanged to the next period).

   Not the median: coolpc reprices a few items at a time, so in any one period
   most ratios are exactly 1 and a chained median can never leave 100, even when
   every item ends up 30% dearer (versions before 0.10.0 had that bug).

   A price flagged ``suspect`` is left out of its own period and compared again
   next time against the last good price: a typo that is corrected leaves no
   trace, a real jump that stays counts one fetch later.

   Alongside, each chain row counts what moved since the previous fetch:
   ``up``/``down`` = matched items that got dearer/cheaper (unchanged ones are
   not counted; suspect items are left out like above), ``added``/``removed`` =
   items listed for the first time / no longer listed. The very first fetch has
   no previous one, so these are empty there.

B. Unit prices for categories whose spec can be parsed:
   DRAM (desktop DDR5/DDR4, NT$/GB median, and the 16G×2 kit median),
   SSD (NVMe/SATA NT$/GB median, and the 1TB/2TB median), HDD (NT$/TB median),
   GPU (median per chip family, e.g. "RTX 4060 Ti 8G"),
   CPU (lowest price per model; boxed/tray/MPK listings count as one model).
   Suspect items are left out. Prices that need another purchase (任搭價, 限搭機 ...)
   are only used when a series has nothing else, and then ``kind`` says so: the
   product is on sale, so the series must not look delisted.
   ``idx`` is the same chained geometric mean as in A over the listings of the
   series. Use it for "how much did this change": the median also moves when a
   dearer or cheaper card is merely added or delisted.

C. Movers: every listed item whose price differs from 7 days ago.

Files under data/index/:
    chain.csv    ts,category,matched,ratio,index,up,down,added,removed
                 one row per category per fetch
    unit.csv     ts,series,value,n,kind,bundle_min,bundle_kind,idx
                 change-only (any column changed). kind: label when the value is a
                 bundle price; bundle_min/bundle_kind: cheapest bundle listing next
                 to normal ones (NT$ series only)
    series.json  {series: {label, group, unit, stat}}
    movers.json  {as_of, days, categories, items: [{id, name, category, kind, from, to, pct, at}]}
    state.json   last processed fetch: prices, chain values, unit values
Older files have fewer columns: read them by header, never by position.

Exit codes: 0 ok, 1 no data.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import statistics
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from scraper import specs
from scraper.match import bundle_label
from scraper.update import SUSPECT, _atomic_write, _dump_json, _gh_output

BASE = 100.0
MIN_MATCHED = 5
CHAIN_HEADER = ["ts", "category", "matched", "ratio", "index", "up", "down", "added", "removed"]
UNIT_HEADER = ["ts", "series", "value", "n", "kind", "bundle_min", "bundle_kind", "idx"]
MOVER_DAYS = 7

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


def geomean(ratios: list[float]) -> float:
    return math.exp(sum(map(math.log, ratios)) / len(ratios))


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
        ratio = geomean(rs)
        values[slug] = prev_chain[slug] * ratio
        rows.append(ChainRow(ts, slug, len(rs), ratio, values[slug], mv))
    return rows, values


# ---------------------------------------------------------------- B. unit prices

@dataclass
class Series:
    id: str
    label: str
    group: str
    unit: str
    stat: str  # "median" | "min"
    # (item id, value, bundle label or None) of every usable listing
    listings: list[tuple[str, float, str | None]] = field(default_factory=list)

    @property
    def used(self) -> list[tuple[str, float, str | None]]:
        """Normal listings; the bundle-priced ones only when there is nothing else."""
        return [x for x in self.listings if x[2] is None] or self.listings

    @property
    def samples(self) -> list[float]:
        return [v for _, v, _ in self.used]

    def value(self) -> float | None:
        if not self.listings:
            return None
        v = min(self.samples) if self.stat == "min" else statistics.median(self.samples)
        return round(v, 2)

    def kind(self) -> str:
        """"" or the label of the bundle price the value stands for."""
        used = self.used
        if not used or used[0][2] is None:
            return ""
        if self.stat == "min":
            return min(used, key=lambda x: x[1])[2]
        return Counter(x[2] for x in used).most_common(1)[0][0]

    def bundle_offer(self) -> tuple[float | None, str]:
        """Cheapest bundle listing next to normal ones: (price, label)."""
        offers = [x for x in self.listings if x[2] is not None]
        if self.unit != "NT$" or self.kind() or not offers:
            return None, ""
        _, price, label = min(offers, key=lambda x: x[1])
        return price, label


def series_slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def unit_series(items: list[dict]) -> dict[str, Series]:
    out: dict[str, Series] = {}

    def add(sid, label, group, unit, stat, v):
        s = out.get(sid) or out.setdefault(sid, Series(sid, label, group, unit, stat))
        s.listings.append((it["id"], v, bundle))

    for it in items:
        if not _usable(it):
            continue
        bundle = bundle_label(it["name"])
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

GONE = ["", "0", "", "", "", ""]  # the unit.csv cells of a series with no listing left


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

    # a suspect price is not a base to compare with: keep the last good one
    prev_prices = (prev_state or {}).get("prices") or {}
    prices = {it["id"]: (prev_prices.get(it["id"], it["price"]) if SUSPECT in (it.get("flags") or [])
                         else it["price"])
              for it in sorted(items, key=lambda x: x["id"]) if it.get("price")}

    price_now = {it["id"]: it["price"] for it in items}
    prev_unit = (prev_state or {}).get("unit") or {}
    prev_idx = (prev_state or {}).get("unit_idx") or {}
    unit_idx = dict(prev_idx)
    lines, unit_state = [], {}
    series = unit_series(items)
    for sid, s in sorted(series.items()):
        ratios = [price_now[iid] / prev_prices[iid] for iid, _, _ in s.listings if prev_prices.get(iid)]
        # a series starts at 100 when it is first seen, whatever its listings did before
        unit_idx[sid] = round(prev_idx[sid] * geomean(ratios), 6) if sid in prev_idx and ratios \
            else prev_idx.get(sid, BASE)
        offer, offer_kind = s.bundle_offer()
        cells = [_fmt(s.value()), str(len(s.samples)), s.kind(), _fmt(offer), offer_kind,
                 f"{unit_idx[sid]:.2f}"]
        unit_state[sid] = cells
        if prev_unit.get(sid) != cells:
            lines.append(",".join([ts, sid, *cells]))
    for sid in sorted(set(prev_unit) - set(series)):
        unit_state[sid] = GONE
        if prev_unit[sid] != GONE:  # tell the page the series has no data any more (once)
            lines.append(",".join([ts, sid, *GONE]))

    meta = {sid: {"label": s.label, "group": s.group, "unit": s.unit, "stat": s.stat}
            for sid, s in sorted(series.items())}
    state = {
        "fetched_at": ts,
        "chain": {k: round(v, 6) for k, v in sorted(chain_values.items())},
        "unit": dict(sorted(unit_state.items())),
        "unit_idx": dict(sorted(unit_idx.items())),
        "prices": prices,
    }
    return Result(rows, lines, meta, state, True)


# ---------------------------------------------------------------- C. movers

def read_prices(prices_dir: Path) -> dict[str, list[tuple[datetime, int]]]:
    """id -> [(time, price)], oldest first, from every prices/*.csv."""
    out: dict[str, list[tuple[datetime, int]]] = {}
    for path in sorted(prices_dir.glob("*.csv")):
        with path.open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                out.setdefault(r["id"], []).append((datetime.fromisoformat(r["ts"]), int(r["price"])))
    for rows in out.values():
        rows.sort(key=lambda x: x[0])
    return out


def movers(latest: dict, history: dict[str, list[tuple[datetime, int]]], days: int = MOVER_DAYS) -> dict:
    """Listed items whose price is not what it was ``days`` ago, largest drop first.

    Items first seen within the window are compared with their first price.
    """
    ts = latest["fetched_at"]
    start = datetime.fromisoformat(ts) - timedelta(days=days)
    cats = latest.get("categories") or []
    slug_of = {c["name"]: c["slug"] for c in cats}
    out = []
    for it in latest["items"]:
        rows = history.get(it["id"])
        if not rows or not _usable(it):
            continue
        before = [p for t, p in rows if t <= start]
        base = before[-1] if before else rows[0][1]
        if base == it["price"] or base <= 0:
            continue
        out.append({
            "id": it["id"], "name": it["name"], "category": slug_of.get(it["category"], ""),
            "kind": bundle_label(it["name"]) or "", "from": base, "to": it["price"],
            "pct": round(it["price"] / base - 1, 4), "at": rows[-1][0].isoformat(timespec="seconds"),
        })
    out.sort(key=lambda x: (x["pct"], x["id"]))
    return {"as_of": ts, "days": days,
            "categories": [{"name": c["name"], "slug": c["slug"], "count": c.get("count")} for c in cats],
            "items": out}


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
            print(f"  {r.category}: {r.index:.2f}（同款 {r.matched}，平均比 {r.ratio:.4f}）")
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
    merged = dict(sorted({**old_meta, **res.series_meta}.items()))
    if merged != old_meta:
        _atomic_write(meta_path, _dump_json(merged))
    _atomic_write(out / "movers.json", _dump_json(movers(latest, read_prices(data_dir / "prices"))))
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
