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
