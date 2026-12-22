"""Build quotes for ``config/builds.yml``.

Usage (after ``python -m scraper.update``):
    python -m scraper.builds            # write data/builds.json and data/builds_history.csv
    python -m scraper.builds --dry-run  # print, write nothing

For every part the cheapest item matching its rule is used. Bundle prices
(任搭價, 限搭機 ...) count: a build is bought together, which is what they ask for
(``include_bundle: false`` on a part turns that off).

When nothing matches, the part's optional ``fallback`` rule is tried; what it
finds is counted as a *substitute* and marked as such. When that finds nothing
either, the part is reported as "原價屋已無此品項" with its last known price and the
3 items of the same category that are closest to the part's ``label``.

``purchase_price`` of a part is what it cost when the build was bought; when only
the sum of two parts is known, both carry the sum and ``purchase_with`` names the
other one. If every part has one, they must add up to ``purchase_total``.

A build with a missing part is *incomplete*: its ``total`` only adds up the
parts that were found, so ``diff``/``pct`` against the purchase price are left
``null`` (comparing a partial total with the full purchase price would look
like a price drop).

``builds_history.csv`` keeps one row per build per day (Asia/Taipei date):
``date,build,total,parts_found,parts_total,complete,substitutes``. A later run
on the same day replaces that day's row, so the file always holds the day's
last quote. Missing columns of older rows are filled in.

Exit codes: 0 ok, 1 bad config or no data.
"""

from __future__ import annotations

import argparse
import csv
import difflib
import io
import json
import math
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from scraper.match import Rule, RuleError, bundle_label, nfkc
from scraper.update import _atomic_write, _dump_json, _gh_output, now_ts

ALTERNATIVES = 3
HISTORY_HEADER = ["date", "build", "total", "parts_found", "parts_total", "complete", "substitutes"]
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


class ConfigError(ValueError):
    pass


@dataclass
class Fallback:
    label: str
    rule: Rule


@dataclass
class Part:
    part: str
    label: str
    rule: Rule
    qty: int = 1
    fallback: Fallback | None = None
    purchase_price: int | None = None  # for all pieces of this part
    purchase_with: str | None = None   # the price is the sum with this other part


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


def _price(d: dict, key: str, where: str) -> int | None:
    v = d.get(key)
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0:
        raise ConfigError(f"{where}: {key} 必須是正數")
    return int(v)


def _check_purchase(b: Build, where: str) -> None:
    """Prices of parts bought together point at each other, and all prices add up to the total."""
    by_name = {p.part: p for p in b.parts}
    for p in b.parts:
        if p.purchase_with is None:
            continue
        other = by_name.get(p.purchase_with)
        if other is None or other is p or other.purchase_with != p.part or not p.purchase_price \
                or other.purchase_price != p.purchase_price:
            raise ConfigError(f"{where}: {p.part} 的 purchase_with 要寫另一個零件，兩邊互相指到，purchase_price 都填合計")
    if b.purchase_total is None or any(p.purchase_price is None for p in b.parts):
        return
    paid = {frozenset((p.part, p.purchase_with or p.part)): p.purchase_price for p in b.parts}
    if sum(paid.values()) != b.purchase_total:
        raise ConfigError(f"{where}: 各零件的 purchase_price 加起來是 {sum(paid.values()):,}，"
                          f"跟 purchase_total {b.purchase_total:,} 不一樣")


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
        total = _price(b, "purchase_total", where)
        raw_parts = b.get("parts")
        if not isinstance(raw_parts, list) or not raw_parts:
            raise ConfigError(f"{where}: parts 不能是空的")
        parts = []
        for m, p in enumerate(raw_parts, 1):
            pw = f"{where} 第 {m} 個零件"
            try:
                rule = Rule.from_dict(p, pw, bundle_default=True)
                fallback = None
                if p.get("fallback") is not None:
                    fw = f"{pw} 的 fallback"
                    fallback = Fallback(rule=Rule.from_dict(p["fallback"], fw, bundle_default=True),
                                        label=_need_str(p["fallback"], "label", fw))
            except RuleError as e:
                raise ConfigError(str(e)) from e
            qty = p.get("qty", 1)
            if isinstance(qty, bool) or not isinstance(qty, int) or qty < 1:
                raise ConfigError(f"{pw}: qty 必須是正整數")
            parts.append(Part(part=_need_str(p, "part", pw), label=_need_str(p, "label", pw),
                              rule=rule, qty=qty, fallback=fallback,
                              purchase_price=_price(p, "purchase_price", pw),
                              purchase_with=str(p["purchase_with"]) if p.get("purchase_with") else None))
        build = Build(id=bid, name=_need_str(b, "name", where), parts=parts,
                      purchased=str(b["purchased"]) if b.get("purchased") else None, purchase_total=total)
        _check_purchase(build, where)
        builds.append(build)
    return builds


# -- quoting -----------------------------------------------------------------

def _brief(it: dict) -> dict:
    out = {"id": it["id"], "name": it["name"], "category": it["category"], "price": it["price"],
           "kind": bundle_label(it["name"]) or ""}
    if it.get("our_prev_price"):  # the last change we saw ourselves
        out.update(prev=it["our_prev_price"], at=it.get("changed_at"))
    return out


# the labels are written with English brand names, coolpc mostly uses Chinese ones
_BRANDS = [("asus", "華碩"), ("msi", "微星"), ("gigabyte", "技嘉"), ("kingston", "金士頓"), ("crucial", "美光"),
           ("corsair", "海盜船"), ("silverstone", "銀欣"), ("seasonic", "海韻"), ("thermalright", "利民"),
           ("samsung", "三星"), ("seagate", "希捷"), ("adata", "威剛")]


def _tokens(s: str) -> set[str]:
    """Words, numbers and CJK characters; "Ryzen 5 9600X" and "R5 9600X" give the same."""
    s = nfkc(s).lower()
    for en, zh in _BRANDS:
        s = s.replace(en, zh)
    s = re.sub(r"ryzen\s*([3579])(?!\d)", r"r\1", s)
    return set(re.findall(r"[a-z]+|\d+(?:\.\d+)?|[^\x00-\x7f]", s))


def closest(label: str, rule: Rule, items: list[dict], n: int = ALTERNATIVES,
            ref_price: int | None = None) -> list[dict]:
    """Items of the part's category most like ``label``; ties go to the price nearest ``ref_price``."""
    pool = [i for i in items if rule.category is None or rule.category.search(nfkc(i["category"]))]
    want = _tokens(label)
    target = nfkc(label).lower()

    def score(it: dict) -> tuple:
        near = -abs(math.log(it["price"] / ref_price)) if ref_price else 0
        similar = difflib.SequenceMatcher(None, target, nfkc(it["name"]).lower()).ratio()
        return (len(want & _tokens(it["name"])), near, similar, -it["price"])

    return sorted(pool, key=score, reverse=True)[:n]


def quote(build: Build, items: list[dict], prev: dict | None = None, prev_at: str | None = None) -> dict:
    """``prev`` is this build in the previous builds.json: it supplies the last known
    price of a part that is no longer listed."""
    was = {p["part"]: p for p in (prev or {}).get("parts", [])}
    parts, total, found, subs = [], 0, 0, 0
    for p in build.parts:
        hits = p.rule.find(items)
        entry = {"part": p.part, "label": p.label, "qty": p.qty, "found": bool(hits), "substitute": False,
                 "item": None, "subtotal": None}
        if p.purchase_price is not None:
            entry["purchase_price"] = p.purchase_price
            if p.purchase_with:
                entry["purchase_with"] = p.purchase_with
        if not hits:
            old = was.get(p.part) or {}
            if old.get("found") and not old.get("substitute"):
                entry["last"] = {"name": old["item"]["name"], "price": old["item"]["price"], "at": prev_at}
            elif old.get("last"):
                entry["last"] = old["last"]
            if p.fallback:
                hits = p.fallback.rule.find(items)
                if hits:
                    subs += 1
                    entry.update(found=True, substitute=True, substitute_label=p.fallback.label)
        if hits:
            best = hits[0]
            entry.update(item=_brief(best), subtotal=best["price"] * p.qty, matches=len(hits))
            total += best["price"] * p.qty
            found += 1
        else:
            ref = entry.get("last", {}).get("price")
            entry["alternatives"] = [_brief(i) for i in closest(p.label, p.rule, items, ref_price=ref)]
        parts.append(entry)
    complete = found == len(build.parts)
    out = {"id": build.id, "name": build.name, "purchased": build.purchased,
           "purchase_total": build.purchase_total, "total": total, "complete": complete,
           "parts_found": found, "parts_total": len(build.parts), "substitutes": subs,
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
    subs = [p["part"] for p in q["parts"] if p.get("substitute")]
    note = f"，含 {len(subs)} 項替代品（{'、'.join(subs)}）" if subs else ""
    if q["diff"] is None:
        return f"${q['total']:,}{note}"
    return f"${q['total']:,}，比當初 {q['diff']:+,}（{q['pct']:+.1%}）{note}"


# -- history -----------------------------------------------------------------

def _bool_str(v: bool) -> str:
    return "true" if v else "false"


def update_history(text: str, date: str, quotes: list[dict]) -> str:
    rows = []
    if text.strip():
        rows = [r for r in csv.DictReader(io.StringIO(text))]
    for r in rows:   # rows from before the `complete` / `substitutes` columns
        if r.get("complete") not in ("true", "false"):
            r["complete"] = _bool_str(r.get("parts_found") == r.get("parts_total"))
        r["substitutes"] = r.get("substitutes") or "0"
    keep = [r for r in rows if not (r["date"] == date and r["build"] in {q["id"] for q in quotes})]
    keep += [{"date": date, "build": q["id"], "total": str(q["total"]),
              "parts_found": str(q["parts_found"]), "parts_total": str(q["parts_total"]),
              "complete": _bool_str(q["parts_found"] == q["parts_total"]),
              "substitutes": str(q.get("substitutes", 0))}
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
    out_json = data_dir / "builds.json"
    old_doc = json.loads(out_json.read_text(encoding="utf-8")) if out_json.exists() else {}
    before = {b["id"]: b for b in old_doc.get("builds", [])}
    quotes = [quote(b, latest.get("items", []), before.get(b.id), old_doc.get("prices_at")) for b in builds]
    for q in quotes:
        print(f"{q['name']}：{summary(q)}")
    if dry_run or not builds:
        return quotes, False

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
