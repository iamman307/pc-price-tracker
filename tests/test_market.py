import copy
import json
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

def test_first_run_is_100_and_median_chains():
    items = [item(i) for i in range(7)]
    r0 = market.compute(doc(T0, items), None)
    assert [(x.category, x.matched, x.ratio, x.index) for x in r0.chain_rows] == [("ram", 0, None, 100.0)]
    # +10% on 4 of 7 items, one outlier +50%: median ratio = 1.1
    nxt = copy.deepcopy(items)
    for it in nxt[:3]:
        it["price"] = 1100
    nxt[3]["price"] = 1500
    r1 = market.compute(doc(T1, nxt), r0.state)
    row = r1.chain_rows[0]
    assert row.matched == 7 and row.ratio == pytest.approx(1.1) and row.index == pytest.approx(110)
    # next period chains onto 110
    nxt2 = copy.deepcopy(nxt)
    for it in nxt2:
        it["price"] = round(it["price"] * 0.9)
    r2 = market.compute(doc(T2, nxt2), r1.state)
    assert r2.chain_rows[0].index == pytest.approx(99, rel=1e-3)
    assert r2.state["chain"]["ram"] == pytest.approx(99, rel=1e-3)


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
    assert ram.csv().endswith(",6,1.000000,100.0000,2,1,2,1")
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


def test_unit_lines_are_change_only_and_mark_gone_series():
    cpu = lambda i, p, n: item(i, "處理器 CPU", p, name=n)
    r0 = market.compute(doc(T0, [cpu(1, 8150, "｛AMD R5 9600X｝代理盒裝"), cpu(2, 4890, "｛AMD R5 7500F MPK｝")],
                            (("處理器 CPU", "cpu"),)), None)
    assert sorted(l.split(",", 1)[1] for l in r0.unit_lines) == ["cpu-ryzen-5-7500f,4890,1", "cpu-ryzen-5-9600x,8150,1"]
    r1 = market.compute(doc(T1, [cpu(1, 7990, "｛AMD R5 9600X｝代理盒裝")], (("處理器 CPU", "cpu"),)), r0.state)
    assert [l.split(",", 1)[1] for l in r1.unit_lines] == ["cpu-ryzen-5-9600x,7990,1", "cpu-ryzen-5-7500f,,0"]
    r2 = market.compute(doc(T2, [cpu(1, 7990, "｛AMD R5 9600X｝代理盒裝")], (("處理器 CPU", "cpu"),)), r1.state)
    assert r2.unit_lines == []  # nothing changed, and "gone" is written once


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
    assert s["gpu-rx-9070-gre-12g"].samples == [25890]  # 裝機價 left out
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
    assert unit[0] == "ts,series,value,n" and len(unit) > 30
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
    assert lines[2] == f"{T1},ram,6,1.100000,110.0000,4,0,1,0"


def test_incompatible_chain_header_is_refused(tmp_path):
    (tmp_path / "index").mkdir()
    (tmp_path / "index" / "chain.csv").write_text("ts,something,else\n", encoding="utf-8")
    (tmp_path / "latest.json").write_text(json.dumps(doc(T0, [item(i) for i in range(6)])), encoding="utf-8")
    with pytest.raises(market.DataError):
        market.run(tmp_path)


def test_retire_gpu_series_without_vram():
    meta = {"gpu-rtx-5060": {"label": "RTX 5060"}, "gpu-rtx-5060-8g": {"label": "RTX 5060 8G"},
            "gpu-rx-9070-xt": {"label": "RX 9070 XT"}, "gpu-rtx-5060-ti-16g": {}, "cpu-ryzen-5-9600x": {}}
    out = market.retire_series(meta)
    assert out["gpu-rtx-5060"] == {"label": "RTX 5060", "retired": True}
    assert out["gpu-rx-9070-xt"]["retired"] is True
    assert not any(out[k].get("retired") for k in ("gpu-rtx-5060-8g", "gpu-rtx-5060-ti-16g", "cpu-ryzen-5-9600x"))


def test_dry_run_writes_nothing(tmp_path, latest0):
    (tmp_path / "latest.json").write_text(json.dumps(latest0, ensure_ascii=False), encoding="utf-8")
    market.run(tmp_path, dry_run=True)
    assert not (tmp_path / "index").exists()
