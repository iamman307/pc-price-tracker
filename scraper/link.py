"""Recognise a listing whose name coolpc edited, so its price history continues.

Item ids are hashes of the product name (``coolpc.make_id``). When coolpc
rewrites a name (``具內顯`` -> ``帶內顯``, ``【限搭機】`` -> ``【少量到貨】``, ``~任搭價~``
added ...) the hash changes and the product would look delisted and newly
listed, i.e. it would lose its history. ``data/aliases.json`` maps the new hash
to the id the product already had, and every other module only sees that id.

A listing that disappeared and a listing that appeared in the same fetch and
the same category are linked only when all of this holds:

- both or neither mention a condition (展示品, 福利品, 外箱微損 ...);
- the colours, sizes, key switches, layout and measures (16G, 27吋, 1000W, 2M)
  in the two names are the same;
- the model in the first ｛｝ is the same, or, for names without one, all
  letter/digit tokens are the same and the texts are >= 85% similar;
- the price moved by at most 60%;
- the match is unique, or clearly the best one for both listings.

A wrong link would mix two products in one chart, a missed one only starts a new
history, so when in doubt nothing is linked.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

from scraper.sources.coolpc import id_key

PRICE_LIMIT = 0.60      # larger moves are not linked (same limit as the suspect flag)
SPEC_SIMILARITY = 0.85  # minimum text similarity when there is no ｛model｝
BEST_MARGIN = 0.02      # how much better the best of several candidates must be

_CONDITION_RE = re.compile(r"展示|福利|整新|[微破盒凹]損|拆封|二手|出清|開封|NG品|瑕疵")
_COLOUR_RE = re.compile(r"黑|白|銀|灰|紅|藍|綠|粉|紫|黃|橘|橙|棕|青|金色|WHITE|BLACK", re.I)
# "12/20止", "10月優惠": deadlines change all the time and say nothing about the product
_DATE_RE = re.compile(r"\d{1,2}/\d{1,2}\s*止|\d{1,2}月優惠")
_MODEL_RE = re.compile(r"\{([^{}]*)\}?")
_MEASURE_RE = re.compile(r"(?<![A-Z0-9.])\d+(?:\.\d+)?\s*(?:GB|TB|G|T|吋|米|公尺|CM|M|W|入|埠)(?![A-Z0-9])")
_VARIANT_RE = re.compile(r"[^\s/(){}<>\[\]【】〈〉]{1,6}軸|中文|英文|有線|無線"
                         r"|(?<![A-Z0-9])(?:XS|S|M|L|XL|XXL|3XL)(?![A-Z0-9])")
_TOKEN_RE = re.compile(r"[A-Z0-9]+(?:\.[0-9]+)?")


@dataclass(frozen=True)
class Signature:
    key: str             # normalized name (no promo text)
    common: tuple        # must be equal for any link
    model: str           # text of the first ｛｝ without spaces, "-", brackets and 盒
    tokens: tuple        # every letter/digit token, sorted; empty when none has a digit


def signature(name: str) -> Signature:
    key = id_key(name)
    up = _DATE_RE.sub("", key.upper())
    m = _MODEL_RE.search(key)
    tokens = tuple(sorted(_TOKEN_RE.findall(up)))
    return Signature(
        key=key,
        common=(bool(_CONDITION_RE.search(key)),
                tuple(sorted(_COLOUR_RE.findall(up))),
                tuple(sorted({re.sub(r"\s", "", x) for x in _MEASURE_RE.findall(up)})),
                tuple(sorted(set(_VARIANT_RE.findall(up))))),
        model=re.sub(r"[\s\-()盒]", "", m.group(1)).upper() if m else "",
        tokens=tokens if any(re.search(r"\d", t) for t in tokens) else (),
    )


@dataclass(frozen=True)
class Link:
    old: dict            # the listing that disappeared
    new: dict            # the listing that appeared
    reason: str          # "same_model" | "same_spec"
    similarity: float


def _reason(a: Signature, b: Signature, similarity: float) -> str | None:
    if a.common != b.common:
        return None
    if a.model and a.model == b.model:
        return "same_model"
    if a.tokens and a.tokens == b.tokens and similarity >= SPEC_SIMILARITY:
        return "same_spec"
    return None


def find_links(gone: list[dict], came: list[dict]) -> list[Link]:
    """Pair listings (dicts with id, name, category, price) that are the same product."""
    # only listings with the same category and `common` can match: bucket by that first
    buckets: dict[tuple, list[tuple[dict, Signature]]] = {}
    for it in came:
        sig = signature(it["name"])
        buckets.setdefault((it["category"], sig.common), []).append((it, sig))

    cands: list[Link] = []
    for old in gone:
        a = signature(old["name"])
        for new, b in buckets.get((old["category"], a.common), []):
            if not (a.model and a.model == b.model) and a.tokens != b.tokens:
                continue
            if not old["price"] or abs(new["price"] - old["price"]) / old["price"] > PRICE_LIMIT:
                continue
            sim = difflib.SequenceMatcher(None, a.key, b.key, autojunk=False).ratio()
            why = _reason(a, b, sim)
            if why:
                cands.append(Link(old, new, why, sim))

    by_old: dict[int, list[Link]] = {}
    by_new: dict[int, list[Link]] = {}
    for c in cands:
        by_old.setdefault(id(c.old), []).append(c)
        by_new.setdefault(id(c.new), []).append(c)

    def clear_winner(c: Link) -> bool:
        rivals = [r for r in by_old[id(c.old)] + by_new[id(c.new)] if r is not c]
        return all(c.similarity >= r.similarity + BEST_MARGIN for r in rivals)

    return [c for c in cands if clear_winner(c)]
