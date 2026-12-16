"""Spec parsing for the unit-price market series (PLAN §3.4 B).

Every parser takes an item name (and sometimes its group) exactly as it comes
from coolpc and returns ``None`` when it cannot tell. The parsers are
deliberately conservative: a wrong spec pollutes a median, a missing one only
drops one sample.
"""

from __future__ import annotations

import re

from scraper.match import BUNDLE_RE, is_bundle_price, nfkc  # noqa: F401  (re-exported)

# Prices that only apply when buying something else with it (bundle / build
# prices) are lower than the shelf price, so unit series skip them. The pattern
# lives in scraper.match.BUNDLE_RE (one source for the watchlist, builds and here).


# ---------------------------------------------------------------- DRAM

# "16GB", "32G", "雙通16GBx2" ... but not "2836G16GX2" inside a part number:
# the number must not touch a letter or digit on the left.
_GB_RE = re.compile(r"(?<![0-9A-Za-z.])(\d{1,3})\s*GB?(?=[^0-9A-Za-z]|[xX]\d|$)")
_KIT_RE = re.compile(r"(?<![0-9A-Za-z.])(\d{1,3})\s*GB?\s*[*xX×]\s*(\d)(?!\d)")
_DDR_RE = re.compile(r"DDR([345])L?|(?<![0-9A-Za-z])D([345])(?=[-\s])")


def ddr_generation(name: str, group: str = "") -> int | None:
    """DDR generation (3/4/5) from the group name first, then the item name."""
    for text in (group, name):
        m = _DDR_RE.search(nfkc(text).upper())
        if m:
            return int(m.group(1) or m.group(2))
    return None


def dram_capacity(name: str) -> tuple[int, int, int] | None:
    """(total_gb, per_stick_gb, sticks) for a memory listing.

    ``32G(雙通16G*2)`` -> (32, 16, 2); ``單條16GB`` -> (16, 16, 1);
    ``128G(32G*4)`` -> (128, 32, 4). A kit spelled out wins over a total.
    """
    s = nfkc(name)
    kit = _KIT_RE.search(s)
    if kit:
        per, n = int(kit.group(1)), int(kit.group(2))
        if per and n:
            return per * n, per, n
    m = _GB_RE.search(s)
    if m and int(m.group(1)) > 0:
        gb = int(m.group(1))
        return gb, gb, 1
    return None


# ---------------------------------------------------------------- SSD / HDD

_CAP_RE = re.compile(r"(?<![0-9A-Za-z.])(\d+(?:\.\d+)?)\s*(TB|T|GB|G)(?![0-9A-Za-z])", re.I)


def storage_capacity_gb(name: str) -> float | None:
    """Capacity in GB from the first ``500G`` / ``1TB`` / ``2T`` / ``1024G`` in the name."""
    m = _CAP_RE.search(nfkc(name))
    if not m:
        return None
    n = float(m.group(1))
    unit = m.group(2).upper()
    gb = n * 1000 if unit.startswith("T") else n
    return gb if gb > 0 else None


def capacity_class(gb: float) -> str | None:
    """Marketing size class: 960G/1000G/1024G -> "1TB", 1920G~2048G -> "2TB"."""
    for label, lo, hi in (("1TB", 900, 1100), ("2TB", 1800, 2200)):
        if lo <= gb <= hi:
            return label
    return None


def ssd_interface(group: str, name: str = "") -> str | None:
    """"nvme" for standard M.2 PCIe groups, "sata" for SATA groups.

    M.2 2230/2242 groups are left out on purpose (form-factor premium).
    """
    g = nfkc(group).upper()
    if "SATA" in g:
        return "sata"
    if re.search(r"M\.2\s*PCIE", g):
        return "nvme"
    return None


# ---------------------------------------------------------------- GPU

_NV_RE = re.compile(r"(?<![0-9A-Z])(RTX|GTX)\s*-?\s*(\d{4})\s*(TI\s*SUPER|TI|SUPER)?(?![0-9A-Z])")
_NV_TAIL_RE = re.compile(r"(?<![0-9A-Z])(RTX|GTX)\s*-?\s*(\d{4})(TI\s*SUPER|TI|SUPER)(?=[^A-Z]|$)")
_AMD_RE = re.compile(r"(?<![0-9A-Z])RX\s*-?\s*(\d{4})\s*(XTX|XT|GRE)?(?![0-9A-Z])")
_AMD_TAIL_RE = re.compile(r"(?<![0-9A-Z])RX\s*-?\s*(\d{4})(XTX|XT|GRE)(?=[^A-Z]|$)")
_ARC_RE = re.compile(r"(?:ARC\s*-?\s*)?(?<![0-9A-Z])([AB]\d{3})(?![0-9])")
_VRAM_RE = re.compile(r"(?:(?<=[^0-9A-Z])|^|(?<=O))(\d{1,2})\s*G(?:B|D\d+X?)?(?![0-9A-Z])")


def _suffix(s: str | None) -> str:
    if not s:
        return ""
    s = re.sub(r"\s+", " ", s.strip())
    return " " + {"TI": "Ti", "SUPER": "SUPER", "TI SUPER": "Ti SUPER", "TISUPER": "Ti SUPER",
                  "XT": "XT", "XTX": "XTX", "GRE": "GRE"}.get(s, s)


def gpu_chip(name: str, group: str = "") -> str | None:
    """Normalized chip name: "RTX 4060 Ti", "RX 9070 XT", "Arc B580"."""
    for text in (name, group):
        s = nfkc(text).upper()
        m = _NV_TAIL_RE.search(s) or _NV_RE.search(s)
        if m:
            return f"{m.group(1)} {m.group(2)}{_suffix(m.group(3))}"
        m = _AMD_TAIL_RE.search(s) or _AMD_RE.search(s)
        if m:
            return f"RX {m.group(1)}{_suffix(m.group(2))}"
        if "ARC" in s or "INTEL" in s:
            m = _ARC_RE.search(s)
            if m:
                return f"Arc {m.group(1)}"
    return None


def _chip_match(s: str):
    """The chip-name match in an upper-cased NFKC string (suffix glued or spaced)."""
    return (_NV_TAIL_RE.search(s) or _NV_RE.search(s) or _AMD_TAIL_RE.search(s)
            or _AMD_RE.search(s) or _ARC_RE.search(s))


def gpu_vram(name: str) -> int | None:
    """VRAM in GB: "16G", "8GB", "O8G" (ASUS), "12GD6" ... after the chip name.

    The chip may be written without spaces or hyphens ("RX9070GRE12G",
    "RTX5060TI-16G"); the VRAM may touch the chip suffix.
    """
    s = nfkc(name).upper()
    chip = _chip_match(s)
    tail = s[chip.end():] if chip else s
    for m in _VRAM_RE.finditer(tail):
        gb = int(m.group(1))
        if 2 <= gb <= 48:
            return gb
    return None


# Chips that only ship with ONE desktop VRAM size (official spec). A listing
# that does not write its VRAM is filed under this size, so e.g. "ZOTAC RTX5060
# SOLO" joins "RTX 5060 8G" instead of starting a second line. The table is
# static on purpose: the series id must not depend on which cards happen to be
# listed that day. Chips with several VRAM sizes (RTX 3050 6G/8G, RTX 3060
# 8G/12G, RTX 4060 Ti 8G/16G, RTX 5060 Ti 8G/16G, RX 9060 XT 8G/16G, Arc A770
# 8G/16G ...) are NOT here: a listing without VRAM is left unclassified.
SINGLE_VRAM_GB: dict[str, int] = {
    # NVIDIA RTX 50
    "RTX 5050": 8, "RTX 5060": 8, "RTX 5070": 12, "RTX 5070 Ti": 16,
    "RTX 5080": 16, "RTX 5090": 32,
    # NVIDIA RTX 40
    "RTX 4060": 8, "RTX 4070": 12, "RTX 4070 SUPER": 12, "RTX 4070 Ti": 12,
    "RTX 4070 Ti SUPER": 16, "RTX 4080": 16, "RTX 4080 SUPER": 16, "RTX 4090": 24,
    # NVIDIA RTX 30
    "RTX 3060 Ti": 8, "RTX 3070": 8, "RTX 3070 Ti": 8, "RTX 3090": 24, "RTX 3090 Ti": 24,
    # AMD RX 9000 / 7000
    "RX 9070": 16, "RX 9070 XT": 16, "RX 9070 GRE": 12,
    "RX 7600": 8, "RX 7600 XT": 16, "RX 7650 GRE": 8, "RX 7700 XT": 12,
    "RX 7800 XT": 16, "RX 7900 GRE": 16, "RX 7900 XT": 20, "RX 7900 XTX": 24,
    # Intel Arc B
    "Arc B570": 10, "Arc B580": 12,
}


def gpu_family(name: str, group: str = "") -> str | None:
    """Chip plus VRAM: "RTX 4060 Ti 8G" (the 8G and 16G cards are different products).

    VRAM comes from the item name; when the name has none, the chip's only VRAM
    size from ``SINGLE_VRAM_GB`` is used. A chip with several VRAM sizes and no
    VRAM in the name returns ``None`` (not guessed).
    """
    chip = gpu_chip(name, group)
    if not chip:
        return None
    vram = gpu_vram(name) or SINGLE_VRAM_GB.get(chip)
    return f"{chip} {vram}G" if vram else None


# ---------------------------------------------------------------- CPU

_CPU_PATTERNS = [
    (re.compile(r"(?<![0-9A-Z])(?:RYZEN\s*)?TR\s*(PRO\s*)?(\d{4}WX|\d{4}X)(?![0-9A-Z])"),
     lambda m: f"Threadripper {'PRO ' if m.group(1) else ''}{m.group(2)}"),
    (re.compile(r"(?<![0-9A-Z])(?:RYZEN\s*|R)([3579])\s*-?\s*(\d{4}(?:[A-Z]+\d*)*)(?![0-9A-Z])"),
     lambda m: f"Ryzen {m.group(1)} {m.group(2)}"),
    (re.compile(r"CORE\s*ULTRA\s*([3579])\s*-?\s*(\d{3}[A-Z]*)(\s*PLUS)?(?![0-9A-Z])"),
     lambda m: f"Core Ultra {m.group(1)} {m.group(2)}{' Plus' if m.group(3) else ''}"),
    (re.compile(r"(?<![0-9A-Z])I([3579])\s*-?\s*(\d{4,5}[A-Z]*)(?![0-9A-Z])"),
     lambda m: f"i{m.group(1)}-{m.group(2)}"),
    (re.compile(r"XEON\s*(W\d-\d{4,5}[A-Z]*)"),
     lambda m: f"Xeon {m.group(1)}"),
]


def cpu_model(name: str) -> str | None:
    """Model key that is the same for boxed, tray and MPK listings.

    Only the text inside ｛｝ is used when present (coolpc puts the model there),
    so "代理盒裝" / "MPK" / "Tray盤" / "盒" never split a model.
    """
    s = nfkc(name)
    m = re.search(r"\{([^{}]*)\}?", s)
    text = (m.group(1) if m else s).upper()
    text = re.sub(r"(盒裝|代理盒裝|散裝|盒|盤|TRAY|MPK)", " ", text)
    for rx, fmt in _CPU_PATTERNS:
        mm = rx.search(text)
        if mm:
            return fmt(mm)
    return None


def dram_form(group: str, name: str = "") -> str:
    """"desktop", "laptop" or "server" (coolpc groups say 桌上型／筆記型／伺服器)."""
    g, n = nfkc(group), nfkc(name).upper()
    if re.search(r"伺服器|ECC|RDIMM", g) or re.search(r"\bECC\b|\bREG\b|RDIMM", n):
        return "server"
    if re.search(r"筆記|筆電|SO-?DIMM", g) or re.search(r"(?<![0-9A-Z])NB(?![0-9A-Z])|SO-?DIMM", n):
        return "laptop"
    return "desktop"
