"""Item selectors shared by the watchlist (PR4) and build quotes (PR5).

A rule picks items from ``latest.json`` by exactly one of:

- ``id``    the item id (shown in the site's item page URL), or
- ``match`` a Python regular expression searched in the item name,

optionally narrowed by ``category`` / ``group`` regexes. All regexes are
case-insensitive and run against NFKC-normalized text, so fullwidth
``｛ＤＤＲ５＊２｝`` matches ``{DDR5*2}``.

``match`` rules skip bundle-only prices (``~搭機價~``, ``~組裝價~``, ``限搭``,
``【任搭主機板】`` …): those are only sold together with a full build, so they
are not a real "lowest price" for a single part. Set ``include_bundle: true``
on a rule to keep them. An ``id`` rule always picks its own item.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


class RuleError(ValueError):
    pass


# Coolpc marks prices that only apply when buying a whole build / together with
# another part. Seen on the live page (2026-12): 限搭, 限搭機, ~組裝價~, 搭機價,
# 限組裝, ~限整機~, 【任搭主機板】, 裝機價｛…｝.
# This is the single source for bundle prices (scraper/specs.py uses it too).
# Note: "裝機版" is NOT a bundle price, it is a separate SKU (e.g. a bulk/OEM
# hard disk), so only "裝機價" is listed.
BUNDLE_RE = re.compile(r"搭機|組裝價|裝機價|限組裝|限整機|任搭|搭購|限搭")


def is_bundle_price(name: str | None) -> bool:
    """True when the item name says the price needs a bundle / full build."""
    return bool(BUNDLE_RE.search(nfkc(name)))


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
    def from_dict(cls, d: dict, where: str = "rule") -> "Rule":
        if not isinstance(d, dict):
            raise RuleError(f"{where}: 必須是 mapping")
        has_id, has_match = d.get("id") is not None, d.get("match") is not None
        if has_id == has_match:
            raise RuleError(f"{where}: id 與 match 要擇一填寫")
        include_bundle = d.get("include_bundle", False)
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
        if self.match is not None:
            if not self.match.search(nfkc(item.get("name"))):
                return False
            if not self.include_bundle and is_bundle_price(item.get("name")):
                return False
        if self.category is not None and not self.category.search(nfkc(item.get("category"))):
            return False
        if self.group is not None and not self.group.search(nfkc(item.get("group"))):
            return False
        return True

    def find(self, items: list[dict]) -> list[dict]:
        """Matching items, cheapest first (stable for equal prices)."""
        return sorted((i for i in items if self.matches(i)), key=lambda i: i["price"])
