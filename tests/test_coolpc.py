from pathlib import Path

import pytest

from scraper import fetch
from scraper.sources import coolpc

FIXTURE = Path(__file__).parent / "fixtures" / "coolpc_trimmed.html"


@pytest.fixture(scope="module")
def raw() -> bytes:
    return FIXTURE.read_bytes()


@pytest.fixture(scope="module")
def result(raw) -> coolpc.ParseResult:
    return coolpc.parse_bytes(raw)


def by_name(result, needle):
    hits = [i for i in result.items if needle in i.name]
    assert hits, needle
    return hits


# -- Big5 decoding ------------------------------------------------------------

def test_fixture_is_big5_not_utf8(raw):
    with pytest.raises(UnicodeDecodeError):
        raw.decode("utf-8")
    text = coolpc.decode(raw)
    assert "記憶體 RAM" in text
    assert "�" not in text


def test_decode_uses_replace_on_bad_bytes():
    assert coolpc.decode(b"ok\xff") == "ok�"


# -- categories ---------------------------------------------------------------

def test_categories(result):
    assert [(c.index, c.name) for c in result.categories] == [
        (1, "品牌小主機、AIO｜VR虛擬"),
        (4, "處理器 CPU"),
        (6, "記憶體 RAM"),
        (7, "固態硬碟 M.2｜SSD"),
    ]


def test_item_counts_match_site_summary(result):
    # each SELECT starts with "共有商品 N 樣"; our count must equal N
    assert [c.item_count for c in result.categories] == [180, 36, 181, 150]
    assert len(result.items) == 547
    assert result.collapsed == 0
    assert all(t.startswith("共有商品") for t in result.skipped_unparsed)


def test_group_is_optgroup_label(result):
    it = by_name(result, "｛UMAX 單條32GB DDR5-4800｝/CL40")[0]
    assert it.category == "記憶體 RAM"
    assert it.group == "桌上型記憶體 DDR5 單條"


# -- disabled rows ------------------------------------------------------------

def test_disabled_rows_excluded(result):
    assert result.skipped_disabled == 75
    names = " ".join(i.name for i in result.items)
    assert "❤" not in names  # ❤ header rows
    assert "↪" not in names  # ↪ note rows
    assert "保固期間請完整留存原盒裝" not in names


def test_quantity_select_ignored(result):
    assert all(i.price > 10 for i in result.items)


# -- price & arrows -----------------------------------------------------------

def test_plain_price(result):
    it = by_name(result, "ASUS Ascent QSFP 連接線")[0]
    assert (it.price, it.prev_price, it.flags) == (6990, None, ["★"])
    assert it.name == "ASUS Ascent QSFP 連接線"


def test_price_up_arrow(result):
    it = by_name(result, "｛UMAX 單條8GB DDR5-5600｝/CL46")[0]
    assert (it.price, it.prev_price) == (4200, 3990)


def test_price_down_arrow_and_sale(result):
    it = by_name(result, "｛ASUS H-T500MV-05210H111W5｝")[0]
    assert (it.price, it.prev_price) == (30990, 43990)
    assert "下殺到 12/13 20:00" in it.flags
    assert "▼" not in it.name and it.name.endswith("330W電供")


def test_hot_flag(result):
    it = by_name(result, "｛UMAX 單條16GB DDR5-5600｝/CL46")[0]
    assert it.flags == ["◆", "★", "熱賣"]
    assert it.price == 7300


def test_name_keeps_inner_commas_and_text_before_final_price(result):
    for it in result.items:
        assert ", $" not in it.name
        assert not it.name.endswith(",")


@pytest.mark.parametrize(
    "text,expected",
    [
        ("｛金士頓 單條16GB DDR5-5600｝(CL36) FURY Beast (獸獵者), $8500 ◆ ★ 熱賣",
         ("｛金士頓 單條16GB DDR5-5600｝(CL36) FURY Beast (獸獵者)", 8500, None, ["◆", "★", "熱賣"])),
        ("A, B, $3990↗$4200", ("A, B", 4200, 3990, [])),
        ("X▼下殺到 12/31 20:00, $49990↘$35990 ◆ ★",
         ("X", 35990, 49990, ["下殺到 12/31 20:00", "◆", "★"])),
        ("板子, $13990 ◆ ★ ↓任搭290↓", ("板子", 13990, None, ["◆", "★", "任搭290"])),
        ("NUC, $16299 ◆ ★ ↓酷幣799↓", ("NUC", 16299, None, ["◆", "★", "酷幣799"])),
        ("【展示品】筆電 省$3900, $25900 ★", ("【展示品】筆電 省$3900", 25900, None, ["★"])),
        ("共有商品 181 樣，熱賣 32", None),
    ],
)
def test_parse_option_text(text, expected):
    got = coolpc.parse_option_text(text)
    if expected is None:
        assert got is None
    else:
        assert (got["name"], got["price"], got["prev_price"], got["flags"]) == expected


# -- ids ----------------------------------------------------------------------

def test_id_deterministic(raw, result):
    again = coolpc.parse_bytes(raw)
    assert [i.id for i in again.items] == [i.id for i in result.items]
    assert len({i.id for i in result.items}) == len(result.items)


def test_id_independent_of_price_flags_and_width():
    a = coolpc.parse_option_text("｛UMAX 單條8GB DDR5-5600｝/CL46, $3990↗$4200 ◆ ★")
    b = coolpc.parse_option_text("{UMAX  單條8GB DDR5-5600}/CL46, $4100 ◆ ★ 熱賣")
    assert coolpc.make_id(a["name"]) == coolpc.make_id(b["name"])
    assert len(coolpc.make_id(a["name"])) == 10
    # known value guards against accidental changes to the id scheme
    assert coolpc.make_id("ASUS Ascent QSFP 連接線") == "8d0d4a939d"


def test_id_does_not_depend_on_option_value():
    def page(value):
        return (
            "<table><tbody><TR bgColor=efefe0><TD class=w>6<TD class=t>記憶體 RAM <TD noWrap>"
            f"<SELECT name=n6 class=s><OPTGROUP LABEL='g'><OPTION value={value}>Foo, $100</OPTION>"
            "</SELECT></TR></tbody></table>"
        ).encode("cp950")
    assert coolpc.parse_bytes(page(3)).items[0].id == coolpc.parse_bytes(page(99)).items[0].id


def test_duplicate_names_collapsed_or_disambiguated():
    html = (
        "<table><tbody>"
        "<TR bgColor=efefe0><TD class=w>13<TD class=t>螢幕<TD noWrap><SELECT name=n13 class=s>"
        "<OPTGROUP LABEL='27吋'><OPTION value=2>Acer SA273, $2999</OPTION>"
        "<OPTGROUP LABEL='白色'><OPTION value=4>Acer  SA273, $2999 ★</OPTION>"
        "</SELECT></TR>"
        "<TR bgColor=efefe0><TD class=w>30<TD class=t>福利品出清<TD noWrap><SELECT name=n30 class=s>"
        "<OPTGROUP LABEL='福利品'><OPTION value=2>Acer SA273, $2899</OPTION></SELECT></TR>"
        "</tbody></table>"
    ).encode("cp950")
    r = coolpc.parse_bytes(html)
    # same name + category + price -> one item; 福利品 copy -> its own id
    assert [(i.category, i.price) for i in r.items] == [("螢幕", 2999), ("福利品出清", 2899)]
    assert r.collapsed == 1
    assert r.duplicate_names == {"Acer SA273": 3}
    assert [c.item_count for c in r.categories] == [2, 1]
    assert r.items[0].id == coolpc.make_id("Acer SA273")
    assert r.items[1].id == coolpc._hash("Acer SA273|福利品出清|福利品")
    # removing one of the collapsed copies changes nothing
    r2 = coolpc.parse_bytes(html.replace(b"<OPTION value=2>Acer SA273, $2999</OPTION>", b""))
    assert [i.id for i in r2.items] == [i.id for i in r.items]


# -- $1 notice rows -----------------------------------------------------------

def _page(options: str, cat: str = "鍵盤+鼠｜搖桿｜桌+椅") -> bytes:
    return (
        f"<table><tbody><TR bgColor=efefe0><TD class=w>17<TD class=t>{cat}<TD noWrap>"
        f"<SELECT name=n17 class=s><OPTION value=0 selected class=bf>共有商品 3 樣"
        f"<OPTGROUP LABEL='g'>{options}</SELECT></TR></tbody></table>"
    ).encode("cp950")


def test_dollar_one_notices_excluded_but_counted():
    html = _page(
        "<OPTION value=2>ThunderX3 電競椅 如需安裝 需支付$800給現場組裝人員(基隆/宜蘭另計 花東只配送不安裝), $1 ★</OPTION>"
        "<OPTION value=3>【提醒】NH-U12/NH-U14/NH-D15/NH-D15S,搭ROG Strix 系列主機板,請查詢相容列表, $1 ◆ ★ 熱賣</OPTION>"
        "<OPTION value=4>ThunderX3 電競椅, $11 ★</OPTION>"
    )
    r = coolpc.parse_bytes(html)
    assert [i.name for i in r.items] == ["ThunderX3 電競椅"]
    assert len(r.notices) == 2 and r.notices[1].startswith("【提醒】")
    # site's "共有商品 N 樣" counts notices too, so item_count includes them
    assert r.categories[0].item_count == 3
    assert all(i.price > coolpc.NOTICE_MAX_PRICE for i in r.items)


def test_fixture_has_no_low_price_items(result):
    assert result.notices == []
    assert min(i.price for i in result.items) > coolpc.NOTICE_MAX_PRICE


# -- promo text stripped from id key -------------------------------------------

@pytest.mark.parametrize(
    "a,b",
    [
        ("｛COUGAR Airface Pure Pro 白｝顯卡長32/CPU高17.5/玻璃透側/ATX 原價$1990！",
         "｛COUGAR Airface Pure Pro 白｝顯卡長32/CPU高17.5/玻璃透側/ATX 原價$2190！"),
        ("｛COUGAR Airface Pure Pro 白｝顯卡長32/CPU高17.5/玻璃透側/ATX 原價$1990！",
         "｛COUGAR Airface Pure Pro 白｝顯卡長32/CPU高17.5/玻璃透側/ATX"),
        ("曜越 機殼/ATX + 曜越 6.0吋 LCD 擴充螢幕(原價$2490)", "曜越 機殼/ATX + 曜越 6.0吋 LCD 擴充螢幕"),
        ("微星 組合包(GK20鍵盤+GM08滑鼠+GD21鼠墊)原價2219", "微星 組合包(GK20鍵盤+GM08滑鼠+GD21鼠墊)原價2399"),
        ("Montech PureFlow 360 ARGB(黑)水冷 現省$1190！", "Montech PureFlow 360 ARGB(黑)水冷 現省$990！"),
        ("機殼+Montech BETA 2 750W/銅牌/ATX3.1 現省590！", "機殼+Montech BETA 2 750W/銅牌/ATX3.1"),
        ("【展示品】Acer Swift Air｛SFA16-61M-R43W｝省$3900", "【展示品】Acer Swift Air｛SFA16-61M-R43W｝省$4200"),
        ("｛致態小翼e7 1TB｝/Gen4/TLC【五年保】~送疾風暴力吹塵器~", "｛致態小翼e7 1TB｝/Gen4/TLC【五年保】~送飲料提袋~"),
        ("隨身SSD/支援iPhone15~加送32G隨身碟", "隨身SSD/支援iPhone15"),
        ("筆電 16吋 灰｛BR7K6PT｝~限量再送延保", "筆電 16吋 灰｛BR7K6PT｝"),
        ("｛華擎 X870 Pro RS｝/ATX/註五年/14+2+1相 *送拉鍊收納包", "｛華擎 X870 Pro RS｝/ATX/註五年/14+2+1相"),
        ("滑鼠/星河紫(贈初心綠上蓋)/56g", "滑鼠/星河紫/56g"),
        ("鍵盤/熱插拔(限量贈煙雨軸 V2 軸罐)", "鍵盤/熱插拔"),
    ],
)
def test_id_ignores_promo_fragments(a, b):
    assert coolpc.make_id(a) == coolpc.make_id(b)


@pytest.mark.parametrize(
    "a,b",
    [
        # variant markers that carry a different price are NOT promo text
        ("威剛 32G｛AX5U5600C4616G-DTLABBK｝", "威剛 32G｛AX5U5600C4616G-DTLABBK｝~組裝價"),
        ("｛金士頓 SKC600 1024G｝【五年保】", "｛金士頓 SKC600 1024G｝【五年保】~搭機價~"),
        ("｛Samsung 9100 PRO 1TB｝【五年保】", "｛Samsung 9100 PRO 1TB｝【五年保】~限整機~"),
        # model numbers/specs must survive
        ("｛UMAX 單條8GB DDR5-5600｝", "｛UMAX 單條16GB DDR5-5600｝"),
        ("Toshiba 省電版 2TB", "Toshiba 2TB"),
    ],
)
def test_id_keeps_non_promo_differences(a, b):
    assert coolpc.make_id(a) != coolpc.make_id(b)


def test_display_name_keeps_promo_text():
    html = _page("<OPTION value=2>｛COUGAR Airface Pure Pro 白｝/ATX 原價$1990！, $1690 ◆ ★</OPTION>",
                 cat="CASE 機殼(+電源)")
    it = coolpc.parse_bytes(html).items[0]
    assert it.name == "｛COUGAR Airface Pure Pro 白｝/ATX 原價$1990！"
    assert it.id == coolpc.make_id("{COUGAR Airface Pure Pro 白}/ATX")


def test_id_stable_when_coolpc_edits_promo_amount():
    def item_id(promo):
        html = _page(f"<OPTION value=2>｛COUGAR Airface Pure Pro 白｝/ATX {promo}, $1690 ◆ ★</OPTION>",
                     cat="CASE 機殼(+電源)")
        return coolpc.parse_bytes(html).items[0].id
    assert item_id("原價$1990！") == item_id("原價$2290！") == item_id("") == item_id("現省$300！")


def test_same_product_with_and_without_promo_is_collapsed():
    html = _page(
        "<OPTION value=2>｛Apexgaming GTR-750MW(750W) 白色｝雙8/金牌/10年 原價$2790, $2490 ◆ ★</OPTION>"
        "<OPTION value=3>｛Apexgaming GTR-750MW(750W) 白色｝雙8/金牌/10年, $2490 ◆ ★</OPTION>",
        cat="電源供應器",
    )
    r = coolpc.parse_bytes(html)
    assert len(r.items) == 1 and r.collapsed == 1


def test_fixture_ssd_gift_id_pinned(result):
    it = by_name(result, "｛致態 ZhiTai 致態小翼 S001 500GB｝")[0]
    assert it.name.endswith("~送飲料提袋~")
    assert it.id == coolpc.make_id("{致態 ZhiTai 致態小翼 S001 500GB}/2.5吋/SATA 3/讀550/寫500【三年保】")


# -- CLI ----------------------------------------------------------------------

def test_cli_from_file(capsys):
    assert fetch.main(["--from-file", str(FIXTURE)]) == 0
    out = capsys.readouterr().out
    assert "分類數: 4" in out
    assert "品項數: 547" in out
    assert out.count("\n  [") == 10


def test_user_agent_has_repo_url():
    assert "https://github.com/iamman307/pc-price-tracker" in fetch.USER_AGENT
