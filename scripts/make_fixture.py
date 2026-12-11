"""Build the trimmed test fixture from a full saved copy of evaluate.php.

    python scripts/make_fixture.py /tmp/coolpc.html tests/fixtures/coolpc_trimmed.html

Works on raw bytes so the original Big5 encoding is preserved. Only the
category rows (<TR bgColor=...> ... ) listed in KEEP are copied, wrapped in a
minimal table; page header/ads/customer marquee are dropped. Never commit the
full page.
"""

from __future__ import annotations

import re
import sys

# category index (<TD class=w>N) -> why we keep it
KEEP = {
    1: "品牌小主機: disabled ❤/↪ notes, ▼下殺到, ↓酷幣↓",
    4: "CPU: ↘ price drops",
    6: "記憶體 RAM: ↗ price rises, 熱賣, DRAM index",
    7: "固態硬碟 SSD: SSD index",
}

ROW_START = re.compile(rb"<TR bgColor=[0-9a-fA-F]+><TD class=w>(\d+)<TD class=t>")
HEAD = b"<html><head><meta http-equiv='Content-Type' content='text/html; charset=big5'></head>\n<body>\n<table id=Tfix>\n<tbody id=tbdy>\n"
TAIL = b"</tbody>\n</table>\n</body></html>\n"


def trim(raw: bytes) -> bytes:
    starts = list(ROW_START.finditer(raw))
    if not starts:
        raise SystemExit("no category rows found")
    end_all = raw.find(b"</tbody>", starts[-1].end())
    rows = []
    for i, m in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else end_all
        if int(m.group(1)) in KEEP:
            rows.append(raw[m.start():end])
    body = b"".join(rows)
    # don't commit the fetcher's session id
    body = re.sub(rb"PHPSESSID=[0-9a-zA-Z]+", b"PHPSESSID=0", body)
    return HEAD + body + TAIL


def main() -> None:
    src, dst = sys.argv[1], sys.argv[2]
    with open(src, "rb") as f:
        out = trim(f.read())
    with open(dst, "wb") as f:
        f.write(out)
    print(f"wrote {dst}: {len(out)} bytes")


if __name__ == "__main__":
    main()
