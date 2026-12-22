"""Rebuild data/ from git history with the 0.10.0 rules.

Before 0.10.0 an edited product name started a new history and the category
index was a chained median that could not move. Both are fixed for new fetches;
this script applies the same code to every fetch already stored in git, so the
histories are joined and the index is right from the first day.

    python scripts/migrate_0_10.py --dry-run   # rebuild in a temp folder, print the result
    python scripts/migrate_0_10.py             # and replace data/ with it

It replays every version of ``data/latest.json`` (oldest first) through
``scraper.update``, ``scraper.market`` and ``scraper.builds``. Needs a full
clone. Running it again gives the same files.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scraper import builds, market, update  # noqa: E402
from scraper.sources import coolpc  # noqa: E402

KEEP = {"README.md", "alert_state.json"}  # in data/, not produced by the replay


def snapshots_from_git(repo: Path, rev: str = "HEAD") -> list[dict]:
    """Every distinct fetch stored in data/latest.json, oldest first."""
    git = lambda *a: subprocess.run(["git", *a], cwd=repo, capture_output=True, check=True).stdout  # noqa: E731
    out, seen = [], set()
    for commit in git("log", "--reverse", "--format=%H", rev, "--", "data/latest.json").decode().split():
        doc = json.loads(git("show", f"{commit}:data/latest.json"))
        # the first version of a fetch has the ids as they were parsed
        if doc["fetched_at"] not in seen:
            seen.add(doc["fetched_at"])
            out.append(doc)
    return sorted(out, key=lambda d: d["fetched_at"])


def to_parse_result(doc: dict) -> coolpc.ParseResult:
    items = []
    for i in doc["items"]:
        # prev_price falls back to our own previous price; only the site's own mark is wanted here
        shop_prev = i["prev_price"] if i["prev_price"] != i["our_prev_price"] else None
        items.append(coolpc.Item(id=i["id"], name=i["name"], category=i["category"], group=i["group"],
                                 price=i["price"], prev_price=shop_prev,
                                 flags=[f for f in i["flags"] if f != update.SUSPECT]))
    return coolpc.ParseResult(categories=[coolpc.Category(None, c["name"], c["count"]) for c in doc["categories"]],
                              items=items)


def replay(snapshots: list[dict], data_dir: Path, builds_path: Path) -> dict:
    """Write a complete data folder into the empty ``data_dir``. Returns some totals."""
    totals = Counter()
    for doc in snapshots:
        ts = doc["fetched_at"]
        upd = update.build_update(update.load_state(data_dir), to_parse_result(doc), ts)
        update.write_update(data_dir, upd)
        with contextlib.redirect_stdout(io.StringIO()):
            market.run(data_dir)
            builds.run(data_dir, builds_path, ts)
        totals.update(fetches=1, linked=upd.linked, price_rows=upd.price_changes,
                      new=len(upd.new_items), delisted=len(upd.delisted), suspects=len(upd.suspects))
        print(update.summarize(upd))
    return dict(totals)


def check(last: dict, data_dir: Path) -> None:
    """The rebuilt latest state must list exactly what the stored one lists."""
    key = lambda d: Counter((i["name"], i["category"], i["price"]) for i in d["items"])  # noqa: E731
    new = json.loads((data_dir / "latest.json").read_text(encoding="utf-8"))
    if key(last) != key(new) or last["categories"] != new["categories"]:
        raise SystemExit("ERROR: 重建後的 latest.json 與原本的品項不一致，沒有寫入")
    ids = [i["id"] for i in new["items"]]
    if len(ids) != len(set(ids)):
        raise SystemExit("ERROR: 重建後有重複的 id，沒有寫入")


def report(data_dir: Path) -> None:
    state = json.loads((data_dir / "index" / "state.json").read_text(encoding="utf-8"))
    print("指數：" + "、".join(f"{k} {v:.2f}" for k, v in state["chain"].items()))
    latest = {i["id"] for i in json.loads((data_dir / "latest.json").read_text(encoding="utf-8"))["items"]}
    aliases = json.loads((data_dir / "aliases.json").read_text(encoding="utf-8"))
    print(f"別名 {len(aliases)} 筆，在架商品中歷史接回的 {len(set(aliases.values()) & latest)} 款")
    for b in json.loads((data_dir / "builds.json").read_text(encoding="utf-8"))["builds"]:
        print(f"{b['name']}：{builds.summary(b)}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=ROOT, type=Path)
    ap.add_argument("--rev", default="HEAD", help="replay the history of this revision")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out", type=Path, help="also keep the rebuilt folder here (must not exist)")
    args = ap.parse_args(argv)

    snaps = snapshots_from_git(args.repo, args.rev)
    if not snaps:
        print("ERROR: git 歷史裡沒有 data/latest.json", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        built = Path(tmp) / "data"
        built.mkdir()
        totals = replay(snaps, built, args.repo / "config" / "builds.yml")
        check(snaps[-1], built)
        print("合計：" + "、".join(f"{k} {v}" for k, v in totals.items()))
        report(built)
        if args.out:
            shutil.copytree(built, args.out)
        if args.dry_run:
            print("（--dry-run：data/ 沒有變動）")
            return 0
        target = args.repo / "data"
        for p in target.iterdir():
            if p.name not in KEEP:
                shutil.rmtree(p) if p.is_dir() else p.unlink()
        shutil.copytree(built, target, dirs_exist_ok=True)
        print(f"已重建 {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
