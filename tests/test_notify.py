import json
from pathlib import Path

import pytest

from scraper import notify

ROOT = Path(__file__).resolve().parent.parent
NOW = "2026-12-11T18:17:00+08:00"


def item(id, name, price, category="記憶體 RAM", group="DDR5", flags=None, prev=None):
    return {"id": id, "name": name, "category": category, "group": group, "price": price,
            "prev_price": prev, "flags": flags or []}


ITEMS = [
    item("r1", "金士頓 32GB(雙通16GB*2) DDR5-6000", 12900, prev=13500),
    item("r2", "海盜船 32G(16G*2)DDR5-6000", 12500, flags=["suspect"]),   # cheaper but suspect
    item("r3", "UMAX 32GB(雙通16GB*2) DDR5 5600", 12990),
    item("s1", "金士頓 NV3 2TB", 6900, category="固態硬碟 M.2｜SSD", group="M.2 PCIe 4.0"),
    item("s2", "Acer RE100 2TB", 6500, category="固態硬碟 M.2｜SSD", group="2.5吋 SATA3"),
]

WATCHLIST = """
- note: DDR5 16G×2
  category: '記憶體'
  match: 'DDR5.*16GB?\\s*[*x×]\\s*2|16GB?\\s*[*x×]\\s*2.*DDR5'
  target: 13000
- note: NVMe 2TB
  category: '固態硬碟'
  group: 'M\\.2'
  match: '2TB'
  target: 7000
- match: 'RTX\\s*5070\\s*Ti'
  target: 26000
"""


class Resp:
    def __init__(self, status, body=None):
        self.status_code = status
        self._body = body or {}
        self.text = json.dumps(self._body)

    def json(self):
        return self._body


class FakeSession:
    """Records POSTs; `routes` maps URL substring -> status code or exception."""

    def __init__(self, routes=None):
        self.routes = routes or {}
        self.calls = []

    def post(self, url, headers=None, json=None, timeout=None):
        self.calls.append((url, headers, json))
        for frag, res in self.routes.items():
            if frag in url:
                if isinstance(res, Exception):
                    raise res
                return Resp(res, {"html_url": "https://github.com/x/y/issues/1"})
        if url.endswith("/labels"):
            return Resp(201)
        if url.endswith("/issues"):
            return Resp(201, {"html_url": "https://github.com/x/y/issues/1"})
        return Resp(200)

    def urls(self, frag):
        return [c for c in self.calls if frag in c[0]]


@pytest.fixture
def data(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    (d / "latest.json").write_text(json.dumps({"fetched_at": NOW, "items": ITEMS}), encoding="utf-8")
    wl = tmp_path / "watchlist.yml"
    wl.write_text(WATCHLIST, encoding="utf-8")
    return d, wl


def channels(session, gh=True, line=True):
    return [notify.GitHubIssues(session, "ghtoken" if gh else None, "iamman307/pc-price-tracker"),
            notify.LinePush(session, "linetoken" if line else None, "Uabc" if line else None)]


# -- watchlist ----------------------------------------------------------------

def test_default_watchlist_is_valid():
    wl = notify.load_watchlist(ROOT / "config" / "watchlist.yml")
    assert all(w.target > 0 for w in wl)


def test_watchlist_commented_examples_are_valid(tmp_path):
    """The commented-out examples must stay valid once the user uncomments them."""
    lines = (ROOT / "config" / "watchlist.yml").read_text(encoding="utf-8").splitlines()
    start = next(i for i, l in enumerate(lines) if l.startswith("# - note:"))
    ex = [l[2:] if l.startswith("# ") else "" for l in lines[start:]]
    p = tmp_path / "wl.yml"
    p.write_text("\n".join(ex) + "\n", encoding="utf-8")
    wl = notify.load_watchlist(p)
    assert len(wl) >= 2
    assert all(w.target > 0 for w in wl)


@pytest.mark.parametrize("text, msg", [
    ("- match: x\n", "target"),
    ("- match: x\n  target: -1\n", "target"),
    ("- target: 100\n", "擇一"),
    ("match: x\n", "清單"),
    ("- match: '('\n  target: 1\n", "正規式"),
    ("- [unclosed\n", "YAML"),
])
def test_bad_watchlist(tmp_path, text, msg):
    p = tmp_path / "w.yml"
    p.write_text(text, encoding="utf-8")
    with pytest.raises(notify.ConfigError, match=msg):
        notify.load_watchlist(p)


def test_missing_or_empty_watchlist_means_no_rules(tmp_path):
    assert notify.load_watchlist(tmp_path / "nope.yml") == []
    (tmp_path / "e.yml").write_text("# nothing\n", encoding="utf-8")
    assert notify.load_watchlist(tmp_path / "e.yml") == []


# -- selection ----------------------------------------------------------------

def test_cheapest_non_suspect_at_or_below_target(data):
    _, wl = data
    alerts = notify.find_alerts(notify.load_watchlist(wl), ITEMS, {}, NOW)
    assert [a.item["id"] for a in alerts] == ["r1", "s1"]
    assert [o["id"] for o in alerts[0].others] == ["r3"]  # suspect r2 excluded entirely
    assert "金士頓" in alerts[0].title and "$12,900" in alerts[0].title and "$13,000" in alerts[0].title


def test_price_equal_to_target_triggers():
    w = notify.Watch(rule=notify.Rule.from_dict({"id": "r1"}), target=12900)
    assert len(notify.find_alerts([w], ITEMS, {}, NOW)) == 1
    w.target = 12899
    assert notify.find_alerts([w], ITEMS, {}, NOW) == []


def test_24h_dedupe_per_item():
    w = notify.Watch(rule=notify.Rule.from_dict({"id": "r1"}), target=13000)
    state = {"items": {"r1": {"alerted_at": "2026-12-10T18:17:01+08:00"}}}
    assert notify.find_alerts([w], ITEMS, state, NOW) == []          # 23h59m ago
    state["items"]["r1"]["alerted_at"] = "2026-12-10T18:17:00+08:00"
    assert len(notify.find_alerts([w], ITEMS, state, NOW)) == 1      # exactly 24h ago


def test_same_item_from_two_rules_alerts_once():
    w1 = notify.Watch(rule=notify.Rule.from_dict({"id": "r1"}), target=13000)
    w2 = notify.Watch(rule=notify.Rule.from_dict({"match": "金士頓 32GB"}), target=13000)
    assert len(notify.find_alerts([w1, w2], ITEMS, {}, NOW)) == 1


def test_record_prunes_old_entries():
    a = notify.Alert(watch=notify.Watch(rule=notify.Rule.from_dict({"id": "r1"}), target=13000),
                     item=ITEMS[0])
    state = {"items": {"old": {"alerted_at": "2026-12-01T10:00:00+08:00"},
                       "recent": {"alerted_at": "2026-12-09T10:00:00+08:00"}}}
    new = notify.record(state, [a], NOW)
    assert set(new["items"]) == {"recent", "r1"}
    assert new["items"]["r1"]["alerted_at"] == NOW


# -- channels -----------------------------------------------------------------

def test_run_sends_issue_per_alert_and_one_line_message(data, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "iamman307/pc-price-tracker")
    d, wl = data
    s = FakeSession()
    alerts, delivered, written = notify.run(d, wl, NOW, channels(s))
    assert len(alerts) == len(delivered) == 2 and written

    issues = s.urls("/issues")
    assert len(issues) == 2
    url, headers, body = issues[0]
    assert url == "https://api.github.com/repos/iamman307/pc-price-tracker/issues"
    assert headers["Authorization"] == "Bearer ghtoken"
    assert body["labels"] == ["price-alert"]
    assert "$12,900" in body["title"]
    assert "https://iamman307.github.io/pc-price-tracker/item.html?id=r1" in body["body"]

    pushes = s.urls("api.line.me")
    assert len(pushes) == 1  # merged into ONE message
    url, headers, body = pushes[0]
    assert url == "https://api.line.me/v2/bot/message/push"
    assert headers["Authorization"] == "Bearer linetoken"
    assert body["to"] == "Uabc" and len(body["messages"]) == 1
    text = body["messages"][0]["text"]
    assert "2 筆" in text and "DDR5 16G×2" in text and "NVMe 2TB" in text

    state = json.loads((d / "alert_state.json").read_text(encoding="utf-8"))
    assert set(state["items"]) == {"r1", "s1"}

    # second run inside 24h: nothing sent, nothing written
    s2 = FakeSession()
    alerts, delivered, written = notify.run(d, wl, "2026-12-12T10:17:00+08:00", channels(s2))
    assert alerts == [] and not written and s2.calls == []


def test_line_429_is_logged_not_fatal_and_issue_still_counts(data, capsys):
    d, wl = data
    s = FakeSession({"api.line.me": 429})
    alerts, delivered, written = notify.run(d, wl, NOW, channels(s))
    assert len(delivered) == 2 and written
    assert "429" in capsys.readouterr().out


def test_issue_failure_does_not_stop_line(data):
    d, wl = data
    s = FakeSession({"/issues": 500})
    alerts, delivered, written = notify.run(d, wl, NOW, channels(s))
    assert len(s.urls("api.line.me")) == 1
    assert len(delivered) == 2  # LINE delivered them


def test_exception_in_one_channel_does_not_stop_other(data):
    d, wl = data
    s = FakeSession({"api.line.me": ConnectionError("boom")})
    alerts, delivered, written = notify.run(d, wl, NOW, channels(s))
    assert len(delivered) == 2 and len(s.urls("/issues")) == 2


def test_all_channels_fail_means_retry_next_run(data):
    d, wl = data
    s = FakeSession({"/issues": 500, "api.line.me": 500})
    alerts, delivered, written = notify.run(d, wl, NOW, channels(s))
    assert delivered == []
    assert not (d / "alert_state.json").exists() or \
        json.loads((d / "alert_state.json").read_text())["items"] == {}


def test_missing_line_secrets_skips_line_silently(data, capsys):
    d, wl = data
    s = FakeSession()
    notify.run(d, wl, NOW, channels(s, line=False))
    assert s.urls("api.line.me") == []
    assert "LINE" not in capsys.readouterr().out


def test_no_channels_records_nothing(data):
    d, wl = data
    s = FakeSession()
    alerts, delivered, written = notify.run(d, wl, NOW, channels(s, gh=False, line=False))
    assert len(alerts) == 2 and delivered == [] and not written and s.calls == []


def test_dry_run_sends_nothing(data):
    d, wl = data
    s = FakeSession()
    alerts, delivered, written = notify.run(d, wl, NOW, channels(s), dry_run=True)
    assert len(alerts) == 2 and s.calls == [] and not written


def test_missing_latest_is_config_error(tmp_path):
    with pytest.raises(notify.ConfigError):
        notify.run(tmp_path, tmp_path / "w.yml", NOW, [])


def test_main_exit_codes(data, tmp_path, monkeypatch):
    d, wl = data
    for k in ("GITHUB_TOKEN", "LINE_CHANNEL_ACCESS_TOKEN", "LINE_USER_ID", "NTFY_TOPIC"):
        monkeypatch.delenv(k, raising=False)
    out = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    assert notify.main(["--data-dir", str(d), "--watchlist", str(wl), "--now", NOW]) == 0
    kv = dict(line.split("=", 1) for line in out.read_text().splitlines())
    assert kv == {"alerts": "2", "delivered": "0", "state_changed": "false"}
    bad = tmp_path / "bad.yml"
    bad.write_text("- match: x\n", encoding="utf-8")
    assert notify.main(["--data-dir", str(d), "--watchlist", str(bad), "--now", NOW]) == 1


# -- formatting ---------------------------------------------------------------

def test_line_text_is_truncated_under_limit():
    w = notify.Watch(rule=notify.Rule.from_dict({"match": "x"}), target=10**6, note="n" * 50)
    alerts = [notify.Alert(watch=w, item=item(f"i{n}", "名" * 200, 1000 + n)) for n in range(200)]
    text = notify.line_text(alerts)
    assert len(text) <= notify.LINE_MAX_CHARS
    assert "另外" in text and text.startswith("【原價屋降價通知】200 筆")
    assert "…" in text  # long names are shortened


def test_site_url_override(monkeypatch):
    monkeypatch.setenv("SITE_URL", "https://example.com/pc")
    assert notify.item_url({"id": "abc"}) == "https://example.com/pc/item.html?id=abc"
    monkeypatch.delenv("SITE_URL")
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
    assert notify.item_url({"id": "abc"}) is None


def test_bundle_only_price_does_not_trigger_alert():
    items = [
        item("c1", "｛AMD R5 5600X MPK｝(含風扇)【6核/12緒】3.7G(↑4.6G)代理商三年保~搭機價~", 3990,
             category="處理器 CPU", group="AMD AM4 腳位"),
        item("c2", "｛AMD R5 5600X MPK｝(含風扇)【6核/12緒】3.7G(↑4.6G)代理商三年保", 4890,
             category="處理器 CPU", group="AMD AM4 腳位"),
    ]
    w = notify.Watch(rule=notify.Rule.from_dict({"match": "5600X"}), target=4000)
    assert notify.find_alerts([w], items, {}, NOW) == []
    w = notify.Watch(rule=notify.Rule.from_dict({"match": "5600X", "include_bundle": True}), target=4000)
    assert [a.item["id"] for a in notify.find_alerts([w], items, {}, NOW)] == ["c1"]


def test_watchlist_accepts_include_bundle(tmp_path):
    p = tmp_path / "w.yml"
    p.write_text("- match: '5600X'\n  include_bundle: true\n  target: 4000\n", encoding="utf-8")
    assert notify.load_watchlist(p)[0].rule.include_bundle is True
    p.write_text("- match: '5600X'\n  include_bundle: 1\n  target: 4000\n", encoding="utf-8")
    with pytest.raises(notify.ConfigError, match="include_bundle"):
        notify.load_watchlist(p)
