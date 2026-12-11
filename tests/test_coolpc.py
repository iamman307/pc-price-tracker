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
    assert r.items[1].id == coolpc.make_id("Acer SA273|福利品出清|福利品")
    # removing one of the collapsed copies changes nothing
    r2 = coolpc.parse_bytes(html.replace(b"<OPTION value=2>Acer SA273, $2999</OPTION>", b""))
    assert [i.id for i in r2.items] == [i.id for i in r.items]


# -- CLI ----------------------------------------------------------------------

def test_cli_from_file(capsys):
    assert fetch.main(["--from-file", str(FIXTURE)]) == 0
    out = capsys.readouterr().out
    assert "分類數: 4" in out
    assert "品項數: 547" in out
    assert out.count("\n  [") == 10


def test_user_agent_has_repo_url():
    assert "https://github.com/iamman307/pc-price-tracker" in fetch.USER_AGENT
