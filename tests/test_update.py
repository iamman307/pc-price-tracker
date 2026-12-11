import copy
import csv
import json
from pathlib import Path

import pytest

from scraper import update
from scraper.sources import coolpc

FIXTURE = Path(__file__).parent / "fixtures" / "coolpc_trimmed.html"
T1 = "2026-12-11T10:17:00+08:00"
T2 = "2026-12-11T18:17:00+08:00"


@pytest.fixture(scope="module")
def base() -> coolpc.ParseResult:
    return coolpc.parse_bytes(FIXTURE.read_bytes())


@pytest.fixture
def result(base) -> coolpc.ParseResult:
    return copy.deepcopy(base)


def run(data_dir: Path, result: coolpc.ParseResult, ts: str) -> update.Update:
    upd = update.build_update(update.load_state(data_dir), result, ts)
    if upd.changed:
        update.write_update(data_dir, upd)
    return upd


def read_csv(path: Path) -> list[list[str]]:
    with path.open(encoding="utf-8") as f:
        return list(csv.reader(f))


def all_rows(data_dir: Path) -> list[list[str]]:
    rows = []
    for p in sorted((data_dir / "prices").glob("*.csv")):
        body = read_csv(p)
        assert body[0] == ["ts", "id", "price"]
        rows += body[1:]
    return rows


def load(data_dir: Path, name: str):
    return json.loads((data_dir / name).read_text(encoding="utf-8"))


# -- slugs --------------------------------------------------------------------

def test_slugs_are_ascii_and_stable():
    used: set[str] = set()
    assert update.make_slug("處理器 CPU", used) == "cpu"
    assert update.make_slug("固態硬碟 M.2｜SSD", used) == "m-2-ssd"
    assert update.make_slug("品牌小主機、AIO｜VR虛擬", used) == "aio-vr"
    only_cjk = update.make_slug("機殼", used)
    assert only_cjk.startswith("cat-") and only_cjk.isascii()
    assert update.make_slug("機殼", set()) == only_cjk  # deterministic
    clash = update.make_slug("CPU 散裝", {"cpu"})
    assert clash.startswith("cpu-") and clash.isascii()  # ASCII part "cpu" is taken



# -- first run ----------------------------------------------------------------

def test_first_run_writes_every_item_once(tmp_path, result):
    upd = run(tmp_path, result, T1)
    assert upd.price_changes == len(result.items) == 547
    rows = all_rows(tmp_path)
    assert len(rows) == 547
    assert {r[1] for r in rows} == {i.id for i in result.items}
    assert all(r[0] == T1 for r in rows)

    cats = load(tmp_path, "categories.json")
    assert cats["處理器 CPU"] == "cpu"
    assert {p.stem for p in (tmp_path / "prices").glob("*.csv")} == set(cats.values())

    latest = load(tmp_path, "latest.json")
    assert latest["fetched_at"] == T1
    assert len(latest["items"]) == 547
    assert [c["count"] for c in latest["categories"]] == [180, 36, 181, 150]

    items = load(tmp_path, "items.json")
    assert len(items) == 547
    rec = next(iter(items.values()))
    assert rec["first_seen"] == rec["last_seen"] == T1 and rec["active"] is True
    assert load(tmp_path, "renames.json") == []


def test_same_page_again_writes_nothing(tmp_path, result, base):
    run(tmp_path, result, T1)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    upd = run(tmp_path, copy.deepcopy(base), T2)
    assert not upd.changed and upd.price_changes == 0
    after = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    assert before == after


# -- change-log ---------------------------------------------------------------

def test_only_changed_prices_are_logged(tmp_path, result, base):
    run(tmp_path, result, T1)
    nxt = copy.deepcopy(base)
    a, b = nxt.items[3], nxt.items[100]
    a.price += 100
    b.price -= 50
    upd = run(tmp_path, nxt, T2)
    assert upd.price_changes == 2 and upd.changed
    new_rows = [r for r in all_rows(tmp_path) if r[0] == T2]
    assert sorted(new_rows) == sorted([[T2, a.id, str(a.price)], [T2, b.id, str(b.price)]])

    latest = {i["id"]: i for i in load(tmp_path, "latest.json")["items"]}
    assert latest[a.id]["changed_at"] == T2
    assert latest[a.id]["our_prev_price"] == a.price - 100
    if a.prev_price is None:  # site shows no arrow -> fall back to our previous price
        assert latest[a.id]["prev_price"] == a.price - 100
    untouched = nxt.items[5]
    assert latest[untouched.id]["changed_at"] == T1


def test_flag_only_change_updates_latest_without_price_rows(tmp_path, result, base):
    run(tmp_path, result, T1)
    nxt = copy.deepcopy(base)
    nxt.items[0].flags.append("熱賣")
    upd = run(tmp_path, nxt, T2)
    assert upd.price_changes == 0 and upd.changed
    latest = load(tmp_path, "latest.json")
    assert latest["fetched_at"] == T2
    assert "熱賣" in latest["items"][0]["flags"]


def test_listing_and_delisting(tmp_path, result, base):
    run(tmp_path, result, T1)
    nxt = copy.deepcopy(base)
    gone = nxt.items.pop(10)
    newcomer = copy.deepcopy(nxt.items[20])
    newcomer.name = "全新測試商品 ZZZ-9000 完全不像別的品名"
    newcomer.id = coolpc.make_id(newcomer.name)
    nxt.items.append(newcomer)

    upd = run(tmp_path, nxt, T2)
    assert upd.delisted == [gone.id]
    assert upd.new_items == [newcomer.id]
    items = load(tmp_path, "items.json")
    assert items[gone.id]["active"] is False
    assert items[gone.id]["last_seen"] == T1
    assert items[newcomer.id]["first_seen"] == T2 and items[newcomer.id]["active"] is True
    assert [T2, newcomer.id, str(newcomer.price)] in all_rows(tmp_path)
    assert load(tmp_path, "renames.json") == []  # names are not similar

    # relisted later: active again, first_seen kept
    again = copy.deepcopy(base)
    run(tmp_path, again, "2026-12-12T10:17:00+08:00")
    items = load(tmp_path, "items.json")
    assert items[gone.id]["active"] is True and items[gone.id]["first_seen"] == T1


# -- renames ------------------------------------------------------------------

def test_similar_name_in_same_category_is_recorded_not_merged(tmp_path, result, base):
    run(tmp_path, result, T1)
    nxt = copy.deepcopy(base)
    victim = next(i for i in nxt.items if len(i.name) > 30)
    old_id, old_name = victim.id, victim.name
    victim.name = old_name + " B"  # small edit -> new id, similar name
    victim.id = coolpc.make_id(victim.name)
    assert victim.id != old_id

    upd = run(tmp_path, nxt, T2)
    assert len(upd.new_renames) == 1
    r = load(tmp_path, "renames.json")[0]
    assert (r["old_id"], r["new_id"], r["reason"]) == (old_id, victim.id, "similar_name")
    assert r["similarity"] >= 0.9 and r["category"] == victim.category
    # not merged: both ids stay in the catalogue, old one inactive
    items = load(tmp_path, "items.json")
    assert items[old_id]["active"] is False and items[victim.id]["active"] is True

    # same pair is not recorded twice
    run(tmp_path, copy.deepcopy(base), "2026-12-12T10:17:00+08:00")
    run(tmp_path, nxt, "2026-12-12T18:17:00+08:00")
    pairs = [(x["old_id"], x["new_id"]) for x in load(tmp_path, "renames.json")]
    assert pairs.count((old_id, victim.id)) == 1


def test_similar_name_in_other_category_is_not_a_rename(tmp_path, result, base):
    run(tmp_path, result, T1)
    nxt = copy.deepcopy(base)
    victim = nxt.items[0]
    victim.name += " B"
    victim.id = coolpc.make_id(victim.name)
    victim.category = "處理器 CPU" if victim.category != "處理器 CPU" else "記憶體 RAM"
    upd = run(tmp_path, nxt, T2)
    assert upd.new_renames == []


def test_cross_category_duplicate_id_reassignment_is_detected(tmp_path):
    """PR1 known limitation: the first of two same-name listings in different
    categories is delisted, so the second one inherits the plain id."""
    key = "Some Product 16GB"
    plain = coolpc.make_id(key)

    def res(items):
        cats = [coolpc.Category(1, "A", 0), coolpc.Category(2, "B", 0)]
        return coolpc.ParseResult(categories=cats, items=items)

    first = coolpc.Item(id=plain, name=key, category="A", group=None, price=1000, prev_price=None)
    second = coolpc.Item(id="qualified1", name=key, category="B", group=None, price=1200,
                         prev_price=None)
    filler = [coolpc.Item(id=f"f{n}", name=f"filler {n}", category="A", group=None, price=500,
                          prev_price=None) for n in range(8)]
    run(tmp_path, res([first, second, *filler]), T1)

    inherited = copy.deepcopy(second)
    inherited.id = plain
    upd = run(tmp_path, res([inherited, *filler]), T2)

    assert len(upd.new_renames) == 1
    r = upd.new_renames[0]
    assert (r["old_id"], r["new_id"], r["category"], r["reason"]) == (
        "qualified1", plain, "B", "id_reassigned")
    # the id moved to category B: logged as a first appearance there
    b_slug = load(tmp_path, "categories.json")["B"]
    assert [T2, plain, "1200"] in read_csv(tmp_path / "prices" / f"{b_slug}.csv")
    assert load(tmp_path, "items.json")[plain]["category"] == "B"


# -- guard --------------------------------------------------------------------

def test_item_drop_over_20_percent_writes_nothing(tmp_path, result, base):
    run(tmp_path, result, T1)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    nxt = copy.deepcopy(base)
    nxt.items = nxt.items[: int(len(nxt.items) * 0.75)]
    with pytest.raises(update.GuardError, match="品項數"):
        update.build_update(update.load_state(tmp_path), nxt, T2)
    assert before == {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}


def test_item_drop_of_exactly_20_percent_is_allowed(tmp_path, result, base):
    run(tmp_path, result, T1)
    nxt = copy.deepcopy(base)
    nxt.items = nxt.items[: int(len(nxt.items) * 0.8) + 1]
    update.build_update(update.load_state(tmp_path), nxt, T2)


def test_category_drop_over_20_percent_is_refused(tmp_path, result, base):
    run(tmp_path, result, T1)
    nxt = copy.deepcopy(base)
    nxt.categories = nxt.categories[:2]  # 4 -> 2
    with pytest.raises(update.GuardError, match="分類數"):
        update.build_update(update.load_state(tmp_path), nxt, T2)


def _rename_all(result, share):
    """Change the names (and so the ids) of the first `share` of the items, like an id_key rule change."""
    n = int(len(result.items) * share)
    for it in result.items[:n]:
        it.name = it.name + " Ⅱ"
        it.id = coolpc.make_id(it.name)
    return result


def test_mass_id_change_is_refused_quickly(tmp_path, result, base):
    import time
    run(tmp_path, result, T1)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    nxt = _rename_all(copy.deepcopy(base), 0.8)
    t0 = time.monotonic()
    with pytest.raises(update.GuardError, match="id 大量變動"):
        update.build_update(update.load_state(tmp_path), nxt, T2)
    assert time.monotonic() - t0 < 2
    assert before == {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}


def test_id_change_up_to_20_percent_is_allowed(tmp_path, result, base):
    run(tmp_path, result, T1)
    nxt = _rename_all(copy.deepcopy(base), 0.19)
    update.build_update(update.load_state(tmp_path), nxt, T2)


def test_rename_detection_is_capped_and_fast(capsys, monkeypatch):
    # 60 gone x 60 came in one category = 3600 pairs > cap: skipped with a warning
    prev = {f"o{i}": {"id": f"o{i}", "name": f"舊品名 型號 {i:03d} 黑", "category": "C", "price": 100}
            for i in range(60)}
    cur = [{"id": f"n{i}", "name": f"舊品名 型號 {i:03d} 白", "category": "C", "price": 100} for i in range(60)]
    assert update.detect_renames(prev, cur, T2) == []
    assert "略過改名偵測" in capsys.readouterr().err
    # under the cap it still pairs them
    monkeypatch.setattr(update, "RENAME_MAX_PAIRS", 10_000)
    found = update.detect_renames(prev, cur, T2)
    assert len(found) == 60 and all(r["old_id"][1:] == r["new_id"][1:] for r in found)


def test_rename_detection_large_category_under_cap_is_fast():
    import time
    prev = {f"o{i}": {"id": f"o{i}", "name": f"廠牌{i} 完全不同的品名 {i * 7919}", "category": "C", "price": 1}
            for i in range(44)}
    cur = [{"id": f"n{i}", "name": f"另一家{i} 型號 {i * 104729} 規格", "category": "C", "price": 1}
           for i in range(44)]  # 1936 pairs, just under the cap
    t0 = time.monotonic()
    assert update.detect_renames(prev, cur, T2) == []
    assert time.monotonic() - t0 < 1


def test_empty_page_is_refused_even_on_first_run(tmp_path, result):
    result.items = []
    with pytest.raises(update.GuardError):
        update.build_update(update.State(), result, T1)


def test_cli_guard_exit_code_and_no_write(tmp_path, monkeypatch, capsys):
    data = tmp_path / "data"
    assert update.main(["--from-file", str(FIXTURE), "--data-dir", str(data), "--now", T1]) == 0
    before = {p: p.read_bytes() for p in data.rglob("*") if p.is_file()}

    real_parse = coolpc.parse_bytes

    def broken(raw):
        r = real_parse(raw)
        r.items = r.items[:100]
        return r

    monkeypatch.setattr(coolpc, "parse_bytes", broken)
    out = tmp_path / "gh_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    code = update.main(["--from-file", str(FIXTURE), "--data-dir", str(data), "--now", T2])
    assert code == 2
    assert "防呆" in capsys.readouterr().err
    assert before == {p: p.read_bytes() for p in data.rglob("*") if p.is_file()}


def test_cli_writes_github_output(tmp_path, monkeypatch):
    out = tmp_path / "gh_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    data = tmp_path / "data"
    assert update.main(["--from-file", str(FIXTURE), "--data-dir", str(data), "--now", T1]) == 0
    kv = dict(line.split("=", 1) for line in out.read_text().splitlines())
    assert kv == {"changed": "true", "price_changes": "547", "fetched_at": T1}

    out.write_text("")
    assert update.main(["--from-file", str(FIXTURE), "--data-dir", str(data), "--now", T2]) == 0
    kv = dict(line.split("=", 1) for line in out.read_text().splitlines())
    assert kv["changed"] == "false" and kv["price_changes"] == "0"


def test_cli_dry_run_writes_nothing(tmp_path):
    data = tmp_path / "data"
    assert update.main(["--from-file", str(FIXTURE), "--data-dir", str(data), "--dry-run"]) == 0
    assert not data.exists()


# -- suspect ------------------------------------------------------------------

def test_suspect_flag_on_big_move_only(tmp_path, result, base):
    run(tmp_path, result, T1)
    nxt = copy.deepcopy(base)
    big, small = nxt.items[1], nxt.items[2]
    old_big, old_small = big.price, small.price
    big.price = int(old_big * 0.3)        # -70%
    small.price = int(old_small * 1.5)    # +50%
    upd = run(tmp_path, nxt, T2)
    assert upd.suspects == [big.id]
    latest = {i["id"]: i for i in load(tmp_path, "latest.json")["items"]}
    assert "suspect" in latest[big.id]["flags"]
    assert "suspect" not in latest[small.id]["flags"]
    # still logged
    assert [T2, big.id, str(big.price)] in all_rows(tmp_path)

    # next run at the same price: suspect clears
    upd = run(tmp_path, copy.deepcopy(nxt), "2026-12-12T10:17:00+08:00")
    latest = {i["id"]: i for i in load(tmp_path, "latest.json")["items"]}
    assert "suspect" not in latest[big.id]["flags"]
    assert upd.price_changes == 0
