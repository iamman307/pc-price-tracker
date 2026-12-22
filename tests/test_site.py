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
        self.refs: list[str] = []   # files the page loads, and links inside the site
        self.links: list[str] = []  # links to other sites
        self.scripts: list[str] = []
        self.lang = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        if tag == "script" and a.get("src"):
            self.scripts.append(a["src"])
        for key in ("src", "href"):
            if a.get(key) and tag in ("script", "link", "a"):
                outside = tag == "a" and a[key].startswith("http")
                (self.links if outside else self.refs).append(a[key])


def refs_of(page: Path) -> _Refs:
    p = _Refs()
    p.feed(page.read_text(encoding="utf-8"))
    return p


def test_pages_exist():
    assert {p.name for p in PAGES} == {"index.html", "market.html", "builds.html", "item.html"}


def test_every_page_has_the_same_navigation():
    navs = {}
    for page in PAGES:
        text = page.read_text(encoding="utf-8")
        nav = text[text.index("<nav"):text.index("</nav>")]
        assert re.findall(r'href="([^"]+)"', nav) == ["index.html", "market.html", "builds.html"]
        here = re.findall(r'href="([^"]+)" aria-current="page"', nav)
        assert here == ([] if page.name == "item.html" else [page.name])
        navs[page.name] = nav.replace(' aria-current="page"', "")
    assert len(set(navs.values())) == 1


def test_scripts_load_in_the_order_they_need():
    for page in PAGES:
        scripts = refs_of(page).scripts
        local = [s for s in scripts if not s.startswith("http")]
        assert local[:2] == ["lib.js", "common.js"]
        # chart.js needs App (common.js) and uPlot, and the page script needs chart.js
        assert ("chart.js" in local) == any("uplot" in s for s in scripts), page.name
        if "chart.js" in local:
            assert local[2] == "chart.js" and "uplot" in scripts[0]


def test_pages_look_up_elements_that_exist():
    """$("id") in a page script must be in that page: a renamed id breaks the page at runtime only."""
    for page in PAGES:
        html = page.read_text(encoding="utf-8")
        ids = set(re.findall(r'id="([^"]+)"', html))
        assert len(ids) == len(re.findall(r'id="([^"]+)"', html)), f"duplicate id in {page.name}"
        script = SITE / [s for s in refs_of(page).scripts if not s.startswith("http")][-1]
        used = set(re.findall(r'\$\("([^"]+)"\)', script.read_text(encoding="utf-8")))
        assert used and used <= ids, (page.name, used - ids)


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
    assert p.links == ["https://www.coolpc.com.tw/evaluate.php"]  # the shop, nothing else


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
