"""Item selectors shared by the watchlist (PR4) and build quotes (PR5).

A rule picks items from ``latest.json`` by exactly one of:

- ``id``    the item id (shown in the site's item page URL), or
- ``match`` a Python regular expression searched in the item name,

optionally narrowed by ``category`` / ``group`` regexes. All regexes are
case-insensitive and run against NFKC-normalized text, so fullwidth
``｛ＤＤＲ５＊２｝`` matches ``{DDR5*2}``.

``match`` rules skip bundle prices (``~任搭價~``, ``~組裝價~``, ``限搭機`` …) by
default: they need another purchase, so they are not a "lowest price" for a
single part. Set ``include_bundle: true`` on a rule to keep them; build quotes
do that by default, because there everything is bought together. An ``id`` rule
always picks its own item.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


class RuleError(ValueError):
    pass


# Coolpc marks prices that need another purchase. Seen on the live page (2026-12):
# ~任搭價~, 【任搭主機板】, 限搭機, 【限搭NAS主機】, ~搭機價~, ~組裝價~, 裝機價｛…｝, 限組裝,
# ~限整機~, 【主機搭購】, 【套裝搭購優惠】. The listing is on sale, it just is not a
# single-item price: label it, never treat it as delisted.
# Note: "裝機版" is a separate SKU (e.g. a bulk/OEM hard disk), not a bundle price.
# "*任搭優惠中", "*任搭到12/27止" announce an extra discount; the listed price is the normal one
PROMO_NOTICE_RE = re.compile(r"任搭(?:優惠|到)")
# first match wins; the label keeps coolpc's own wording (site/lib.js PT.bundleLabel is the same list,
# tests/fixtures/bundle_labels.json checks both)
BUNDLE_LABELS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"任搭主機板"), "任搭主機板"),
    (re.compile(r"任搭"), "任搭價"),
    (re.compile(r"限搭機"), "限搭機"),
    (re.compile(r"限搭.*NAS|限搭.*QNAP", re.I), "限搭 NAS"),
    (re.compile(r"限搭"), "限搭"),
    (re.compile(r"搭機"), "搭機價"),
    (re.compile(r"裝機價"), "裝機價"),
    (re.compile(r"組裝價|限組裝"), "組裝價"),
    (re.compile(r"限整機"), "限整機"),
    (re.compile(r"筆電.*搭購"), "筆電搭購"),
    (re.compile(r"套裝.*搭購"), "套裝搭購"),
    (re.compile(r"主機搭購"), "主機搭購"),
    (re.compile(r"搭購"), "搭購價"),
]


def bundle_label(name: str | None) -> str | None:
    """"任搭價", "限搭機" ... when the price needs another purchase, else None."""
    s = PROMO_NOTICE_RE.sub("", nfkc(name))
    return next((label for rx, label in BUNDLE_LABELS if rx.search(s)), None)


def is_bundle_price(name: str | None) -> bool:
    """True when the item name says the price needs another purchase."""
    return bundle_label(name) is not None


def nfkc(s: str | None) -> str:
    return unicodedata.normalize("NFKC", s or "")


def _compile(pattern, field: str, where: str) -> re.Pattern | None:
    if pattern is None:
        return None
    if not isinstance(pattern, str) or not pattern.strip():
        raise RuleError(f"{where}: {field} 必須是非空字串")
    try:
        return re.compile(nfkc(pattern), re.I)
    except re.error as e:
        raise RuleError(f"{where}: {field} 正規式錯誤：{e}") from e


@dataclass
class Rule:
    id: str | None = None
    match: re.Pattern | None = None
    category: re.Pattern | None = None
    group: re.Pattern | None = None
    include_bundle: bool = False

    @classmethod
    def from_dict(cls, d: dict, where: str = "rule", bundle_default: bool = False) -> "Rule":
        if not isinstance(d, dict):
            raise RuleError(f"{where}: 必須是 mapping")
        has_id, has_match = d.get("id") is not None, d.get("match") is not None
        if has_id == has_match:
            raise RuleError(f"{where}: id 與 match 要擇一填寫")
        include_bundle = d.get("include_bundle", bundle_default)
        if not isinstance(include_bundle, bool):
            raise RuleError(f"{where}: include_bundle 只能填 true 或 false")
        return cls(
            id=str(d["id"]) if has_id else None,
            match=_compile(d.get("match"), "match", where),
            category=_compile(d.get("category"), "category", where),
            group=_compile(d.get("group"), "group", where),
            include_bundle=include_bundle,
        )

    @property
    def key(self) -> str:
        if self.id:
            return f"id:{self.id}"
        parts = [f"match:{self.match.pattern}"]
        if self.category:
            parts.append(f"category:{self.category.pattern}")
        if self.group:
            parts.append(f"group:{self.group.pattern}")
        if self.include_bundle:
            parts.append("include_bundle")
        return "|".join(parts)

    def matches(self, item: dict) -> bool:
        if self.id is not None and item.get("id") != self.id:
            return False
        # cheapest and most selective test first: names are long and the patterns use lookaheads
        if self.category is not None and not self.category.search(nfkc(item.get("category"))):
            return False
        if self.group is not None and not self.group.search(nfkc(item.get("group"))):
            return False
        if self.match is not None:
            if not self.match.search(nfkc(item.get("name"))):
                return False
            if not self.include_bundle and is_bundle_price(item.get("name")):
                return False
        return True

    def find(self, items: list[dict]) -> list[dict]:
        """Matching items, cheapest first (stable for equal prices)."""
        return sorted((i for i in items if self.matches(i)), key=lambda i: i["price"])
