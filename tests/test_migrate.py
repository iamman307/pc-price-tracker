"""scripts/migrate_0_10.py: replaying stored fetches with the current code."""

import copy
import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scraper import update
from scraper.sources import coolpc

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import migrate_0_10 as mig  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "coolpc_trimmed.html"
TS = ["2026-12-12T00:16:00+08:00", "2026-12-15T01:31:00+08:00", "2026-12-16T05:44:00+08:00"]


@pytest.fixture(scope="module")
def snapshots() -> list[dict]:
    """latest.json of three fetches as the old code wrote them: ids are name hashes, no links."""
    page = coolpc.parse_bytes(FIXTURE.read_bytes())
    docs = []
    for ts, edit, price in ((TS[0], None, None), (TS[1], "帶內顯", None), (TS[2], "帶內顯~任搭價~", 7250)):
        res = copy.deepcopy(page)
        for it in res.items:
            if it.category == "處理器 CPU" and edit:
                it.name = it.name.replace("具RDNA內顯", edit).replace("具內顯", edit)
                it.id = coolpc.make_id(it.name)
                if "9600X" in it.name and price:
                    it.price = price
        docs.append(update.build_update(update.State(), res, ts).latest)
    return docs


def test_replay_joins_histories(tmp_path, snapshots, capsys):
    totals = mig.replay(snapshots, tmp_path, ROOT / "config" / "builds.yml")
    assert totals["fetches"] == 3 and totals["linked"] >= 10
    first = next(i for i in snapshots[0]["items"] if "9600X" in i["name"] and i["category"] == "處理器 CPU")
    with (tmp_path / "prices" / "cpu.csv").open(encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["id"] == first["id"]]
    assert [(r["ts"], int(r["price"])) for r in rows] == [(TS[0], 8150), (TS[2], 7250)]

    mig.check(snapshots[-1], tmp_path)  # same listings and prices as the stored state
    cur = {i["name"]: i for i in json.loads((tmp_path / "latest.json").read_text(encoding="utf-8"))["items"]}
    now = next(v for k, v in cur.items() if "9600X" in k)
    assert (now["id"], now["our_prev_price"], now["changed_at"]) == (first["id"], 8150, TS[2])
    unit = (tmp_path / "index" / "unit.csv").read_text(encoding="utf-8").splitlines()
    assert unit[-1].startswith(TS[2]) and any(l.startswith(f"{TS[2]},cpu-ryzen-5-9600x,7250,1,任搭價") for l in unit)
    movers = json.loads((tmp_path / "index" / "movers.json").read_text(encoding="utf-8"))["items"]
    assert [(m["id"], m["from"], m["to"]) for m in movers] == [(first["id"], 8150, 7250)]
    history = (tmp_path / "builds_history.csv").read_text(encoding="utf-8").splitlines()
    assert [l[:10] for l in history[1:]] == ["2026-12-12", "2026-12-15", "2026-12-16"]


def test_check_refuses_a_different_listing(tmp_path, snapshots):
    mig.replay(snapshots[:1], tmp_path, ROOT / "config" / "builds.yml")
    other = copy.deepcopy(snapshots[0])
    other["items"][0]["price"] += 1
    with pytest.raises(SystemExit, match="不一致"):
        mig.check(other, tmp_path)


def test_main_rebuilds_from_git_and_is_repeatable(tmp_path, snapshots):
    repo = tmp_path / "repo"
    (repo / "data" / "prices").mkdir(parents=True)
    (repo / "config").mkdir()
    (repo / "config" / "builds.yml").write_text((ROOT / "config" / "builds.yml").read_text(encoding="utf-8"),
                                                encoding="utf-8")
    git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=repo,  # noqa: E731
                                    check=True, capture_output=True)
    git("init", "-q")
    (repo / "data" / "README.md").write_text("keep me", encoding="utf-8")
    (repo / "data" / "prices" / "stale.csv").write_text("ts,id,price\n", encoding="utf-8")
    for doc in snapshots:
        (repo / "data" / "latest.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        git("add", "-A")
        git("commit", "-qm", doc["fetched_at"])

    before = (repo / "data" / "latest.json").read_bytes()
    assert mig.main(["--repo", str(repo), "--dry-run"]) == 0
    assert (repo / "data" / "latest.json").read_bytes() == before

    read = lambda: {str(p.relative_to(repo)): p.read_bytes()  # noqa: E731
                    for p in (repo / "data").rglob("*") if p.is_file()}
    assert mig.main(["--repo", str(repo)]) == 0
    first = read()
    assert first["data/README.md"] == b"keep me" and "data/prices/stale.csv" not in first
    assert json.loads(first["data/aliases.json"])
    # committed and run once more: the same files
    git("add", "-A")
    git("commit", "-qm", "rebuilt")
    assert mig.main(["--repo", str(repo)]) == 0
    assert read() == first
