import pytest

from scraper.match import Rule, RuleError

ITEMS = [
    {"id": "a", "name": "｛金士頓 32GB(雙通16GB＊2) DDR5-6000/CL30 FURY Beast｝黑", "category": "記憶體 RAM",
     "group": "桌上型記憶體 DDR5 雙通道", "price": 19000},
    {"id": "b", "name": "海盜船 VENGEANCE 32G(16G*2)DDR5-6000/CL36 灰", "category": "記憶體 RAM",
     "group": "桌上型記憶體 DDR5 雙通道", "price": 18190},
    {"id": "c", "name": "｛UMAX 16GB(雙通8GB*2) DDR5 5600｝/CL46", "category": "記憶體 RAM",
     "group": "桌上型記憶體 DDR5 雙通道", "price": 8200},
    {"id": "d", "name": "｛金士頓 NV3 2TB｝/Gen4 PCIe 4.0", "category": "固態硬碟 M.2｜SSD",
     "group": "M.2 PCIe 4.0 (Gen4) SSD固態硬碟", "price": 7888},
    {"id": "e", "name": "宏碁｛Acer RE100 2TB｝/2.5吋", "category": "固態硬碟 M.2｜SSD",
     "group": "2.5吋 SATA3 SSD固態硬碟", "price": 8490},
]


def test_id_or_match_exactly_one():
    with pytest.raises(RuleError):
        Rule.from_dict({})
    with pytest.raises(RuleError):
        Rule.from_dict({"id": "a", "match": "x"})
    with pytest.raises(RuleError, match="正規式"):
        Rule.from_dict({"match": "("})
    with pytest.raises(RuleError):
        Rule.from_dict({"match": "  "})


def test_match_is_nfkc_and_case_insensitive_and_sorted():
    r = Rule.from_dict({"match": r"ddr5.*16GB?\s*[*x×]\s*2|16GB?\s*[*x×]\s*2.*ddr5"})
    assert [i["id"] for i in r.find(ITEMS)] == ["b", "a"]  # fullwidth ＊ matches *, cheapest first


def test_category_and_group_narrowing():
    r = Rule.from_dict({"match": "2TB", "category": "固態硬碟", "group": r"M\.2"})
    assert [i["id"] for i in r.find(ITEMS)] == ["d"]
    assert [i["id"] for i in Rule.from_dict({"match": "2TB"}).find(ITEMS)] == ["d", "e"]


def test_id_rule():
    r = Rule.from_dict({"id": "c"})
    assert [i["id"] for i in r.find(ITEMS)] == ["c"]
    assert r.key == "id:c"
    assert Rule.from_dict({"match": "x", "category": "y"}).key == "match:x|category:y"


def test_missing_group_is_empty_string():
    r = Rule.from_dict({"match": "x", "group": "^$"})
    assert r.matches({"id": "z", "name": "x", "category": "c", "group": None, "price": 1})


# -- bundle-only prices (review on #4) ------------------------------------------
# Names copied from tests/fixtures/coolpc_trimmed.html (live page, 2026-12).

import json  # noqa: E402
from pathlib import Path  # noqa: E402

from scraper.match import bundle_label, is_bundle_price  # noqa: E402
from scraper.sources import coolpc  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "coolpc_trimmed.html"


@pytest.fixture(scope="module")
def page_items() -> list[dict]:
    r = coolpc.parse_bytes(FIXTURE.read_bytes())
    return [{"id": i.id, "name": i.name, "category": i.category, "group": i.group, "price": i.price}
            for i in r.items]


@pytest.mark.parametrize("name", [
    "｛AMD R5 5600X MPK｝(含風扇)【6核/12緒】3.7G(↑4.6G)代理商三年保~搭機價~",
    "｛AMD R5 8400F盒｝【6核/12緒】4.2G(↑4.7G)65W【任搭主機板】",
    "威剛 單條16GB DDR5-4000/CL32｛AD5U400016G-S｝~組裝價~",
    "美光 Micron Crucial｛BX500 1TB｝/2.5吋/讀540/寫500/TLC【三年保】限組裝~",
    "三星 Samsung｛9100 PRO 1TB｝含散熱片/PCIe 5.0 x4/讀14700/寫13300/TLC【五年保】~限整機~",
    "｛金士頓 SKC600 1024G｝/2.5吋/讀550/寫520/SMI/3D TLC【五年保】~搭機價~",
    # seen on the live page but not in the trimmed fixture
    "技嘉 B650M GAMING WIFI 限搭",
    "微星 RTX 5060 VENTUS 2X OC 8G 限搭機",
    "某品牌 ８ＧＢ ＤＤＲ４ ～組裝價～",   # fullwidth, NFKC
    "裝機價｛技嘉 RX9070GRE GAMING OC 12G｝2920MHz/29cm/三風扇/註冊五年保",
    "裝機價｛技嘉 RX9060XT GAMING OC ICE 16G｝3320MHz/28cm/三風扇/註五年/白",
    "Toshiba 2TB (128M/5400轉/3年保)｛DT02ABA200｝裝機版【搭機價】",
])
def test_bundle_price_names(name):
    assert is_bundle_price(name)


@pytest.mark.parametrize("name", [
    "｛AMD R5 5600X MPK｝(含風扇)【6核/12緒】3.7G(↑4.6G)代理商三年保",
    "｛AMD R5 8400F盒｝【6核/12緒】4.2G(↑4.7G)65W",
    "海盜船 VENGEANCE 32G(16G*2)DDR5-6000/CL36 灰",
    "華碩 TUF GAMING 機殼 (搭配電源)",
    # 裝機版 is a separate SKU (bulk/OEM disk), not a bundle price
    "Toshiba 2TB (128M/5400轉/3年保)｛DT02ABA200｝裝機版",
    "",
    None,
])
def test_not_bundle_price(name):
    assert not is_bundle_price(name)


def test_fixture_has_bundle_and_regular_price_for_same_cpu(page_items):
    r5 = Rule.from_dict({"match": r"R5 5600X", "category": "處理器"})
    assert [i["price"] for i in r5.find(page_items)] == [4890]   # 3990 ~搭機價~ skipped
    assert [i["price"] for i in Rule.from_dict(
        {"match": r"R5 5600X", "category": "處理器", "include_bundle": True}).find(page_items)] == [3990, 4890]

    r8 = Rule.from_dict({"match": r"8400F", "category": "處理器"})
    assert [i["price"] for i in r8.find(page_items)] == [4950]   # 4450【任搭主機板】skipped


def test_bundle_skipped_across_categories(page_items):
    pat = r"SKC600 1024G|BX500 1TB|9100 PRO 1TB|AD5U400016G"
    plain = Rule.from_dict({"match": pat}).find(page_items)
    assert plain and not any(is_bundle_price(i["name"]) for i in plain)
    both = Rule.from_dict({"match": pat, "include_bundle": True}).find(page_items)
    assert sorted(i["price"] for i in both if is_bundle_price(i["name"])) == [4500, 5499, 7550, 10499]
    assert len(both) == len(plain) + 4


def test_id_rule_keeps_bundle_item(page_items):
    bundle = next(i for i in page_items if "5600X" in i["name"] and i["price"] == 3990)
    assert Rule.from_dict({"id": bundle["id"]}).find(page_items) == [bundle]


def test_include_bundle_validation_and_key():
    with pytest.raises(RuleError, match="include_bundle"):
        Rule.from_dict({"match": "x", "include_bundle": "yes"})
    assert Rule.from_dict({"match": "x", "include_bundle": True}).key == "match:x|include_bundle"
    assert Rule.from_dict({"match": "x", "include_bundle": False}).key == "match:x"


LABELS = json.loads((Path(__file__).parent / "fixtures" / "bundle_labels.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", LABELS, ids=lambda c: f"{c['label']}-{c['name'][:12]}")
def test_bundle_labels(case):
    """The same file is checked against PT.bundleLabel in tests/js."""
    assert bundle_label(case["name"]) == case["label"]
    assert is_bundle_price(case["name"]) is (case["label"] is not None)


def test_extra_discount_notice_is_a_normal_price():
    # 14 cards and 6 boards were left out of the medians because of these words
    assert not is_bundle_price("｛技嘉 RTX5060 OC Low Profile 8G｝2512MHz *任搭優惠中")
    assert not is_bundle_price("｛微星 MPG X870I EDGE TI EVO WIFI｝*任搭到12/27止")
    assert is_bundle_price("限搭機｛技嘉 RTX5080 16G｝*任搭優惠中")  # the other words still count


def test_bundle_default_can_be_set_by_the_caller():
    d = {"match": "x"}
    assert Rule.from_dict(d).include_bundle is False
    assert Rule.from_dict(d, bundle_default=True).include_bundle is True
    assert Rule.from_dict({**d, "include_bundle": False}, bundle_default=True).include_bundle is False
