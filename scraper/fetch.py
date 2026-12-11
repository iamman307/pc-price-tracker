"""Fetch and parse 原價屋 evaluate.php.

Usage:
    python -m scraper.fetch --dry-run            # one request, print summary
    python -m scraper.fetch --from-file PATH     # parse a saved copy (raw Big5 bytes)
"""

from __future__ import annotations

import argparse
import sys

from scraper.sources import coolpc

USER_AGENT = "pc-price-tracker (+https://github.com/iamman307/pc-price-tracker)"
TIMEOUT = 30


def fetch_raw(url: str = coolpc.URL) -> bytes:
    """Exactly one GET request to coolpc. Returns raw (Big5) bytes."""
    import requests

    resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.content


def _fmt_item(it: coolpc.Item) -> str:
    price = f"${it.price}" if it.prev_price is None else f"${it.prev_price}→${it.price}"
    flags = " ".join(it.flags)
    return f"  [{it.id}] {it.category} / {it.group or '-'} | {it.name} | {price} | {flags}"


def summarize(result: coolpc.ParseResult, samples: int = 10) -> str:
    lines = [
        f"分類數: {len(result.categories)}",
        f"品項數: {len(result.items)}（上架列數 {sum(c.item_count for c in result.categories)}）",
        f"排除 disabled 列: {result.skipped_disabled}",
        f"排除無價格列: {len(result.skipped_unparsed)}",
        f"排除 ≤${coolpc.NOTICE_MAX_PRICE} 公告列: {len(result.notices)}",
        f"重複名稱: {len(result.duplicate_names)} 個名稱 / "
        f"{sum(result.duplicate_names.values())} 列",
        f"同分類同價重複列（已合併）: {result.collapsed}",
        f"價格異動: {sum(1 for i in result.items if i.prev_price is not None)}",
        "分類:",
    ]
    lines += [f"  {c.index:>2} {c.name} ({c.item_count})" for c in result.categories]
    lines.append(f"範例 {min(samples, len(result.items))} 筆:")
    if result.items:
        step = max(1, len(result.items) // samples)
        lines += [_fmt_item(it) for it in result.items[::step][:samples]]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m scraper.fetch", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--dry-run", action="store_true",
                     help="fetch the live page once and print a summary (writes nothing)")
    src.add_argument("--from-file", metavar="PATH", help="parse a saved evaluate.php file")
    args = ap.parse_args(argv)

    if args.from_file:
        with open(args.from_file, "rb") as f:
            raw = f.read()
    else:
        raw = fetch_raw()

    result = coolpc.parse_bytes(raw)
    print(summarize(result))
    if not result.items:
        print("ERROR: no items parsed", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
