"""ntfy channel of scraper.notify (HTTP is mocked; nothing is sent)."""

import json

import pytest
import requests

from scraper import notify

NOW = "2026-12-11T18:17:00+08:00"
TOPIC = "pcpt-test-topic-0123456789abcdef"


def item(id, name, price, prev=None, flags=None):
    return {"id": id, "name": name, "category": "記憶體 RAM", "group": "DDR5", "price": price,
            "prev_price": prev, "flags": flags or []}


def alert(id="r1", name="金士頓 32GB(雙通16GB*2) DDR5-6000", price=12900, target=13000, prev=None):
    w = notify.Watch(rule=notify.Rule.from_dict({"id": id}), target=target)
    return notify.Alert(watch=w, item=item(id, name, price, prev))


class Resp:
    def __init__(self, status):
        self.status_code = status
        self.text = "{}"


class MockSession:
    """Stands in for requests.Session: records every POST."""

    def __init__(self, status=200, exc=None):
        self.status, self.exc, self.calls = status, exc, []

    def post(self, url, json=None, headers=None, timeout=None):
        self.calls.append({"url": url, "json": json, "headers": headers or {}, "timeout": timeout})
        if self.exc:
            raise self.exc
        return Resp(self.status)


@pytest.fixture(autouse=True)
def _pages_url(monkeypatch):
    monkeypatch.delenv("SITE_URL", raising=False)
    monkeypatch.setenv("GITHUB_REPOSITORY", "iamman307/pc-price-tracker")


# -- request shape ---------------------------------------------------------------

def test_json_publish_to_server_root():
    s = MockSession()
    ch = notify.NtfyPush(s, TOPIC, None)
    assert ch.available()
    assert ch.send([alert()]) != []
    (call,) = s.calls
    assert call["url"] == "https://ntfy.sh"                 # root URL: topic is NOT in the URL
    assert call["headers"]["Content-Type"] == "application/json"
    assert set(call["headers"]) == {"Content-Type"}         # no Title/Tags headers (encoding)
    body = call["json"]
    assert set(body) == {"topic", "title", "message", "click", "tags", "priority"}
    assert body["topic"] == TOPIC
    assert body["title"] == "1 項零件降價"
    assert body["message"] == "金士頓 32GB(雙通16GB*2) DDR5-6000 $12,900（目標 $13,000）"
    assert body["click"] == "https://iamman307.github.io/pc-price-tracker/"
    assert body["priority"] == 3
    assert isinstance(body["tags"], list) and body["tags"]
    json.dumps(body, ensure_ascii=False)  # serialisable


@pytest.mark.parametrize("server, url", [
    ("", "https://ntfy.sh"),                      # unset secret arrives as ""
    ("https://ntfy.example.com/", "https://ntfy.example.com"),
    ("  https://ntfy.example.com  ", "https://ntfy.example.com"),
])
def test_server_default_and_custom(server, url):
    s = MockSession()
    notify.NtfyPush(s, TOPIC, server).send([alert()])
    assert s.calls[0]["url"] == url


def test_no_click_without_site_url(monkeypatch):
    monkeypatch.delenv("GITHUB_REPOSITORY")
    body = notify.ntfy_payload([alert()], TOPIC)
    assert "click" not in body


# -- merging and truncation -----------------------------------------------------

def test_one_message_per_run():
    s = MockSession()
    alerts = [alert(f"i{n}", f"零件 {n}", 1000 + n, 2000) for n in range(3)]
    assert len(notify.NtfyPush(s, TOPIC).send(alerts)) == 3
    assert len(s.calls) == 1
    body = s.calls[0]["json"]
    assert body["title"] == "3 項零件降價"
    assert body["message"].splitlines() == [f"零件 {n} ${1000 + n:,}（目標 $2,000）" for n in range(3)]


def test_at_most_ten_lines_then_remainder():
    alerts = [alert(f"i{n}", f"零件 {n}", 1000, 2000) for n in range(13)]
    lines = notify.ntfy_payload(alerts, TOPIC)["message"].splitlines()
    assert len(lines) == 11
    assert lines[9].startswith("零件 9 ")
    assert lines[10] == "…還有 3 項"
    assert notify.ntfy_payload(alerts, TOPIC)["title"] == "13 項零件降價"
    ten = notify.ntfy_payload(alerts[:10], TOPIC)["message"].splitlines()
    assert len(ten) == 10 and not ten[-1].startswith("…")


def test_names_shortened_to_40_chars():
    long_name = "名" * 60
    line = notify.ntfy_payload([alert(name=long_name)], TOPIC)["message"]
    shown = line.split(" $")[0]
    assert len(shown) == 40 and shown.endswith("…")
    exact = "字" * 40
    assert notify.ntfy_payload([alert(name=exact)], TOPIC)["message"].startswith(exact + " $")


@pytest.mark.parametrize("prev, price, priority", [
    (None, 900, 3),        # no previous price: default
    (1000, 810, 3),        # 19% drop
    (1000, 800, 4),        # exactly 20%
    (1000, 500, 4),
    (1000, 1000, 3),
])
def test_priority_by_drop(prev, price, priority):
    assert notify.ntfy_payload([alert(price=price, prev=prev, target=10**6)], TOPIC)["priority"] == priority


def test_one_big_drop_raises_whole_message():
    alerts = [alert("a", "A", 990, 10**6, prev=1000), alert("b", "B", 700, 10**6, prev=1000)]
    assert notify.ntfy_payload(alerts, TOPIC)["priority"] == 4


def test_message_holds_only_names_and_prices():
    a = alert()
    a.watch.note = "我的備註"
    body = notify.ntfy_payload([a], TOPIC)
    assert "我的備註" not in body["message"] and a.item["id"] not in body["message"]


# -- missing secret / failures -----------------------------------------------------

@pytest.mark.parametrize("topic", [None, "", "   "])
def test_missing_topic_is_skipped(topic):
    assert not notify.NtfyPush(MockSession(), topic).available()


def test_default_channels_read_env(monkeypatch):
    monkeypatch.setenv("NTFY_TOPIC", TOPIC)
    monkeypatch.setenv("NTFY_SERVER", "https://ntfy.example.com")
    ch = [c for c in notify.default_channels(MockSession()) if c.name == "ntfy"][0]
    assert ch.available() and ch.server == "https://ntfy.example.com"
    monkeypatch.delenv("NTFY_TOPIC")
    ch = [c for c in notify.default_channels(MockSession()) if c.name == "ntfy"][0]
    assert not ch.available()


@pytest.mark.parametrize("session", [
    MockSession(status=500),
    MockSession(status=429),
    MockSession(status=403),
    MockSession(exc=requests.ConnectionError("boom")),
    MockSession(exc=requests.Timeout()),
    MockSession(exc=OSError("network down")),
], ids=["500", "429", "403", "conn", "timeout", "oserror"])
def test_http_failure_is_logged_not_raised(session, capsys):
    assert notify.NtfyPush(session, TOPIC).send([alert()]) == []
    out = capsys.readouterr().out
    assert "ntfy 推播失敗" in out
    assert TOPIC not in out  # the topic is a secret


def test_ntfy_shares_dedupe_state_with_other_channels(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    items = [item("r1", "金士頓 32GB(雙通16GB*2) DDR5-6000", 12900, prev=13500)]
    (d / "latest.json").write_text(json.dumps({"fetched_at": NOW, "items": items}), encoding="utf-8")
    wl = tmp_path / "w.yml"
    wl.write_text("- id: r1\n  target: 13000\n", encoding="utf-8")

    s = MockSession()
    alerts, delivered, written = notify.run(d, wl, NOW, [notify.NtfyPush(s, TOPIC)])
    assert len(delivered) == 1 and written and len(s.calls) == 1
    state = json.loads((d / "alert_state.json").read_text(encoding="utf-8"))
    assert "r1" in state["items"]

    s2 = MockSession()  # within 24h: nothing again
    alerts, delivered, written = notify.run(d, wl, "2026-12-12T10:17:00+08:00", [notify.NtfyPush(s2, TOPIC)])
    assert alerts == [] and s2.calls == []


def test_ntfy_failure_does_not_record_state(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    (d / "latest.json").write_text(json.dumps({"fetched_at": NOW, "items": [item("r1", "x", 100)]}),
                                   encoding="utf-8")
    wl = tmp_path / "w.yml"
    wl.write_text("- id: r1\n  target: 200\n", encoding="utf-8")
    alerts, delivered, _ = notify.run(d, wl, NOW, [notify.NtfyPush(MockSession(status=502), TOPIC)])
    assert len(alerts) == 1 and delivered == []
    state_path = d / "alert_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    assert "r1" not in state.get("items", {})  # next run tries again


# -- python -m scraper.notify --test-ntfy -------------------------------------------

def test_test_ntfy_without_topic_exits_1(capsys):
    assert notify.send_test_ntfy(MockSession(), env={}) == 1
    assert "NTFY_TOPIC" in capsys.readouterr().err


def test_test_ntfy_sends_one_message(capsys):
    s = MockSession()
    assert notify.send_test_ntfy(s, env={"NTFY_TOPIC": TOPIC, "NTFY_SERVER": ""}) == 0
    (call,) = s.calls
    assert call["url"] == "https://ntfy.sh" and call["json"]["topic"] == TOPIC
    assert "測試" in call["json"]["title"]
    assert TOPIC not in capsys.readouterr().out


def test_test_ntfy_failure_exits_1():
    assert notify.send_test_ntfy(MockSession(status=500), env={"NTFY_TOPIC": TOPIC}) == 1


def test_cli_flag(monkeypatch):
    monkeypatch.delenv("NTFY_TOPIC", raising=False)
    assert notify.main(["--test-ntfy"]) == 1
