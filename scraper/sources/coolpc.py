"""Parser for 原價屋 https://www.coolpc.com.tw/evaluate.php.

Page structure (observed 2026-12-11):

    <TR><TD class=w>6<TD class=t>記憶體 RAM <a ...><img ...></a><TD noWrap>
    <SELECT ... name=n6 class=s>
    <OPTION value=0 selected class=bf>共有商品 181 樣，...        <- summary, no price
    <OPTGROUP LABEL='桌上型記憶體 DDR5 單條'>
    <OPTION disabled value=N>&#x2764; ...</OPTION>               <- note / header row
    <OPTION value=N class=g>｛UMAX 單條8GB DDR5-5600｝/CL46, $3990↗$4200 ◆ ★</OPTION>
    ...
    </SELECT> ... <SELECT name=u6>  <- quantity selector, ignored

Tags are uppercase and <OPTION> is not always closed, so we use the stdlib
``html.parser`` state machine instead of building a tree.

The ``<OPTION value>`` is a running row index within each SELECT (OPTGROUP
and disabled rows consume numbers too), so it is NOT stable across days.
Item ids are therefore derived from the normalized name with promotional
fragments removed, see ``id_key`` / ``make_id``.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser

ENCODING = "cp950"
URL = "https://www.coolpc.com.tw/evaluate.php"

# name, $price [arrow $newprice] tail
_ITEM_RE = re.compile(
    r"^(?P<name>.*),\s*\$(?P<p1>[\d,]+)(?:\s*(?P<arrow>[↗↘])\s*\$(?P<p2>[\d,]+))?(?P<tail>.*)$",
    re.S,
)
_SALE_RE = re.compile(r"\s*▼\s*下殺到\s*(?P<until>[^,▼]*?)\s*$")
_TAIL_TOKEN_RE = re.compile(r"↓(?P<promo>[^↓]+)↓|\S+")
_WS_RE = re.compile(r"\s+")
_PRODUCT_SELECT_RE = re.compile(r"^n\d+$")


@dataclass
class Item:
    id: str
    name: str
    category: str
    group: str | None
    price: int
    prev_price: int | None
    flags: list[str] = field(default_factory=list)
    value: int | None = None  # raw <option value>; row index, not stable

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Category:
    index: int | None
    name: str
    # priced listings incl. collapsed copies and $1 notices; equals the site's "共有商品 N 樣"
    item_count: int = 0


@dataclass
class ParseResult:
    categories: list[Category]
    items: list[Item]
    skipped_disabled: int = 0
    skipped_unparsed: list[str] = field(default_factory=list)
    # "$1" announcement rows (活動公告、提醒…) that look like products; not items
    notices: list[str] = field(default_factory=list)
    # id_key(name) -> number of listings (excluding notices) sharing that key
    duplicate_names: dict[str, int] = field(default_factory=dict)
    # listings dropped because the same name+category+price was already seen
    collapsed: int = 0


def decode(raw: bytes) -> str:
    """Decode the page bytes. The page is Big5; cp950 is the superset browsers use."""
    return raw.decode(ENCODING, errors="replace")


def normalize_name(name: str) -> str:
    """NFKC + collapse whitespace. Input must already be stripped of price/flags."""
    return _WS_RE.sub(" ", unicodedata.normalize("NFKC", name)).strip()


# Listings priced at or below this are announcements, not products.
NOTICE_MAX_PRICE = 10

# Promotional fragments coolpc edits often (amounts, gifts). Removed from the
# id key only; the display name keeps them. Applied after NFKC, so fullwidth
# （）！～ are already ASCII.
PROMO_PATTERNS: list[re.Pattern] = [
    # 原價$1990！ / (原價$2490) / 原價5109
    re.compile(r"\s*\(?\s*原價\s*\$?\s*\d[\d,]*\s*\)?\s*!?"),
    # 現省$399 / 現省590！ / 省$3900
    re.compile(r"\s*(?:現省\s*\$?|省\s*\$)\s*\d[\d,]*\s*!?"),
    # ~送飲料提袋~ / ~加送玻璃杯~ / ~加送32G隨身碟 (at end) / ~限量再送延保
    re.compile(r"\s*~\s*(?:限量|加|再)*送[^~]*(?:~|$)"),
    # trailing "*送拉鍊收納包" / "*送 AX210NGW WI-FI6E 網卡"
    re.compile(r"\s*\*\s*送[^/]*$"),
    # (贈初心綠上蓋) / (限量贈煙雨軸 V2 軸罐)
    re.compile(r"\s*\(\s*(?:限量)?贈[^()]*\)"),
]


def strip_promo(name: str) -> str:
    for pat in PROMO_PATTERNS:
        name = pat.sub("", name)
    return name


def id_key(name: str) -> str:
    """Key the id is hashed from: normalized name without promo fragments."""
    return normalize_name(strip_promo(normalize_name(name)))


def _hash(key: str) -> str:
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:10]


def make_id(name: str) -> str:
    """Stable id: first 10 hex chars of sha1(id_key(name))."""
    return _hash(id_key(name))


def _to_int(s: str) -> int:
    return int(s.replace(",", ""))


def parse_option_text(text: str) -> dict | None:
    """Parse one product <OPTION> text. Returns None if it carries no price."""
    text = _WS_RE.sub(" ", text).strip()
    m = _ITEM_RE.match(text)
    if not m:
        return None
    name = m.group("name").strip()
    flags: list[str] = []

    sale = _SALE_RE.search(name)
    if sale:
        name = name[: sale.start()].strip()
        until = sale.group("until").strip()
        flags.append(f"下殺到 {until}" if until else "下殺")

    p1 = _to_int(m.group("p1"))
    if m.group("p2"):
        price, prev_price = _to_int(m.group("p2")), p1
    else:
        price, prev_price = p1, None

    for tok in _TAIL_TOKEN_RE.finditer(m.group("tail")):
        flags.append(tok.group("promo").strip() if tok.group("promo") else tok.group(0))

    return {"name": name, "price": price, "prev_price": prev_price, "flags": flags}


class _EvaluateParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.categories: list[Category] = []
        self.rows: list[dict] = []  # raw option rows
        self._cat_index: int | None = None
        self._in_index_cell = False
        self._index_buf: list[str] = []
        self._in_cat_cell = False
        self._cat_buf: list[str] = []
        self._in_product_select = False
        self._group: str | None = None
        self._opt: dict | None = None

    # -- helpers -------------------------------------------------------
    def _close_option(self) -> None:
        if self._opt is not None:
            self._opt["text"] = "".join(self._opt.pop("buf")).strip()
            self.rows.append(self._opt)
            self._opt = None

    def _close_cells(self) -> None:
        if self._in_index_cell:
            self._in_index_cell = False
            digits = "".join(self._index_buf).strip()
            self._cat_index = int(digits) if digits.isdigit() else None
        if self._in_cat_cell:
            self._in_cat_cell = False
            name = _WS_RE.sub(" ", "".join(self._cat_buf)).strip()
            self.categories.append(Category(index=self._cat_index, name=name))

    # -- HTMLParser hooks ---------------------------------------------
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self._close_cells()
        if tag == "td" and a.get("class") == "w":
            self._in_index_cell, self._index_buf = True, []
        elif tag == "td" and a.get("class") == "t":
            self._in_cat_cell, self._cat_buf = True, []
        elif tag == "select":
            self._close_option()
            name = a.get("name") or ""
            self._in_product_select = bool(_PRODUCT_SELECT_RE.match(name)) and bool(self.categories)
            self._group = None
        elif self._in_product_select and tag == "optgroup":
            self._close_option()
            self._group = (a.get("label") or "").strip() or None
        elif self._in_product_select and tag == "option":
            self._close_option()
            value = a.get("value")
            self._opt = {
                "category": self.categories[-1].name,
                "group": self._group,
                "disabled": "disabled" in a,
                "value": int(value) if value and value.isdigit() else None,
                "buf": [],
            }

    def handle_endtag(self, tag):
        if tag in ("td", "tr", "a"):
            self._close_cells()
        if tag == "option":
            self._close_option()
        elif tag == "select":
            self._close_option()
            self._in_product_select = False
            self._group = None

    def handle_data(self, data):
        if self._opt is not None:
            self._opt["buf"].append(data)
        elif self._in_cat_cell:
            self._cat_buf.append(data)
        elif self._in_index_cell:
            self._index_buf.append(data)


def _unique_id(key: str, category: str, group: str | None, used: set[str]) -> str:
    """Id for an item, disambiguating names that occur more than once on the page.

    Same-category same-price copies are collapsed before this is called, so
    remaining duplicates are e.g. a new product and its 福利品出清 copy, or a
    same-category copy at a different price. The first occurrence in page
    order gets ``sha1(key)``; later ones get ``sha1("key|category|group")``
    so their id does not depend on how many copies precede them. If that
    still collides we append ``#2``, ``#3``...
    """
    candidate = _hash(key)
    if candidate not in used:
        return candidate
    qualified = f"{key}|{normalize_name(category)}|{normalize_name(group or '')}"
    candidate = _hash(qualified)
    n = 2
    while candidate in used:
        candidate = _hash(f"{qualified}#{n}")
        n += 1
    return candidate


def parse_html(html: str) -> ParseResult:
    """Parse decoded evaluate.php HTML into categories and items."""
    p = _EvaluateParser()
    p.feed(html)
    p.close()
    p._close_option()

    result = ParseResult(categories=p.categories, items=[])
    by_name = {c.name: c for c in p.categories}
    seen: dict[str, int] = {}
    used_ids: set[str] = set()
    first_in_category: dict[tuple[str, str], Item] = {}

    for row in p.rows:
        if row["disabled"]:
            result.skipped_disabled += 1
            continue
        parsed = parse_option_text(row["text"])
        if parsed is None:
            # summary row "共有商品 N 樣…" and anything else without a price
            result.skipped_unparsed.append(row["text"])
            continue
        by_name[row["category"]].item_count += 1
        if parsed["price"] <= NOTICE_MAX_PRICE:
            result.notices.append(parsed["name"])
            continue

        norm = id_key(parsed["name"])
        seen[norm] = seen.get(norm, 0) + 1

        # The same product is often listed under several OPTGROUPs of one
        # category at the same price: keep only the first listing.
        prev = first_in_category.get((norm, row["category"]))
        if prev is not None and prev.price == parsed["price"]:
            result.collapsed += 1
            continue

        item_id = _unique_id(norm, row["category"], row["group"], used_ids)
        used_ids.add(item_id)
        item = Item(
            id=item_id,
            name=parsed["name"],
            category=row["category"],
            group=row["group"],
            price=parsed["price"],
            prev_price=parsed["prev_price"],
            flags=parsed["flags"],
            value=row["value"],
        )
        first_in_category.setdefault((norm, row["category"]), item)
        result.items.append(item)

    result.duplicate_names = {k: v for k, v in seen.items() if v > 1}
    return result


def parse_bytes(raw: bytes) -> ParseResult:
    return parse_html(decode(raw))
