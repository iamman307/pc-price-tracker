"""Edited names: which ones continue the old history (scraper.link).

All names are real coolpc listings from 2026-12.
"""

import pytest

from scraper.link import find_links


def listing(i, name, price=1000, category="c"):
    return {"id": i, "name": name, "category": category, "price": price}


def linked(old, new, p0=1000, p1=1000):
    return [(l.old["id"], l.new["id"], l.reason) for l in find_links([listing("a", old, p0)], [listing("b", new, p1)])]


@pytest.mark.parametrize("old, new", [
    # 12/15: coolpc reworded every CPU
    ("｛AMD R5 9600X｝代理盒裝【6核/12緒】3.9G(↑5.4G)65W /具RDNA內顯",
     "｛AMD R5 9600X｝代理盒裝【6核/12緒】3.9G(↑5.4G)65W /帶內顯"),
    ("｛AMD R5 9600X｝代理盒裝【6核/12緒】3.9G(↑5.4G)65W /帶內顯",
     "｛AMD R5 9600X｝代理盒裝【6核/12緒】3.9G(↑5.4G)65W /帶內顯~任搭價~"),
    ("｛Intel i5-14400｝【10核/16緒】2.5GHz(↑4.7G) /20M /UHD730 /65W 【代理盒裝】",
     "｛Intel i5-14400｝【10核/16緒】2.5GHz(↑4.7G) /20M /帶內顯 /65W 【代理盒裝】"),
    ("｛Intel Core Ultra 9 285K｝【24核】3.7G(↑5.7G) /36M /內顯Xe-core /無風扇【代理盒裝】",
     "｛Intel Core Ultra 9 285K｝【24核】3.7G(↑5.7G) /36M /帶內顯.K版無扇【代理盒裝】"),
    ("｛AMD Ryzen TR 9980X盒｝【64核/128緒】3.2G(↑5.4G)350W /256M /4nm",
     "｛AMD Ryzen TR 9980X盒｝代理盒裝【64核/128緒】3.2G(↑5.4G)350W/256M/4nm"),
    ("Seagate 4TB【新梭魚】(256M/5400轉/3年保)｛ST4000DM004｝【限搭機】",
     "Seagate 4TB【新梭魚】(256M/5400轉/3年保)｛ST4000DM004｝【少量到貨】"),
    ("｛AOC CU34G4｝〈2H1P/VA/曲面/1500R/180Hz/HDR10〉", "｛AOC CU34G4｝〈2H1P/VA/曲面/1500R/180Hz/HDR10〉可升降"),
    ("華碩 TUF i5-14450HX/RTX5050/16G/512G/16吋 極曜黑｛FX610JH-0031D14450HX｝",
     "華碩 TUF i5-14450HX/RTX5050/16G/512G/16吋 極曜黑｛FX610JH-0031D14450HX｝12/20止"),
    # no closing bracket: the text after the model differs, the letter/digit tokens do not
    ("｛WD 黑標 SN8100 2TB/Gen5 PCIe 5.0/讀14900/寫14000/TLC【五年保】",
     "｛WD 黑標 SN8100 2TB/Gen5 PCIe 5.0/讀14900/寫14000/TLC"),
])
def test_same_product_is_linked(old, new):
    assert [x[:2] for x in linked(old, new)] == [("a", "b")]
    assert [x[:2] for x in linked(new, old)] == [("a", "b")]


@pytest.mark.parametrize("old, new", [
    # another colour
    ("｛華碩 PRIME-RX9070XT-O16G-WHITE｝3030MHz/32cm/三風扇/五年保/白", "｛華碩 PRIME-RX9070XT-O16G｝3030MHz/32cm/三風扇/五年保"),
    ("｛曜越 CAPO X 黑 雙系統機殼｝顯卡42/U高18", "｛曜越 CAPO X 白 雙系統機殼｝顯卡42/U高18"),
    # another model
    ("【主機搭購】｛三星 Odyssey G5 S32CG552EC｝〈1H1P/VA曲面/1000R/165Hz/HDR10〉",
     "【主機搭購】｛三星 Odyssey G5 S32HG552EC｝〈1H1P/VA曲面/1000R/180Hz/HDR10〉"),
    ("GIGABYTE AI TOP ATOM G4 GB10 / 128G / Gen4 2TB SSD", "GIGABYTE AI TOP ATOM G5 GB10 / 128G / Gen5 4TB SSD"),
    ("【加購優惠】買 MSI CUBI 5 1MA 準系統 加購 美光 NB 16G D4-3200 (一台限購1)",
     "【加購優惠】買 MSI CUBI 5 1MA 準系統 加購 UMAX NB 16G D4-3200 (一台限購1)"),
    # damaged box, display unit
    ("｛三星 Odyssey G8 S32FG812SC｝〈2H1P/OLED/240Hz/HDR400/HDMI 2.1〉可升降旋轉",
     "｛三星 Odyssey G8 S32FG812SC｝〈2H1P/OLED/240Hz/HDMI 2.1〉可升降旋轉 外箱微損"),
    ("Acer Aspire Lite Ultra7-155U/16G/512G/17.3吋/銀｛AL17-52P-78QF｝",
     "【展示品】Acer Aspire Lite Ultra7-155U/16G/512G/17.3吋/銀｛AL17-52P-78QF｝省3100"),
    # same model name, other capacity / key switch / size
    ("｛金士頓 FURY Beast｝DDR5-6000 單條16GB", "｛金士頓 FURY Beast｝DDR5-6000 單條32GB"),
    ("｛Irocks K107R｝三模機械式鍵盤(黑色)/矮青軸/中文/Rgb", "｛Irocks K107R｝三模機械式鍵盤(黑色)/奶茶軸/中文/Rgb"),
    ("｛Irocks K107R｝三模機械式鍵盤(黑色)/茶軸/中文/Rgb", "｛Irocks K107R｝三模機械式鍵盤(黑色)/茶軸/英文/Rgb"),
    ("｛Razer 重裝甲蟲 V3｝滑鼠墊 L", "｛Razer 重裝甲蟲 V3｝滑鼠墊 XL"),
    # nothing but a generic word in common
    ("USB 集線器", "USB 延長線"),
])
def test_other_product_is_not_linked(old, new):
    assert linked(old, new) == []
    assert linked(new, old) == []


def test_large_price_move_and_other_category_are_not_linked():
    a, b = "｛AMD R5 9600X｝代理盒裝 /具內顯", "｛AMD R5 9600X｝代理盒裝 /帶內顯"
    assert linked(a, b, 1000, 1500) and linked(a, b, 1000, 450)
    assert linked(a, b, 1000, 1700) == [] and linked(a, b, 1000, 390) == []
    assert find_links([listing("a", a, category="x")], [listing("b", b, category="y")]) == []


def test_several_candidates_need_a_clear_winner():
    # 12/18: six keyboards lost "贈雙層玻璃杯" at once; same model, told apart by the rest of the name
    name = "｛Irocks K107R｝三模機械式鍵盤({c})/有線/無線/藍芽/插拔軸/{s}/中文/Rgb"
    kinds = [(c, s) for c in ("黑色", "白色", "海灣藍") for s in ("矮青軸", "莓紅軸", "奶茶軸")]
    gone = [listing(f"o{n}", name.format(c=c, s=s) + "贈雙層玻璃杯", 3290) for n, (c, s) in enumerate(kinds)]
    came = [listing(f"n{n}", name.format(c=c, s=s), 3290) for n, (c, s) in enumerate(kinds)]
    got = {(l.old["id"][1:], l.new["id"][1:]) for l in find_links(gone, came)}
    assert got == {(str(n), str(n)) for n in range(9)}

    # two equally good candidates: do not guess
    old = [listing("a", "｛某牌 X100｝標準版 一", 100)]
    new = [listing("b", "｛某牌 X100｝標準版 二", 100), listing("c", "｛某牌 X100｝標準版 三", 100)]
    assert find_links(old, new) == []


def test_bundle_listing_does_not_take_over_the_plain_one():
    # 12/15: 5600X had a plain and a 搭機價 listing; one reworded listing remained
    gone = [listing("plain", "｛AMD R5 5600X MPK｝(含風扇)【6核/12緒】3.7G(↑4.6G)代理商三年保", 4890),
            listing("bundle", "｛AMD R5 5600X MPK｝(含風扇)【6核/12緒】3.7G(↑4.6G)代理商三年保~搭機價~", 3990)]
    came = [listing("new", "｛AMD R5 5600X MPK｝代理散裝含風扇【6核/12緒】3.7G(↑4.6G)/無內顯", 3990)]
    assert [(l.old["id"], l.new["id"]) for l in find_links(gone, came)] == [("plain", "new")]
