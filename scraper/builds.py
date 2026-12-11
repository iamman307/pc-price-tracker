"""Build quotes for ``config/builds.yml``.

Usage (after ``python -m scraper.update``):
    python -m scraper.builds            # write data/builds.json and data/builds_history.csv
    python -m scraper.builds --dry-run  # print, write nothing

For every part the cheapest item matching its rule is used. When nothing
matches, the part is reported as "原價屋已無此品項" together with the 3 items
of the same category whose names are closest to the part's ``label``.

A build with a missing part is *incomplete*: its ``total`` only adds up the
parts that were found, so ``diff``/``pct`` against the purchase price are left
``null`` (comparing a partial total with the full purchase price would look
like a price drop).

``builds_history.csv`` keeps one row per build per day (Asia/Taipei date):
``date,build,total,parts_found,parts_total,complete``. A later run on the same
day replaces that day's row, so the file always holds the day's last quote.
Rows written before the ``complete`` column existed get it filled in from
``parts_found == parts_total``.

Exit codes: 0 ok, 1 bad config or no data.
"""

from __future__ import annotations

import argparse
import csv
import difflib
import io
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from scraper.match import Rule, RuleError, nfkc
from scraper.update import _atomic_write, _dump_json, _gh_output, now_ts

ALTERNATIVES = 3
HISTORY_HEADER = ["date", "build", "total", "parts_found", "parts_total", "complete"]
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


class ConfigError(ValueError):
    pass


@dataclass
class Part:
    part: str
    label: str
    rule: Rule
    qty: int = 1


@dataclass
class Build:
    id: str
    name: str
    parts: list[Part]
    purchased: str | None = None
    purchase_total: int | None = None


def _need_str(d: dict, key: str, where: str) -> str:
    v = d.get(key)
    if not isinstance(v, str) or not v.strip():
        raise ConfigError(f"{where}: 缺少 {key}")
    return v.strip()


def load_builds(path: Path) -> list[Build]:
    if not path.exists():
        return []
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise ConfigError(f"{path}: YAML 格式錯誤：{e}") from e
    if doc is None:
        return []
    if not isinstance(doc, list):
        raise ConfigError(f"{path}: 最外層必須是清單")
    builds, ids = [], set()
    for n, b in enumerate(doc, 1):
        where = f"{path.name} 第 {n} 台"
        if not isinstance(b, dict):
            raise ConfigError(f"{where}: 必須是 mapping")
        bid = _need_str(b, "id", where)
        if not _ID_RE.match(bid):
            raise ConfigError(f"{where}: id 只能用小寫英數與 -")
        if bid in ids:
            raise ConfigError(f"{where}: id {bid} 重複")
        ids.add(bid)
        total = b.get("purchase_total")
        if total is not None and (isinstance(total, bool) or not isinstance(total, (int, float))
                                  or total <= 0):
            raise ConfigError(f"{where}: purchase_total 必須是正數")
        raw_parts = b.get("parts")
        if not isinstance(raw_parts, list) or not raw_parts:
            raise ConfigError(f"{where}: parts 不能是空的")
        parts = []
        for m, p in enumerate(raw_parts, 1):
            pw = f"{where} 第 {m} 個零件"
            try:
                rule = Rule.from_dict(p, pw)
            except RuleError as e:
                raise ConfigError(str(e)) from e
            qty = p.get("qty", 1)
            if isinstance(qty, bool) or not isinstance(qty, int) or qty < 1:
                raise ConfigError(f"{pw}: qty 必須是正整數")
            parts.append(Part(part=_need_str(p, "part", pw), label=_need_str(p, "label", pw),
                              rule=rule, qty=qty))
        builds.append(Build(id=bid, name=_need_str(b, "name", where), parts=parts,
                            purchased=str(b["purchased"]) if b.get("purchased") else None,
                            purchase_total=int(total) if total is not None else None))
    return builds


# -- quoting -----------------------------------------------------------------

def _brief(it: dict) -> dict:
    return {"id": it["id"], "name": it["name"], "category": it["category"], "price": it["price"]}


def _sim_key(s: str) -> str:
    return re.sub(r"\s+", " ", nfkc(s).lower()).strip()


def closest(label: str, rule: Rule, items: list[dict], n: int = ALTERNATIVES) -> list[dict]:
    """Items of the part's category whose names are most similar to ``label``."""
    pool = [i for i in items if rule.category is None or rule.category.search(nfkc(i["category"]))]
    target = _sim_key(label)
    tokens = set(re.findall(r"[a-z0-9]+|[^\x00-\x7f]", target))

    def score(it: dict) -> tuple:
        name = _sim_key(it["name"])
        overlap = len(tokens & set(re.findall(r"[a-z0-9]+|[^\x00-\x7f]", name)))
        return (overlap, difflib.SequenceMatcher(None, target, name).ratio(), -it["price"])

    return sorted(pool, key=score, reverse=True)[:n]


def quote(build: Build, items: list[dict]) -> dict:
    parts, total, found = [], 0, 0
    for p in build.parts:
        hits = p.rule.find(items)
        entry = {"part": p.part, "label": p.label, "qty": p.qty}
        if hits:
            best = hits[0]
            entry.update(found=True, item=_brief(best), subtotal=best["price"] * p.qty,
                         matches=len(hits))
            total += best["price"] * p.qty
            found += 1
        else:
            entry.update(found=False, item=None, subtotal=None,
                         alternatives=[_brief(i) for i in closest(p.label, p.rule, items)])
        parts.append(entry)
    complete = found == len(build.parts)
    out = {"id": build.id, "name": build.name, "purchased": build.purchased,
           "purchase_total": build.purchase_total, "total": total, "complete": complete,
           "parts_found": found, "parts_total": len(build.parts),
           "missing": [p["part"] for p in parts if not p["found"]], "diff": None, "pct": None,
           "parts": parts}
    # a partial total is not comparable with what the whole build cost
    if build.purchase_total and complete:
        out["diff"] = total - build.purchase_total
        out["pct"] = round(out["diff"] / build.purchase_total, 4)
    return out


def summary(q: dict) -> str:
    """One line for the CLI, e.g. 已找到 6/8 項，合計 $42,128（缺：顯示卡、電源，無法與當初比較）."""
    if not q["complete"]:
        tail = "，無法與當初比較" if q.get("purchase_total") else ""
        return (f"已找到 {q['parts_found']}/{q['parts_total']} 項，合計 ${q['total']:,}"
                f"（缺：{'、'.join(q['missing'])}{tail}）")
    if q["diff"] is None:
        return f"${q['total']:,}"
    return f"${q['total']:,}，比當初 {q['diff']:+,}（{q['pct']:+.1%}）"


# -- history -----------------------------------------------------------------

def _bool_str(v: bool) -> str:
    return "true" if v else "false"


def update_history(text: str, date: str, quotes: list[dict]) -> str:
    rows = []
    if text.strip():
        rows = [r for r in csv.DictReader(io.StringIO(text))]
    for r in rows:   # rows from before the `complete` column
        if r.get("complete") not in ("true", "false"):
            r["complete"] = _bool_str(r.get("parts_found") == r.get("parts_total"))
    keep = [r for r in rows if not (r["date"] == date and r["build"] in {q["id"] for q in quotes})]
    keep += [{"date": date, "build": q["id"], "total": str(q["total"]),
              "parts_found": str(q["parts_found"]), "parts_total": str(q["parts_total"]),
              "complete": _bool_str(q["parts_found"] == q["parts_total"])}
             for q in quotes]
    keep.sort(key=lambda r: (r["date"], r["build"]))
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=HISTORY_HEADER, lineterminator="\n", extrasaction="ignore")
    w.writeheader()
    w.writerows(keep)
    return buf.getvalue()


def run(data_dir: Path, builds_path: Path, now: str, dry_run: bool = False) -> tuple[list[dict], bool]:
    latest_path = data_dir / "latest.json"
    if not latest_path.exists():
        raise ConfigError(f"找不到 {latest_path}，請先執行 scraper.update")
    latest = json.loads(latest_path.read_text(encoding="utf-8"))
    builds = load_builds(builds_path)
    quotes = [quote(b, latest.get("items", [])) for b in builds]
    for q in quotes:
        print(f"{q['name']}：{summary(q)}")
    if dry_run or not builds:
        return quotes, False

    out_json = data_dir / "builds.json"
    doc = {"prices_at": latest.get("fetched_at"), "builds": quotes}
    new_json = _dump_json(doc)
    hist_path = data_dir / "builds_history.csv"
    old_hist = hist_path.read_text(encoding="utf-8") if hist_path.exists() else ""
    new_hist = update_history(old_hist, now[:10], quotes)

    changed = False
    if not out_json.exists() or out_json.read_text(encoding="utf-8") != new_json:
        _atomic_write(out_json, new_json)
        changed = True
    if new_hist != old_hist:
        _atomic_write(hist_path, new_hist)
        changed = True
    return quotes, changed


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m scraper.builds", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", default="data", type=Path)
    ap.add_argument("--builds", default="config/builds.yml", type=Path)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--now", help="override timestamp (ISO8601 +08:00), for tests")
    args = ap.parse_args(argv)
    try:
        _, changed = run(args.data_dir, args.builds, args.now or now_ts(), args.dry_run)
    except ConfigError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    _gh_output(builds_changed=str(changed).lower())
    return 0


if __name__ == "__main__":
    sys.exit(main())
