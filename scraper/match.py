"""Item selectors shared by the watchlist (PR4) and build quotes (PR5).

A rule picks items from ``latest.json`` by exactly one of:

- ``id``    the item id (shown in the site's item page URL), or
- ``match`` a Python regular expression searched in the item name,

optionally narrowed by ``category`` / ``group`` regexes. All regexes are
case-insensitive and run against NFKC-normalized text, so fullwidth
``｛ＤＤＲ５＊２｝`` matches ``{DDR5*2}``.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


class RuleError(ValueError):
    pass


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

    @classmethod
    def from_dict(cls, d: dict, where: str = "rule") -> "Rule":
        if not isinstance(d, dict):
            raise RuleError(f"{where}: 必須是 mapping")
        has_id, has_match = d.get("id") is not None, d.get("match") is not None
        if has_id == has_match:
            raise RuleError(f"{where}: id 與 match 要擇一填寫")
        return cls(
            id=str(d["id"]) if has_id else None,
            match=_compile(d.get("match"), "match", where),
            category=_compile(d.get("category"), "category", where),
            group=_compile(d.get("group"), "group", where),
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
        return "|".join(parts)

    def matches(self, item: dict) -> bool:
        if self.id is not None and item.get("id") != self.id:
            return False
        if self.match is not None and not self.match.search(nfkc(item.get("name"))):
            return False
        if self.category is not None and not self.category.search(nfkc(item.get("category"))):
            return False
        if self.group is not None and not self.group.search(nfkc(item.get("group"))):
            return False
        return True

    def find(self, items: list[dict]) -> list[dict]:
        """Matching items, cheapest first (stable for equal prices)."""
        return sorted((i for i in items if self.matches(i)), key=lambda i: i["price"])
