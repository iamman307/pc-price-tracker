import copy
import json
import random
from datetime import datetime
from pathlib import Path

import pytest

from scraper import market, update
from scraper.sources import coolpc

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "coolpc_trimmed.html"
T0, T1, T2 = "2026-12-10T10:17:00+08:00", "2026-12-10T18:17:00+08:00", "2026-12-11T10:17:00+08:00"


@pytest.fixture(scope="module")
def latest0() -> dict:
    upd = update.build_update(update.State(), coolpc.parse_bytes(FIXTURE.read_bytes()), T0)
    return upd.latest


def item(i, cat="記憶體 RAM", price=1000, **kw):
    return {"id": f"id{i}", "name": f"item {i}", "category": cat, "group": "", "price": price,
            "flags": [], **kw}


def doc(ts, items, cats=(("記憶體 RAM", "ram"),)):
    return {"fetched_at": ts, "categories": [{"name": n, "slug": s} for n, s in cats], "items": items}


# -- A. chain index ---------------------------------------------------------------

def test_first_run_is_100_and_geometric_mean_chains():
    items = [item(i) for i in range(5)]
    r0 = market.compute(doc(T0, items), None)
    assert [(x.category, x.matched, x.ratio, x.index) for x in r0.chain_rows] == [("ram", 0, None, 100.0)]
    # one item doubles, one halves: they cancel out exactly
    nxt = copy.deepcopy(items)
    nxt[0]["price"], nxt[1]["price"] = 1500, 667
    r1 = market.compute(doc(T1, nxt), r0.state)
    assert r1.chain_rows[0].matched == 5 and r1.chain_rows[0].index == pytest.approx(100, abs=0.02)
    # everything -10%: chains onto the previous value
    nxt2 = copy.deepcopy(items)
    for it in nxt2:
        it["price"] = 900
    r2 = market.compute(doc(T2, nxt2), r0.state)
    assert r2.chain_rows[0].index == pytest.approx(90)
    assert r2.state["chain"]["ram"] == pytest.approx(90)


def test_index_follows_staggered_price_changes():
    """200 kits all get 30% dearer within a month, each on its own day.

    A chained median stays at exactly 100 here (the bug before 0.10.0).
    """
    rnd = random.Random(1)
    base = [rnd.randint(3000, 20000) for _ in range(200)]
    when = [rnd.randint(1, 59) for _ in base]
    state = None
    for t in range(61):
        items = [item(k, price=round(p * (1.3 if t >= w else 1))) for k, (p, w) in enumerate(zip(base, when))]
        res = market.compute(doc(f"2026-12-{t:03d}", items), state)
        state = res.state
    assert res.chain_rows[0].index == pytest.approx(130, abs=0.1)


def test_listing_changes_do_not_move_the_index():
    r0 = market.compute(doc(T0, [item(i) for i in range(6)]), None)
    # two items delisted, two new expensive ones listed: matched 4 < 5 -> no data
    cur = [item(i) for i in range(4)] + [item(100, price=9999), item(101, price=8888)]
    r1 = market.compute(doc(T1, cur), r0.state)
    row = r1.chain_rows[0]
    assert (row.matched, row.ratio, row.index) == (4, None, None)
    assert r1.state["chain"]["ram"] == 100  # carried over
    # with enough matched items the new listings still don't count
    cur = [item(i) for i in range(6)] + [item(100, price=99999)]
    r2 = market.compute(doc(T2, cur), r0.state)
    assert r2.chain_rows[0].matched == 6 and r2.chain_rows[0].index == 100


def test_suspect_items_are_left_out():
    r0 = market.compute(doc(T0, [item(i) for i in range(6)]), None)
    cur = [item(i) for i in range(5)] + [item(5, price=5000, flags=["suspect"])]
    r1 = market.compute(doc(T1, cur), r0.state)
    assert r1.chain_rows[0].matched == 5 and r1.chain_rows[0].index == 100


def test_corrected_typo_leaves_no_trace_and_a_real_jump_counts_later():
    r0 = market.compute(doc(T0, [item(i) for i in range(6)]), None)
    typo = [item(i) for i in range(5)] + [item(5, price=100, flags=["suspect"])]
    r1 = market.compute(doc(T1, typo), r0.state)
    assert r1.state["prices"]["id5"] == 1000  # the last good price stays the base
    back = market.compute(doc(T2, [item(i) for i in range(6)]), r1.state)
    assert back.chain_rows[0].index == 100 and back.chain_rows[0].moves == market.Moves()
    # the same price again (update.py clears the flag): it is real
    stays = market.compute(doc(T2, [item(i) for i in range(5)] + [item(5, price=100)]), r1.state)
    assert stays.chain_rows[0].index == pytest.approx(100 * 0.1 ** (1 / 6))
    assert stays.chain_rows[0].moves.down == 1


def test_category_appearing_later_starts_at_100():
    cats = (("記憶體 RAM", "ram"), ("處理器 CPU", "cpu"))
    r0 = market.compute(doc(T0, [item(i) for i in range(6)]), None)
    cur = [item(i, price=1200) for i in range(6)] + [item(10 + i, cat="處理器 CPU") for i in range(6)]
    r1 = market.compute(doc(T1, cur, cats), r0.state)
    got = {x.category: x.index for x in r1.chain_rows}
    assert got == {"ram": pytest.approx(120), "cpu": 100}


def test_chain_moves_count_up_down_added_removed():
    cats = (("記憶體 RAM", "ram"), ("處理器 CPU", "cpu"))
    prev = [item(i) for i in range(8)] + [item(20 + i, cat="處理器 CPU") for i in range(6)]
    r0 = market.compute(doc(T0, prev, cats), None)
    assert all(r.moves is None for r in r0.chain_rows)  # first fetch: nothing to compare
    cur = copy.deepcopy(prev)
    cur[0]["price"] = 1100            # up
    cur[1]["price"] = 1200            # up
    cur[2]["price"] = 900             # down
    cur[3]["price"] = 5000            # would be up, but suspect: not counted
    cur[3]["flags"] = ["suspect"]
    del cur[7]                        # ram id7 delisted
    cur.append(item(99))              # ram new listing
    cur.append(item(98))              # ram new listing
    next(it for it in cur if it["id"] == "id20")["price"] = 999  # cpu down
    catalog = {it["id"]: {"category": it["category"]} for it in prev + cur}
    r1 = market.compute(doc(T1, cur, cats), r0.state, catalog, {"記憶體 RAM": "ram", "處理器 CPU": "cpu"})
    got = {r.category: r.moves for r in r1.chain_rows}
    assert got["ram"] == market.Moves(up=2, down=1, added=2, removed=1)
    assert got["cpu"] == market.Moves(up=0, down=1, added=0, removed=0)
    ram = next(r for r in r1.chain_rows if r.category == "ram")
    assert ram.matched == 6  # 7 still listed, minus the suspect one; unchanged ones count as matched
    ratio = (1.1 * 1.2 * 0.9) ** (1 / 6)
    assert ram.csv().endswith(f",6,{ratio:.6f},{100 * ratio:.4f},2,1,2,1")
    # without the catalogue delisted items are not counted (category unknown)
    r1b = market.compute(doc(T1, cur, cats), r0.state)
    assert {r.category: r.moves.removed for r in r1b.chain_rows} == {"ram": 0, "cpu": 0}


def test_chain_moves_for_a_category_seen_first_time():
    cats = (("記憶體 RAM", "ram"), ("處理器 CPU", "cpu"))
    r0 = market.compute(doc(T0, [item(i) for i in range(6)]), None)
    cur = [item(i) for i in range(6)] + [item(10 + i, cat="處理器 CPU") for i in range(3)]
    r1 = market.compute(doc(T1, cur, cats), r0.state)
    got = {r.category: r.moves for r in r1.chain_rows}
    assert got == {"ram": market.Moves(), "cpu": market.Moves(added=3)}


def test_same_fetch_is_processed_once():
    r0 = market.compute(doc(T0, [item(i) for i in range(6)]), None)
    again = market.compute(doc(T0, [item(i, price=2) for i in range(6)]), r0.state)
    assert not again.processed and not again.changed


def test_no_data_raises():
    with pytest.raises(market.DataError):
        market.compute({"fetched_at": T0, "items": []}, None)


# -- B. unit prices ---------------------------------------------------------------

def test_unit_series_on_fixture(latest0):
    s = market.unit_series(latest0["items"])
    # desktop DDR5 only: 19 single + 91 dual minus the 組裝價 listings
    assert 90 < len(s["dram-ddr5-gb"].samples) < 110
    assert s["dram-ddr5-16gx2"].value() > 10000
    assert s["dram-ddr4-gb"].value() < s["dram-ddr5-gb"].value()
    assert {"ssd-nvme-gb", "ssd-sata-gb", "ssd-nvme-1tb", "ssd-nvme-2tb", "ssd-sata-1tb"} <= set(s)
    assert 3 < s["ssd-nvme-gb"].value() < 15
    # CPU: lowest non-bundle price per model (5600X has a 3990 搭機價 listing)
    assert s["cpu-ryzen-5-5600x"].value() == 4890 and s["cpu-ryzen-5-5600x"].stat == "min"
    assert s["cpu-ryzen-5-5600x"].kind() == "" and s["cpu-ryzen-5-5600x"].bundle_offer() == (3990, "搭機價")
    assert s["cpu-ryzen-5-8400f"].value() == 4950
    assert not any(k.startswith(("gpu-", "hdd-")) for k in s)  # not in the fixture


def test_unit_series_gpu_hdd_and_exclusions():
    items = [
        item(1, "顯示卡VGA", 16990, name="華碩 DUAL-RTX4060TI-O8G-EVO(2565MHz/22.7cm/三年保)"),
        item(2, "顯示卡VGA", 15990, name="微星 RTX 4060 Ti VENTUS 2X BLACK 8G OC(2565MHz/19.9cm/三年保)"),
        item(3, "顯示卡VGA", 18990, name="技嘉 RTX4060Ti EAGLE OC 8G(2565MHz/27.2cm/四年保)"),
        item(4, "顯示卡VGA", 21990, name="華碩 PRIME-RTX4060TI-O16G(2565MHz/30cm/三年保)"),
        item(5, "顯示卡VGA", 9990, name="微星 RTX 4060 Ti 8G 搭機價"),
        item(6, "顯示卡VGA", 1000, name="技嘉 RTX4060Ti 8G", flags=["suspect"]),
        item(7, "傳統內接硬碟HDD", 3000, name="WD 藍標 4TB 3.5吋 5400轉"),
        item(8, "傳統內接硬碟HDD", 6000, name="WD 紅標 Plus 8TB 3.5吋 NAS碟"),
        item(9, "外接硬碟 隨身碟", 2000, name="WD Elements 4TB 外接硬碟"),
    ]
    s = market.unit_series(items)
    assert s["gpu-rtx-4060-ti-8g"].samples == [16990, 15990, 18990]
    assert s["gpu-rtx-4060-ti-8g"].value() == 16990
    assert s["gpu-rtx-4060-ti-16g"].value() == 21990
    assert s["hdd-tb"].samples == [750, 750]


def cpu(i, price, name):
    return item(i, "處理器 CPU", price, name=name)


CPU_CATS = (("處理器 CPU", "cpu"),)


def cells(lines):
    return sorted(l.split(",", 1)[1] for l in lines)


def test_unit_lines_are_change_only_and_mark_gone_series():
    r0 = market.compute(doc(T0, [cpu(1, 8150, "｛AMD R5 9600X｝代理盒裝"), cpu(2, 4890, "｛AMD R5 7500F MPK｝")],
                            CPU_CATS), None)
    assert cells(r0.unit_lines) == ["cpu-ryzen-5-7500f,4890,1,,,,100.00", "cpu-ryzen-5-9600x,8150,1,,,,100.00"]
    r1 = market.compute(doc(T1, [cpu(1, 7335, "｛AMD R5 9600X｝代理盒裝")], CPU_CATS), r0.state)
    assert cells(r1.unit_lines) == ["cpu-ryzen-5-7500f,,0,,,,", "cpu-ryzen-5-9600x,7335,1,,,,90.00"]
    r2 = market.compute(doc(T2, [cpu(1, 7335, "｛AMD R5 9600X｝代理盒裝")], CPU_CATS), r1.state)
    assert r2.unit_lines == []  # nothing changed, and "gone" is written once


def test_bundle_only_series_is_labelled_not_gone():
    """12/16: 9600X got ~任搭價~ and was shown as delisted for a week."""
    r0 = market.compute(doc(T0, [cpu(1, 8150, "｛AMD R5 9600X｝代理盒裝")], CPU_CATS), None)
    r1 = market.compute(doc(T1, [cpu(1, 7250, "｛AMD R5 9600X｝代理盒裝~任搭價~")], CPU_CATS), r0.state)
    assert cells(r1.unit_lines) == ["cpu-ryzen-5-9600x,7250,1,任搭價,,,88.96"]

    g = "顯示卡VGA"
    s = market.unit_series([
        item(1, g, 52990, name="｛ZOTAC RTX5070Ti AMP 16G｝"),
        item(2, g, 47990, name="限搭機｛技嘉 RTX5070Ti WINDFORCE 16G｝"),
        item(3, g, 50990, name="限搭機｛技嘉 RTX5070Ti EAGLE 16G｝"),
        item(4, g, 61990, name="限搭機｛技嘉 RTX5080 WINDFORCE 16G｝"),
        item(5, g, 63990, name="限搭機｛微星 RTX5080 16G GAMING｝"),
        item(6, g, 17490, name="｛技嘉 RTX5060 OC Low Profile 8G｝2512MHz *任搭優惠中"),
    ])
    ti, r80, r60 = s["gpu-rtx-5070-ti-16g"], s["gpu-rtx-5080-16g"], s["gpu-rtx-5060-8g"]
    # a normal price exists: that is the value, the bundle offer is extra
    assert (ti.value(), len(ti.samples), ti.kind(), ti.bundle_offer()) == (52990, 1, "", (47990, "限搭機"))
    # only 限搭機 listings: shown with the label
    assert (r80.value(), len(r80.samples), r80.kind(), r80.bundle_offer()) == (62990, 2, "限搭機", (None, ""))
    # 任搭優惠中 is an extra discount, the price itself is normal
    assert (r60.value(), r60.kind()) == (17490, "")


def test_unit_index_ignores_listings_that_come_and_go():
    """RTX 5060 Ti 16G showed +3.4% although no card changed its price."""
    g = "顯示卡VGA"
    card = lambda i, p: item(i, g, p, name=f"｛某牌 RTX5060Ti 16G 第{i}款｝")
    cats = ((g, "vga"),)
    r0 = market.compute(doc(T0, [card(i, 28000 + 1000 * i) for i in range(5)], cats), None)
    more = [card(i, 28000 + 1000 * i) for i in range(5)] + [card(9, 39990)]
    r1 = market.compute(doc(T1, more, cats), r0.state)
    assert cells(r1.unit_lines) == ["gpu-rtx-5060-ti-16g,30500,6,,,,100.00"]  # median moved, index did not
    for it in more:
        it["price"] = round(it["price"] * 0.95)
    r2 = market.compute(doc(T2, more, cats), r1.state)
    assert r2.unit_lines[0].endswith(",95.00")


def test_unit_series_gpu_without_vram_merges_and_bundle_names():
    g = "顯示卡VGA"
    items = [
        item(1, g, 17490, name="｛技嘉 RTX5060 WINDFORCE OC 8G｝2512MHz", group="NVIDIA RTX5060-8GB(GDDR7)"),
        item(2, g, 16990, name="｛ZOTAC RTX5060 SOLO｝2497MHz", group="NVIDIA RTX5060-8GB(GDDR7)"),
        item(3, g, 11490, name="｛ZOTAC RTX3050 ECO SOLO｝1777MHz", group="NVIDIA RTX3050-8GB"),
        item(4, g, 25890, name="｛技嘉 RX9070GRE GAMING OC 12G｝2920MHz", group="AMD Radeon RX9070GRE-12G"),
        item(5, g, 19990, name="裝機價｛技嘉 RX9070GRE GAMING OC 12G｝2920MHz", group="AMD Radeon RX9070GRE-12G"),
        item(6, "2.5/3.5 傳統內接硬碟HDD", 1799, name="Toshiba 2TB (128M/5400轉/3年保)｛DT02ABA200｝裝機版"),
        item(7, "2.5/3.5 傳統內接硬碟HDD", 1699,
             name="Toshiba 2TB (128M/5400轉/3年保)｛DT02ABA200｝裝機版【搭機價】"),
    ]
    s = market.unit_series(items)
    assert s["gpu-rtx-5060-8g"].samples == [17490, 16990]
    assert "gpu-rtx-5060" not in s
    assert not any(k.startswith("gpu-rtx-3050") for k in s)  # 6G/8G chip, VRAM not written
    assert s["gpu-rx-9070-gre-12g"].samples == [25890]  # 裝機價 not mixed in
    assert s["gpu-rx-9070-gre-12g"].bundle_offer() == (19990, "裝機價")
    assert s["hdd-tb"].samples == [899.5]  # 裝機版 kept, its 搭機價 listing left out


def test_hdd_takes_only_the_internal_hdd_category():
    items = [
        item(1, "2.5/3.5 傳統內接硬碟HDD", 3000, name="WD 藍標 4TB 3.5吋 5400轉"),
        item(2, "USB週邊｜硬碟座｜讀卡機", 890, name="｛伽利略 35C-U3B｝【雙尺寸/USB5G】支援20TB硬碟"),
        item(3, "USB週邊｜硬碟座｜讀卡機", 590, name="｛CyberSLIM S1-DS6G｝【雙尺寸/1Bay】支援20TB"),
        item(4, "隨身碟｜隨身硬碟｜記憶卡", 2390, name="WD Elements 4TB 外接硬碟"),
        item(5, "網路NAS｜網路IPCAM", 9990, name="Toshiba 16TB【NAS碟】｛MN11ACA16TS｝"),
    ]
    assert market.unit_series(items)["hdd-tb"].samples == [750]


@pytest.mark.parametrize("cat, group", [
    ("記憶體 RAM", "dram"), ("固態硬碟 M.2｜SSD", "ssd"), ("傳統內接硬碟HDD", "hdd"),
    ("2.5/3.5 傳統內接硬碟HDD", "hdd"), ("USB週邊｜硬碟座｜讀卡機", None),
    ("隨身碟｜隨身硬碟｜記憶卡", None), ("網路NAS｜網路IPCAM", None),
    ("外接硬碟 隨身碟", None), ("顯示卡VGA", "gpu"), ("處理器 CPU", "cpu"), ("主機板 MB", None),
])
def test_unit_group(cat, group):
    assert market.unit_group(cat) == group


# -- files and CLI ----------------------------------------------------------------

def test_run_writes_files_once_per_fetch(tmp_path, latest0, monkeypatch):
    d = tmp_path / "data"
    d.mkdir()
    (d / "latest.json").write_text(json.dumps(latest0, ensure_ascii=False), encoding="utf-8")
    res = market.run(d)
    assert res.processed and res.changed
    chain = (d / "index" / "chain.csv").read_text(encoding="utf-8").splitlines()
    assert chain[0] == "ts,category,matched,ratio,index,up,down,added,removed"
    assert len(chain) == 1 + len(latest0["categories"])
    # first fetch: nothing to compare with, so the move counts are empty
    assert all(l.endswith(",0,,100.0000,,,,") for l in chain[1:])
    unit = (d / "index" / "unit.csv").read_text(encoding="utf-8").splitlines()
    assert unit[0] == "ts,series,value,n,kind,bundle_min,bundle_kind,idx" and len(unit) > 30
    meta = json.loads((d / "index" / "series.json").read_text(encoding="utf-8"))
    assert meta["dram-ddr5-16gx2"] == {"label": "DDR5 16G×2 套條", "group": "dram", "unit": "NT$", "stat": "median"}

    # next fetch: RAM -5%
    nxt = copy.deepcopy(latest0)
    nxt["fetched_at"] = T1
    for it in nxt["items"]:
        if it["category"].startswith("記憶體"):
            it["price"] = round(it["price"] * 0.95)
    (d / "latest.json").write_text(json.dumps(nxt, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    assert market.main(["--data-dir", str(d)]) == 0
    assert "market_changed=true" in out.read_text()
    rows = [l.split(",") for l in (d / "index" / "chain.csv").read_text().splitlines()[1:] if l.startswith(T1)]
    ram = next(r for r in rows if r[1] == "ram")
    assert float(ram[4]) == pytest.approx(95, abs=0.05)
    assert next(r for r in rows if r[1] == "cpu")[4] == "100.0000"

    # same fetch again (update wrote nothing): no change
    out.write_text("")
    assert market.main(["--data-dir", str(d)]) == 0
    assert "market_changed=false" in out.read_text()
    assert market.main(["--data-dir", str(tmp_path / "nope")]) == 1


def test_half_finished_period_is_replaced_not_duplicated(tmp_path, latest0):
    d = tmp_path
    (d / "latest.json").write_text(json.dumps(latest0, ensure_ascii=False), encoding="utf-8")
    market.run(d)
    (d / "index" / "state.json").unlink()  # as if the run died before writing state
    market.run(d)
    chain = (d / "index" / "chain.csv").read_text().splitlines()
    assert len(chain) == 1 + len(latest0["categories"])


OLD_CHAIN = (
    "ts,category,matched,ratio,index\n"
    f"{T0},ram,0,,100.0000\n"
)


def test_old_chain_csv_without_move_columns(tmp_path):
    """A chain.csv from before v0.9.0: header widened, old rows kept byte for byte."""
    d = tmp_path
    (d / "index").mkdir()
    (d / "index" / "chain.csv").write_text(OLD_CHAIN, encoding="utf-8")
    first = market.compute(doc(T0, [item(i) for i in range(6)]), None)
    (d / "index" / "state.json").write_text(json.dumps(first.state), encoding="utf-8")
    nxt = [item(i, price=1100 if i < 4 else 1000) for i in range(6)] + [item(50)]
    (d / "latest.json").write_text(json.dumps(doc(T1, nxt), ensure_ascii=False), encoding="utf-8")
    (d / "items.json").write_text(json.dumps({it["id"]: {"category": it["category"]} for it in nxt}),
                                  encoding="utf-8")
    (d / "categories.json").write_text(json.dumps({"記憶體 RAM": "ram"}), encoding="utf-8")
    market.run(d)
    lines = (d / "index" / "chain.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == ",".join(market.CHAIN_HEADER)
    assert lines[1] == f"{T0},ram,0,,100.0000"  # untouched, the new columns are just missing
    ratio = 1.1 ** (4 / 6)
    assert lines[2] == f"{T1},ram,6,{ratio:.6f},{100 * ratio:.4f},4,0,1,0"


def test_old_unit_csv_and_state_without_new_columns(tmp_path):
    """Files from before v0.10.0: columns are added, the old rows stay as they are."""
    d = tmp_path
    (d / "index").mkdir()
    old = f"ts,series,value,n\n{T0},cpu-ryzen-5-9600x,8150,1\n"
    (d / "index" / "unit.csv").write_text(old, encoding="utf-8")
    (d / "index" / "state.json").write_text(json.dumps(
        {"fetched_at": T0, "chain": {"cpu": 100}, "unit": {"cpu-ryzen-5-9600x": [8150, 1]}, "prices": {"id1": 8150}}),
        encoding="utf-8")
    (d / "latest.json").write_text(json.dumps(doc(T1, [cpu(1, 7335, "｛AMD R5 9600X｝代理盒裝")], CPU_CATS)),
                                   encoding="utf-8")
    market.run(d)
    lines = (d / "index" / "unit.csv").read_text(encoding="utf-8").splitlines()
    assert lines == [",".join(market.UNIT_HEADER), f"{T0},cpu-ryzen-5-9600x,8150,1",
                     f"{T1},cpu-ryzen-5-9600x,7335,1,,,,100.00"]


def test_incompatible_chain_header_is_refused(tmp_path):
    (tmp_path / "index").mkdir()
    (tmp_path / "index" / "chain.csv").write_text("ts,something,else\n", encoding="utf-8")
    (tmp_path / "latest.json").write_text(json.dumps(doc(T0, [item(i) for i in range(6)])), encoding="utf-8")
    with pytest.raises(market.DataError):
        market.run(tmp_path)


# -- C. movers -----------------------------------------------------------------------

def test_movers_compare_with_the_price_seven_days_ago(tmp_path):
    now = "2026-12-22T10:00:00+08:00"
    (tmp_path / "ram.csv").write_text(
        "ts,id,price\n"
        "2026-12-01T10:00:00+08:00,id1,1000\n2026-12-10T10:00:00+08:00,id1,900\n"   # 900 a week ago
        "2026-12-16T10:00:00+08:00,id1,950\n2026-12-18T10:00:00+08:00,id1,810\n"
        "2026-12-01T10:00:00+08:00,id2,500\n2026-12-14T10:00:00+08:00,id2,400\n"    # older than a week
        "2026-12-19T10:00:00+08:00,id3,2000\n2026-12-20T10:00:00+08:00,id3,2200\n"  # first seen this week
        "2026-12-01T10:00:00+08:00,id4,700\n2026-12-17T10:00:00+08:00,id4,600\n"
        "2026-12-18T10:00:00+08:00,id4,700\n"                                       # back to where it was
        "2026-12-01T10:00:00+08:00,id5,9000\n2026-12-22T10:00:00+08:00,id5,900\n"
        "2026-12-01T10:00:00+08:00,id6,100\n2026-12-20T10:00:00+08:00,id6,50\n",     # delisted
        encoding="utf-8")
    latest = doc(now, [item(1, price=810, name="A ~任搭價~"), item(2, price=400), item(3, price=2200), item(4, price=700),
                       item(5, price=900, flags=["suspect"])])
    got = market.movers(latest, market.read_prices(tmp_path))
    assert (got["as_of"], got["days"], got["categories"]) == (now, 7, [{"name": "記憶體 RAM", "slug": "ram", "count": None}])
    assert got["items"] == [
        {"id": "id1", "name": "A ~任搭價~", "category": "ram", "kind": "任搭價", "from": 900, "to": 810, "pct": -0.1,
         "at": "2026-12-18T10:00:00+08:00"},
        {"id": "id3", "name": "item 3", "category": "ram", "kind": "", "from": 2000, "to": 2200, "pct": 0.1,
         "at": "2026-12-20T10:00:00+08:00"},
    ]
    assert market.read_prices(tmp_path)["id2"][0] == (datetime.fromisoformat("2026-12-01T10:00:00+08:00"), 500)


def test_run_writes_movers(tmp_path, latest0):
    (tmp_path / "latest.json").write_text(json.dumps(latest0, ensure_ascii=False), encoding="utf-8")
    market.run(tmp_path)
    got = json.loads((tmp_path / "index" / "movers.json").read_text(encoding="utf-8"))
    assert got["as_of"] == T0 and got["items"] == [] and len(got["categories"]) == len(latest0["categories"])


def test_dry_run_writes_nothing(tmp_path, latest0):
    (tmp_path / "latest.json").write_text(json.dumps(latest0, ensure_ascii=False), encoding="utf-8")
    market.run(tmp_path, dry_run=True)
    assert not (tmp_path / "index").exists()
