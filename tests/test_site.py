"""Static checks for site/ plus the Node unit tests of site/lib.js."""

import re
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
PAGES = sorted(SITE.glob("*.html"))


class _Refs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs: list[str] = []
        self.lang = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        for key in ("src", "href"):
            if a.get(key) and tag in ("script", "link", "a"):
                self.refs.append(a[key])


def refs_of(page: Path) -> _Refs:
    p = _Refs()
    p.feed(page.read_text(encoding="utf-8"))
    return p


def test_pages_exist():
    assert {p.name for p in PAGES} >= {"index.html", "item.html"}


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_page_basics(page):
    text = page.read_text(encoding="utf-8")
    p = refs_of(page)
    assert p.lang == "zh-Hant-TW"
    assert 'name="viewport"' in text  # mobile first
    for ref in p.refs:
        if ref.startswith("http"):
            # chart libraries only from jsdelivr, pinned to a version
            assert ref.startswith("https://cdn.jsdelivr.net/npm/"), ref
            assert re.search(r"@\d+\.\d+\.\d+/", ref), f"unpinned: {ref}"
        else:
            target = ref.split("?")[0].split("#")[0]
            assert (SITE / target).exists(), f"{page.name} -> {ref}"


def test_no_build_step():
    assert not (SITE / "package.json").exists()
    for js in SITE.glob("*.js"):
        text = js.read_text(encoding="utf-8")
        assert not re.search(r"^\s*(import|export)\s", text, re.M), f"{js.name} uses ES modules"


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_lib_js_unit_tests():
    files = sorted(str(f) for f in (ROOT / "tests" / "js").glob("*.test.js"))
    assert files
    proc = subprocess.run(["node", "--test", *files],
                          capture_output=True, text=True, cwd=ROOT)
    assert proc.returncode == 0, proc.stdout + proc.stderr
