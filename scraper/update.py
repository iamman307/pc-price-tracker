"""Fetch coolpc once, diff against ``data/latest.json`` and write the change-log.

Usage:
    python -m scraper.update                     # one request to coolpc, write data/
    python -m scraper.update --from-file PATH    # use a saved page instead (raw Big5 bytes)
    python -m scraper.update --dry-run ...       # compute and print, write nothing

Files written under ``--data-dir`` (default ``data``):

- ``latest.json``      full latest state, read by the site
- ``items.json``       catalogue ``{id: {name, category, first_seen, last_seen, active}}``
- ``categories.json``  category name -> stable ASCII slug
- ``prices/<slug>.csv`` ``ts,id,price``; one row per price change or first appearance
- ``renames.json``     possible renames (delisted + new item, same category,
                       similar name); recorded only, never merged

Safety: if the item count or category count drops more than 20% versus the
previous run, nothing is written and the exit code is 2. A single item whose
price moves more than 60% in one run gets the ``suspect`` flag.

A run that finds nothing new (no price rows, no listing / flag / name change)
writes nothing, so the workflow has nothing to commit.

Exit codes: 0 ok, 1 fetch/parse error, 2 safety guard tripped.
"""

from __future__ import annotations

import argparse
import csv
import difflib
import hashlib
import json
import os
import re
import sys
import tempfile
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from scraper.sources import coolpc

TZ = timezone(timedelta(hours=8))
DROP_LIMIT = 0.20          # >20% fewer items or categories -> refuse to write
SUSPECT_LIMIT = 0.60       # >60% single-item move -> flags += "suspect"
RENAME_SIMILARITY = 0.90   # normalized-name similarity for rename candidates
RENAME_MAX_PAIRS = 2000    # per category; above this rename detection is skipped (O(gone x came))
SUSPECT = "suspect"
CSV_HEADER = ["ts", "id", "price"]


class GuardError(Exception):
    """The new page looks broken; data/ must not be touched."""


# -- helpers -----------------------------------------------------------------

def now_ts() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def make_slug(name: str, used: set[str]) -> str:
    """Stable ASCII slug for a category name.

    Uses the ASCII words of the name ("處理器 CPU" -> "cpu"); if there are none
    or the slug is taken, a short hash of the full name is appended. Slugs are
    persisted in categories.json and never recomputed for a known name.
    """
    norm = unicodedata.normalize("NFKC", name).lower()
    base = re.sub(r"[^a-z0-9]+", "-", norm).strip("-")
    if base and base not in used:
        return base
    digest = hashlib.sha1(name.encode("utf-8")).hexdigest()
    slug = f"{base or 'cat'}-{digest[:6]}"
    n = 2
    while slug in used:
        slug = f"{base or 'cat'}-{digest[:6]}-{n}"
        n += 1
    return slug


def name_similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, coolpc.id_key(a), coolpc.id_key(b)).ratio()


def pct_change(old: int, new: int) -> float:
    return abs(new - old) / old if old else float("inf")


# -- state -------------------------------------------------------------------

@dataclass
class State:
    latest: dict | None = None
    items: dict = field(default_factory=dict)
    categories: dict = field(default_factory=dict)
    renames: list = field(default_factory=list)


def _read_json(path: Path, default):
    if not path.exists():
        return default
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def load_state(data_dir: Path) -> State:
    return State(
        latest=_read_json(data_dir / "latest.json", None),
        items=_read_json(data_dir / "items.json", {}),
        categories=_read_json(data_dir / "categories.json", {}),
        renames=_read_json(data_dir / "renames.json", []),
    )


# -- guard -------------------------------------------------------------------

def check_guard(prev_latest: dict | None, result: coolpc.ParseResult) -> None:
    if not result.items:
        raise GuardError("解析不到任何品項")
    if not prev_latest:
        return
    prev_items = len(prev_latest.get("items", []))
    prev_cats = len(prev_latest.get("categories", []))
    cur_items, cur_cats = len(result.items), len(result.categories)
    problems = []
    if prev_items and cur_items < prev_items * (1 - DROP_LIMIT):
        problems.append(f"品項數 {prev_items} → {cur_items}（-{1 - cur_items / prev_items:.0%}）")
    if prev_cats and cur_cats < prev_cats * (1 - DROP_LIMIT):
        problems.append(f"分類數 {prev_cats} → {cur_cats}（-{1 - cur_cats / prev_cats:.0%}）")
    if problems:
        raise GuardError("比上次掉超過 20%：" + "；".join(problems))
    # Same item count but most ids replaced: the id_key rule or coolpc's naming
    # changed. Writing it would end every history and start a new one.
    prev_ids = {i["id"] for i in prev_latest.get("items", [])}
    if prev_ids:
        cur_ids = {i.id for i in result.items}
        gone = len(prev_ids - cur_ids)
        if gone > len(prev_ids) * DROP_LIMIT:
            raise GuardError(f"id 大量變動，疑似命名規則改變或頁面改版：上次在架的 {len(prev_ids)} 個 id 中"
                             f"有 {gone} 個（{gone / len(prev_ids):.0%}）這次不見了")


# -- diff --------------------------------------------------------------------

@dataclass
class Update:
    ts: str
    latest: dict
    items: dict
    categories: dict
    renames: list
    price_rows: dict[str, list[list]]          # slug -> rows
    new_items: list[str] = field(default_factory=list)
    delisted: list[str] = field(default_factory=list)
    suspects: list[str] = field(default_factory=list)
    new_renames: list[dict] = field(default_factory=list)
    state_changed: bool = False

    @property
    def price_changes(self) -> int:
        return sum(len(r) for r in self.price_rows.values())

    @property
    def changed(self) -> bool:
        return bool(self.price_changes or self.state_changed or self.new_renames
                    or self.delisted)


def _strip_volatile(latest: dict | None) -> object:
    if not latest:
        return None
    return {k: v for k, v in latest.items() if k != "fetched_at"}


def build_update(state: State, result: coolpc.ParseResult, ts: str) -> Update:
    """Pure function: previous state + new parse -> everything to write."""
    check_guard(state.latest, result)

    categories = dict(state.categories)
    used = set(categories.values())
    for c in result.categories:
        if c.name not in categories:
            categories[c.name] = make_slug(c.name, used)
            used.add(categories[c.name])

    prev_items = {i["id"]: i for i in (state.latest or {}).get("items", [])}
    price_rows: dict[str, list[list]] = {}
    latest_items: list[dict] = []
    upd = Update(ts=ts, latest={}, items={}, categories=categories,
                 renames=list(state.renames), price_rows=price_rows)

    for it in result.items:
        prev = prev_items.get(it.id)
        same_cat = prev is not None and prev["category"] == it.category
        flags = [f for f in it.flags if f != SUSPECT]
        changed_at = prev.get("changed_at") if same_cat else None
        our_prev = prev.get("our_prev_price") if same_cat else None

        if not same_cat or prev["price"] != it.price:
            # first appearance (or moved to another category) or a price change
            price_rows.setdefault(categories[it.category], []).append([ts, it.id, it.price])
            if same_cat:
                our_prev = prev["price"]
                if pct_change(prev["price"], it.price) > SUSPECT_LIMIT:
                    flags.append(SUSPECT)
                    upd.suspects.append(it.id)
            else:
                upd.new_items.append(it.id)
            changed_at = ts

        latest_items.append({
            "id": it.id,
            "name": it.name,
            "category": it.category,
            "group": it.group,
            "price": it.price,
            # the site's own ↗/↘ previous price if shown, else the price before
            # the last change we recorded
            "prev_price": it.prev_price if it.prev_price is not None else our_prev,
            "our_prev_price": our_prev,
            "changed_at": changed_at,
            "flags": flags,
        })

    upd.latest = {
        "fetched_at": ts,
        "categories": [
            {"name": c.name, "slug": categories[c.name], "count": c.item_count}
            for c in result.categories
        ],
        "items": latest_items,
    }

    # catalogue
    items = {k: dict(v) for k, v in state.items.items()}
    current = {it.id: it for it in result.items}
    for it in result.items:
        rec = items.get(it.id)
        if rec is None:
            rec = items[it.id] = {"first_seen": ts}
        rec.update(name=it.name, category=it.category, last_seen=ts, active=True)
    for item_id, rec in items.items():
        if item_id not in current and rec.get("active"):
            rec["active"] = False
            upd.delisted.append(item_id)
    upd.items = {k: _ordered(items[k]) for k in sorted(items)}

    upd.new_renames = detect_renames(prev_items, latest_items, ts)
    known = {(r["old_id"], r["new_id"]) for r in upd.renames}
    for r in upd.new_renames:
        if (r["old_id"], r["new_id"]) not in known:
            upd.renames.append(r)
            known.add((r["old_id"], r["new_id"]))

    upd.state_changed = _strip_volatile(state.latest) != _strip_volatile(upd.latest)
    return upd


def _ordered(rec: dict) -> dict:
    return {k: rec.get(k) for k in ("name", "category", "first_seen", "last_seen", "active")}


def detect_renames(prev_items: dict[str, dict], cur_items: list[dict], ts: str) -> list[dict]:
    """Pair listings that left a category with listings that arrived in it.

    Works on (id, category) pairs rather than ids, so it also catches the
    known PR1 limitation: when the first of several same-name listings in
    different categories is delisted, the next one inherits the plain id and
    loses its qualified id. That shows up here as its old id leaving its
    category and the inherited id arriving in it (reason ``id_reassigned``).
    """
    prev_pairs = {(i["id"], i["category"]): i for i in prev_items.values()}
    cur_pairs = {(i["id"], i["category"]): i for i in cur_items}
    gone = [v for k, v in prev_pairs.items() if k not in cur_pairs]
    came = [v for k, v in cur_pairs.items() if k not in prev_pairs]
    if not prev_items or not gone or not came:
        return []

    by_cat: dict[str, list[dict]] = {}
    for c in came:
        by_cat.setdefault(c["category"], []).append(c)

    gone_by_cat: dict[str, list[dict]] = {}
    for g in gone:
        gone_by_cat.setdefault(g["category"], []).append(g)

    candidates = []
    for cat, gs in gone_by_cat.items():
        cs = by_cat.get(cat, [])
        if len(gs) * len(cs) > RENAME_MAX_PAIRS:
            print(f"WARNING: {cat} 有 {len(gs)} 筆下架 × {len(cs)} 筆新上架，超過 {RENAME_MAX_PAIRS} 組，"
                  "略過改名偵測", file=sys.stderr)
            continue
        new_keys = [(c, coolpc.id_key(c["name"])) for c in cs]
        for g in gs:
            sm = difflib.SequenceMatcher(None)
            sm.set_seq2(coolpc.id_key(g["name"]))  # seq2 is the cached side
            for c, key in new_keys:
                sm.set_seq1(key)
                # cheap upper bounds first; ratio() only for plausible pairs
                if sm.real_quick_ratio() < RENAME_SIMILARITY or sm.quick_ratio() < RENAME_SIMILARITY:
                    continue
                sim = sm.ratio()
                if sim >= RENAME_SIMILARITY:
                    candidates.append((sim, g, c))
    candidates.sort(key=lambda t: -t[0])

    out, used_old, used_new = [], set(), set()
    for sim, g, c in candidates:
        if g["id"] in used_old or c["id"] in used_new:
            continue
        used_old.add(g["id"])
        used_new.add(c["id"])
        reassigned = c["id"] in prev_items and prev_items[c["id"]]["category"] != c["category"]
        out.append({
            "detected_at": ts,
            "category": g["category"],
            "old_id": g["id"],
            "old_name": g["name"],
            "old_price": g["price"],
            "new_id": c["id"],
            "new_name": c["name"],
            "new_price": c["price"],
            "similarity": round(sim, 3),
            "reason": "id_reassigned" if reassigned else "similar_name",
        })
    return out


# -- writing -----------------------------------------------------------------

def _dump_json(obj) -> str:
    """Pretty enough for small diffs: one array element / dict entry per line."""
    if isinstance(obj, list):
        if not obj:
            return "[]\n"
        return "[\n" + ",\n".join(json.dumps(x, ensure_ascii=False) for x in obj) + "\n]\n"
    if isinstance(obj, dict):
        if not obj:
            return "{}\n"
        parts = []
        for k, v in obj.items():
            if isinstance(v, list) and v and isinstance(v[0], dict):
                inner = ",\n".join(" " + json.dumps(x, ensure_ascii=False) for x in v)
                parts.append(f"{json.dumps(k, ensure_ascii=False)}: [\n{inner}\n]")
            else:
                parts.append(f"{json.dumps(k, ensure_ascii=False)}: "
                             f"{json.dumps(v, ensure_ascii=False)}")
        return "{\n" + ",\n".join(parts) + "\n}\n"
    return json.dumps(obj, ensure_ascii=False) + "\n"


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def write_update(data_dir: Path, upd: Update) -> None:
    for slug, rows in upd.price_rows.items():
        path = data_dir / "prices" / f"{slug}.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        new = not path.exists()
        with path.open("a", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            if new:
                w.writerow(CSV_HEADER)
            w.writerows(rows)
    _atomic_write(data_dir / "categories.json", _dump_json(upd.categories))
    _atomic_write(data_dir / "items.json", _dump_json(upd.items))
    _atomic_write(data_dir / "renames.json", _dump_json(upd.renames))
    # latest.json last: the site reads it, so it should never point at rows
    # that are not written yet
    _atomic_write(data_dir / "latest.json", _dump_json(upd.latest))


def summarize(upd: Update) -> str:
    return (f"{upd.ts} 品項 {len(upd.latest['items'])}，分類 {len(upd.latest['categories'])}；"
            f"價格列 {upd.price_changes}（新上架 {len(upd.new_items)}），"
            f"下架 {len(upd.delisted)}，suspect {len(upd.suspects)}，"
            f"可能改名 {len(upd.new_renames)}")


def _gh_output(**kv) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as f:
        for k, v in kv.items():
            f.write(f"{k}={v}\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m scraper.update", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from-file", metavar="PATH", help="use a saved evaluate.php instead of fetching")
    ap.add_argument("--data-dir", default="data", type=Path)
    ap.add_argument("--dry-run", action="store_true", help="print what would change, write nothing")
    ap.add_argument("--now", help="override timestamp (ISO8601), for tests")
    args = ap.parse_args(argv)

    try:
        if args.from_file:
            raw = Path(args.from_file).read_bytes()
        else:
            from scraper.fetch import fetch_raw
            raw = fetch_raw()
        result = coolpc.parse_bytes(raw)
    except Exception as e:  # noqa: BLE001 - report anything as a broken run
        print(f"ERROR: 抓取或解析失敗：{e!r}", file=sys.stderr)
        return 1

    state = load_state(args.data_dir)
    try:
        upd = build_update(state, result, args.now or now_ts())
    except GuardError as e:
        print(f"ERROR: 防呆觸發，未寫入任何檔案：{e}", file=sys.stderr)
        return 2

    print(summarize(upd))
    _gh_output(changed=str(upd.changed and not args.dry_run).lower(),
               price_changes=upd.price_changes, fetched_at=upd.ts)
    if args.dry_run:
        print("（--dry-run：未寫入）")
    elif upd.changed:
        write_update(args.data_dir, upd)
    else:
        print("沒有變動，未寫入")
    return 0


if __name__ == "__main__":
    sys.exit(main())
