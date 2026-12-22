import csv
import io
import json
from pathlib import Path

import pytest

from scraper import builds, update
from scraper.sources import coolpc

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "coolpc_trimmed.html"
NOW = "2026-12-11T18:17:00+08:00"


@pytest.fixture(scope="module")
def items() -> list[dict]:
    upd = update.build_update(update.State(), coolpc.parse_bytes(FIXTURE.read_bytes()), NOW)
    return upd.latest["items"]


@pytest.fixture(scope="module")
def my_build() -> builds.Build:
    return builds.load_builds(ROOT / "config" / "builds.yml")[0]


def part(b, name):
    return next(p for p in b.parts if p.part == name)


# -- config -------------------------------------------------------------------

def test_default_build_config(my_build):
    assert my_build.id == "my-2025"
    assert my_build.name == "我的 2025 主機"
    assert my_build.purchase_total == 38467
    assert [p.part for p in my_build.parts] == ["CPU", "主機板", "記憶體", "SSD", "顯示卡", "機殼", "電源", "散熱器"]
    assert all(p.rule.category is not None for p in my_build.parts)


def test_what_each_part_cost(my_build):
    paid = {p.part: p.purchase_price for p in my_build.parts}
    assert paid == {"CPU": 8050, "主機板": 3690, "記憶體": 3288, "SSD": 3380, "顯示卡": 13690,
                    "機殼": 2679, "電源": 3690, "散熱器": 2679}
    # only the sum of these two is known; it counts once
    assert (part(my_build, "機殼").purchase_with, part(my_build, "散熱器").purchase_with) == ("散熱器", "機殼")
    assert sum(paid.values()) - 2679 == my_build.purchase_total


TWO = ("- id: a\n  name: x\n  purchase_total: {total}\n  parts:\n"
       "    - {{part: a, label: b, match: c{a}}}\n    - {{part: d, label: e, match: f{d}}}\n")


@pytest.mark.parametrize("total, a, d, msg", [
    (300, ", purchase_price: 0", "", "purchase_price 必須是正數"),
    (300, ", purchase_price: true", "", "purchase_price 必須是正數"),
    (300, ", purchase_price: 100", ", purchase_price: 100", "加起來是 200"),
    (300, ", purchase_price: 300, purchase_with: d", ", purchase_price: 300", "互相指到"),
    (300, ", purchase_price: 300, purchase_with: x", "", "互相指到"),
    (300, ", purchase_price: 300, purchase_with: a", "", "互相指到"),
    (300, ", purchase_price: 300, purchase_with: d", ", purchase_price: 200, purchase_with: a", "互相指到"),
])
def test_bad_purchase_prices(tmp_path, total, a, d, msg):
    p = tmp_path / "b.yml"
    p.write_text(TWO.format(total=total, a=a, d=d), encoding="utf-8")
    with pytest.raises(builds.ConfigError, match=msg):
        builds.load_builds(p)


@pytest.mark.parametrize("a, d", [
    ("", ""),
    (", purchase_price: 100", ""),                              # the others are not known: nothing to add up
    (", purchase_price: 100", ", purchase_price: 200"),
    (", purchase_price: 300, purchase_with: d", ", purchase_price: 300, purchase_with: a"),
])
def test_good_purchase_prices(tmp_path, a, d):
    p = tmp_path / "b.yml"
    p.write_text(TWO.format(total=300, a=a, d=d), encoding="utf-8")
    assert builds.load_builds(p)[0].purchase_total == 300


def test_quote_carries_purchase_prices(tmp_path, items):
    p = tmp_path / "b.yml"
    p.write_text("- id: a\n  name: x\n  parts:\n"
                 "    - {part: CPU, label: 9600X, match: 9600X, purchase_price: 8050}\n"
                 "    - {part: 沒有的, label: 沒有, match: 絕對沒有這個, purchase_price: 100}\n"
                 "    - {part: 沒寫的, label: 9600X, match: 9600X}\n", encoding="utf-8")
    q = builds.quote(builds.load_builds(p)[0], items)
    assert [x.get("purchase_price") for x in q["parts"]] == [8050, 100, None]
    assert "purchase_price" not in q["parts"][2] and "purchase_with" not in q["parts"][0]


@pytest.mark.parametrize("text, msg", [
    ("- name: x\n  parts: [{part: a, label: b, match: c}]\n", "id"),
    ("- id: Bad_ID\n  name: x\n  parts: [{part: a, label: b, match: c}]\n", "小寫"),
    ("- id: a\n  name: x\n  parts: []\n", "parts"),
    ("- id: a\n  name: x\n  parts: [{part: a, label: b}]\n", "擇一"),
    ("- id: a\n  name: x\n  parts: [{part: a, match: c}]\n", "label"),
    ("- id: a\n  name: x\n  purchase_total: 0\n  parts: [{part: a, label: b, match: c}]\n", "purchase_total"),
    ("- id: a\n  name: x\n  parts: [{part: a, label: b, match: c, qty: 0}]\n", "qty"),
    ("- id: a\n  name: x\n  parts: [{part: a, label: b, match: c}]\n"
     "- id: a\n  name: y\n  parts: [{part: a, label: b, match: c}]\n", "重複"),
])
def test_bad_config(tmp_path, text, msg):
    p = tmp_path / "b.yml"
    p.write_text(text, encoding="utf-8")
    with pytest.raises(builds.ConfigError, match=msg):
        builds.load_builds(p)


# -- matching against real fixture names --------------------------------------

def test_parts_in_fixture_match_the_right_item(my_build, items):
    cpu = part(my_build, "CPU").rule.find(items)
    assert cpu and "9600X" in cpu[0]["name"] and all("9600X" in i["name"] for i in cpu)

    ram = part(my_build, "記憶體").rule.find(items)
    assert [i["name"] for i in ram] == ["｛金士頓 32GB(雙通16GB*2) DDR5-6000/CL30 FURY Beast｝黑 (獸獵者)"]

    ssd = part(my_build, "SSD").rule.find(items)
    assert [i["name"].split("｝")[0] for i in ssd] == ["｛金士頓 NV3 2TB"]  # not NV3SM, not 1TB/4TB


@pytest.mark.parametrize("name, category, part_name", [
    # hand-written in coolpc's naming style (these categories are not in the fixture)
    ("華碩 TUF GAMING B650M-AYW WIFI(M-ATX/1H1P/Realtek 2.5G/Wi-Fi 6)", "主機板 MB", "主機板"),
    ("華碩 DUAL-RTX4060TI-O8G-EVO(2565MHz/22.7cm/三年保)", "顯示卡VGA", "顯示卡"),
    ("華碩 A31 PLUS 黑 顯卡長40/CPU高16.5/ATX", "機殼 CASE", "機殼"),
    ("銀欣 HELA 1200R 白金(1200W) 雙8/全模組/ATX3.1", "電源供應器", "電源"),
    ("利民 Thermalright Burst Assassin 120 SE(BA120 SE)/單塔6導管", "散熱器｜散熱墊｜散熱膏", "散熱器"),
])
def test_part_rules_accept_typical_names(my_build, name, category, part_name):
    it = {"id": "x", "name": name, "category": category, "group": "", "price": 1}
    assert part(my_build, part_name).rule.matches(it)


def test_ram_rule_rejects_rgb_and_other_speeds(my_build):
    rule = part(my_build, "記憶體").rule
    base = {"id": "x", "category": "記憶體 RAM", "group": "", "price": 1}
    assert not rule.matches(dict(base, name="｛金士頓 32GB(雙通16GB*2) DDR5-6000/CL30 FURY Beast RGB｝黑"))
    assert not rule.matches(dict(base, name="｛金士頓 32GB(雙通16GB*2) DDR5-5600/CL36 FURY Beast｝黑"))
    assert rule.matches(dict(base, name="金士頓 FURY Beast KF560C30BBEK2-32"))


# -- quoting ------------------------------------------------------------------

def test_quote_with_missing_parts_lists_closest_alternatives(my_build, items):
    without_nv3 = [i for i in items if "NV3 2TB" not in i["name"]]
    q = builds.quote(my_build, without_nv3)
    by_part = {p["part"]: p for p in q["parts"]}
    assert by_part["CPU"]["found"] and by_part["CPU"]["subtotal"] == by_part["CPU"]["item"]["price"]
    ssd = by_part["SSD"]
    assert ssd["found"] is False and ssd["item"] is None
    alts = ssd["alternatives"]
    assert len(alts) == 3
    assert all(a["category"].startswith("固態硬碟") for a in alts)
    assert any("NV3" in a["name"] for a in alts)
    # categories that are not in the fixture: missing with no alternatives
    assert by_part["顯示卡"]["found"] is False and by_part["顯示卡"]["alternatives"] == []

    assert q["complete"] is False
    assert q["parts_found"] == 2 and q["parts_total"] == 8
    assert q["total"] == by_part["CPU"]["subtotal"] + by_part["記憶體"]["subtotal"]
    # incomplete: a partial total must not be compared with the full purchase price
    assert q["diff"] is None and q["pct"] is None
    assert q["missing"] == ["主機板", "SSD", "顯示卡", "機殼", "電源", "散熱器"]
    assert builds.summary(q) == (f"已找到 2/8 項，合計 ${q['total']:,}"
                                 "（缺：主機板、SSD、顯示卡、機殼、電源、散熱器，無法與當初比較）")


def test_quote_complete_uses_cheapest_and_qty():
    b = builds.Build(id="t", name="t", purchase_total=1000, parts=[
        builds.Part(part="RAM", label="x", qty=2, rule=builds.Rule.from_dict({"match": "ram"})),
    ])
    its = [{"id": "a", "name": "RAM A", "category": "c", "group": "", "price": 300},
           {"id": "b", "name": "RAM B", "category": "c", "group": "", "price": 250}]
    q = builds.quote(b, its)
    assert q["complete"] and q["total"] == 500 and q["parts"][0]["item"]["id"] == "b"
    assert q["parts"][0]["matches"] == 2
    assert (q["diff"], q["pct"]) == (-500, -0.5)
    assert q["missing"] == []
    assert builds.summary(q) == "$500，比當初 -500（-50.0%）"


def test_quote_incomplete_has_no_diff_even_if_total_is_lower():
    b = builds.Build(id="t", name="t", purchase_total=42000, parts=[
        builds.Part(part="CPU", label="x", rule=builds.Rule.from_dict({"match": "cpu"})),
        builds.Part(part="顯示卡", label="RTX 5070", rule=builds.Rule.from_dict({"match": "rtx"})),
        builds.Part(part="電源", label="850W", rule=builds.Rule.from_dict({"match": "850w"})),
    ])
    q = builds.quote(b, [{"id": "a", "name": "CPU A", "category": "c", "group": "", "price": 9000}])
    assert q["complete"] is False and q["total"] == 9000
    assert (q["diff"], q["pct"]) == (None, None)
    assert q["missing"] == ["顯示卡", "電源"]
    assert builds.summary(q) == "已找到 1/3 項，合計 $9,000（缺：顯示卡、電源，無法與當初比較）"
    b.purchase_total = None
    assert builds.summary(builds.quote(b, [])) == "已找到 0/3 項，合計 $0（缺：CPU、顯示卡、電源）"


def _item(i, name, price, category="c", **kw):
    return {"id": i, "name": name, "category": category, "group": "", "price": price, **kw}


def test_build_parts_count_bundle_prices_by_default(tmp_path, items):
    """12/16: 9600X became 任搭價 and the page said it was no longer sold."""
    p = tmp_path / "b.yml"
    p.write_text("- id: t\n  name: t\n  parts:\n"
                 "    - {part: CPU, label: R5 5600X, match: R5 5600X}\n"
                 "    - {part: CPU2, label: R5 5600X, match: R5 5600X, include_bundle: false}\n", encoding="utf-8")
    q = builds.quote(builds.load_builds(p)[0], items)
    assert [(x["subtotal"], x["item"]["kind"]) for x in q["parts"]] == [(3990, "搭機價"), (4890, "")]


def _build_with_fallback():
    return builds.Build(id="t", name="t", purchase_total=20000, parts=[
        builds.Part(part="CPU", label="CPU", rule=builds.Rule.from_dict({"match": "cpu"})),
        builds.Part(part="顯示卡", label="RTX 4060 Ti", rule=builds.Rule.from_dict({"match": "4060"}),
                    fallback=builds.Fallback("RTX 5060 Ti 最低價", builds.Rule.from_dict({"match": "5060"}))),
    ])


def test_fallback_is_used_only_when_the_part_is_gone():
    b = _build_with_fallback()
    its = [_item("a", "CPU A", 8000, our_prev_price=9000, changed_at=NOW), _item("b", "RTX 4060 Ti", 15000),
           _item("c", "RTX 5060 Ti X", 19000), _item("d", "RTX 5060 Ti Y", 18000)]
    q = builds.quote(b, its)
    assert (q["total"], q["substitutes"], q["complete"]) == (23000, 0, True)
    assert q["parts"][0]["item"]["prev"] == 9000 and q["parts"][0]["item"]["at"] == NOW

    q = builds.quote(b, [i for i in its if i["id"] != "b"], q, NOW)
    gpu = q["parts"][1]
    assert (gpu["found"], gpu["substitute"], gpu["substitute_label"], gpu["item"]["id"]) == (
        True, True, "RTX 5060 Ti 最低價", "d")
    assert gpu["last"] == {"name": "RTX 4060 Ti", "price": 15000, "at": NOW}
    # complete, so it can be compared, but the summary says what was replaced
    assert (q["total"], q["substitutes"], q["complete"], q["diff"], q["missing"]) == (26000, 1, True, 6000, [])
    assert builds.summary(q) == "$26,000，比當初 +6,000（+30.0%），含 1 項替代品（顯示卡）"

    # still gone next time: the last known price is carried over, not replaced by the substitute's
    later = builds.quote(b, [its[0]], q, "2026-12-13T10:00:00+08:00")
    assert later["parts"][1]["found"] is False and later["parts"][1]["last"]["at"] == NOW
    assert (later["complete"], later["missing"], later["diff"]) == (False, ["顯示卡"], None)


def test_bad_fallback_is_reported(tmp_path):
    p = tmp_path / "b.yml"
    for fb, msg in (("{match: x}", "fallback.*label"), ("{label: x}", "fallback.*擇一")):
        p.write_text(f"- id: a\n  name: x\n  parts: [{{part: a, label: b, match: c, fallback: {fb}}}]\n",
                     encoding="utf-8")
        with pytest.raises(builds.ConfigError, match=msg):
            builds.load_builds(p)


@pytest.mark.parametrize("name, ok", [
    ("｛INNO3D RTX5060Ti 8GB TWIN X2｝2572MHz/25cm/註四年/雙風扇", True),
    ("｛華碩 DUAL-RTX5060TI-O8G｝2565MHz", True),
    ("｛微星 RTX5060Ti 16G VENTUS 2X OC｝2572MHz", False),
    ("｛技嘉 RTX5060 WINDFORCE OC 8G｝2512MHz", False),
    ("｛技嘉 AORUS RTX5060Ti AI BOX｝2572MHz/外接式顯示卡/Thunderbolt 5隨插即用", False),
])
def test_default_gpu_fallback_rule(my_build, name, ok):
    assert part(my_build, "顯示卡").fallback.rule.matches(_item("x", name, 1, "顯示卡VGA")) is ok


def test_closest_prefers_same_family_and_price():
    """9600X missing used to suggest a NT$143,250 Threadripper."""
    pool = [_item("tr", "｛AMD Ryzen TR PRO 9975WX｝代理盒裝【32核/64緒】4.0G(↑5.4G)350W/128M/4nm", 143250),
            _item("r5", "｛AMD R5 8600G盒｝代理盒裝【6核/12緒】4.3G(↑5.0G)65W /帶內顯", 6550),
            _item("r5b", "｛AMD R5 3400G｝代理盒裝【4核/8緒】3.7G(↑4.2G)65W/12nm/帶內顯", 2090),
            _item("i5", "｛Intel i5-14400｝【10核/16緒】2.5GHz(↑4.7G) /20M", 5990)]
    got = [i["id"] for i in builds.closest("AMD Ryzen 5 9600X", builds.Rule.from_dict({"match": "x"}), pool,
                                           ref_price=7250)]
    assert got == ["r5", "r5b", "i5"]


# -- history ------------------------------------------------------------------

def test_history_one_row_per_build_per_day():
    q = [{"id": "my-2025", "total": 100, "parts_found": 8, "parts_total": 8}]
    h = builds.update_history("", "2026-12-11", q)
    q[0]["total"] = 90
    h = builds.update_history(h, "2026-12-11", q)   # same day: replaced
    q[0]["total"] = 80
    h = builds.update_history(h, "2026-12-12", q)   # next day: appended
    rows = list(csv.DictReader(io.StringIO(h)))
    assert [(r["date"], r["total"]) for r in rows] == [("2026-12-11", "90"), ("2026-12-12", "80")]
    assert h.splitlines()[0] == "date,build,total,parts_found,parts_total,complete,substitutes"
    assert {r["complete"] for r in rows} == {"true"}


def test_history_marks_incomplete_days_and_migrates_old_rows():
    old = ("date,build,total,parts_found,parts_total\n"
           "2026-12-09,my-2025,42500,8,8\n"
           "2026-12-10,my-2025,30000,6,8\n")
    q = [{"id": "my-2025", "total": 35000, "parts_found": 7, "parts_total": 8}]
    h = builds.update_history(old, "2026-12-11", q)
    rows = list(csv.DictReader(io.StringIO(h)))
    assert [(r["date"], r["complete"], r["substitutes"]) for r in rows] == [
        ("2026-12-09", "true", "0"), ("2026-12-10", "false", "0"), ("2026-12-11", "false", "0")]


def test_run_writes_files_and_reports_change(tmp_path, items, monkeypatch):
    d = tmp_path / "data"
    d.mkdir()
    (d / "latest.json").write_text(json.dumps({"fetched_at": NOW, "items": items}), encoding="utf-8")
    cfg = ROOT / "config" / "builds.yml"
    quotes, changed = builds.run(d, cfg, NOW)
    assert changed
    doc = json.loads((d / "builds.json").read_text(encoding="utf-8"))
    assert doc["prices_at"] == NOW and doc["builds"][0]["id"] == "my-2025"
    assert (d / "builds_history.csv").read_text().splitlines()[1].startswith("2026-12-11,my-2025,")
    # same data again: nothing changes
    _, changed = builds.run(d, cfg, "2026-12-11T20:00:00+08:00")
    assert not changed

    out = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    assert builds.main(["--data-dir", str(d), "--builds", str(cfg), "--now", "2026-12-12T10:17:00+08:00"]) == 0
    assert "builds_changed=true" in out.read_text()  # new day -> new history row
    assert builds.main(["--data-dir", str(tmp_path / "nope"), "--builds", str(cfg)]) == 1


def test_dry_run_writes_nothing(tmp_path, items):
    d = tmp_path
    (d / "latest.json").write_text(json.dumps({"items": items}), encoding="utf-8")
    builds.run(d, ROOT / "config" / "builds.yml", NOW, dry_run=True)
    assert not (d / "builds.json").exists()
