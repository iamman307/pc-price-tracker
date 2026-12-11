"""Price-drop alerts for ``config/watchlist.yml``.

Usage (after ``python -m scraper.update``):
    python -m scraper.notify                 # read data/latest.json, send alerts
    python -m scraper.notify --dry-run       # print alerts, send nothing, write nothing

For each watchlist rule, the cheapest matching item whose price is at or below
``target`` and that is not flagged ``suspect`` triggers an alert, unless that
item was already alerted within the last 24 hours (``data/alert_state.json``).

Channels are independent: one failing never stops the other, and a channel
whose secrets are missing is skipped silently.

1. GitHub Issue (always on in Actions): one issue per alert, label
   ``price-alert``. Needs ``GITHUB_TOKEN`` and ``GITHUB_REPOSITORY``.
2. LINE Messaging API push (optional): all alerts of one run in ONE message to
   save the free quota. Needs ``LINE_CHANNEL_ACCESS_TOKEN`` and
   ``LINE_USER_ID``. HTTP 429 (quota / rate limit) is logged, never fatal.

Exit codes: 0 ok (channel failures included), 1 bad watchlist or no data.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

import yaml

from scraper.match import Rule, RuleError
from scraper.update import SUSPECT, _atomic_write, _gh_output, now_ts

ALERT_LABEL = "price-alert"
DEDUPE = timedelta(hours=24)
KEEP_STATE = timedelta(days=7)
OTHERS_SHOWN = 10
LINE_PUSH_URL = "https://api.line.me/v2/bot/message/push"
LINE_MAX_CHARS = 5000
GITHUB_API = "https://api.github.com"
HTTP_TIMEOUT = 20


class ConfigError(ValueError):
    pass


def warn(msg: str) -> None:
    # "::warning::" shows up as an annotation in the Actions run summary
    print(f"::warning::{msg}" if os.environ.get("GITHUB_ACTIONS") else f"WARNING: {msg}")


# -- watchlist ---------------------------------------------------------------

@dataclass
class Watch:
    rule: Rule
    target: int
    note: str | None = None

    @property
    def label(self) -> str:
        return self.note or (self.rule.match.pattern if self.rule.match else self.rule.id)


def load_watchlist(path: Path) -> list[Watch]:
    if not path.exists():
        return []
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise ConfigError(f"{path}: YAML 格式錯誤：{e}") from e
    if doc is None:
        return []
    if not isinstance(doc, list):
        raise ConfigError(f"{path}: 最外層必須是清單（每筆以 - 開頭）")
    out = []
    for n, d in enumerate(doc, 1):
        where = f"{path.name} 第 {n} 筆"
        try:
            rule = Rule.from_dict(d, where)
        except RuleError as e:
            raise ConfigError(str(e)) from e
        target = d.get("target")
        if isinstance(target, bool) or not isinstance(target, (int, float)) or target <= 0:
            raise ConfigError(f"{where}: target 必須是正數")
        note = d.get("note")
        out.append(Watch(rule=rule, target=int(target), note=str(note) if note else None))
    return out


# -- alerts ------------------------------------------------------------------

@dataclass
class Alert:
    watch: Watch
    item: dict
    others: list[dict] = field(default_factory=list)  # other eligible matches, cheapest first

    @property
    def title(self) -> str:
        return f"降價：{self.item['name']} ${self.item['price']:,}（目標 ${self.watch.target:,}）"


def _parse_ts(s: str) -> datetime:
    return datetime.fromisoformat(s)


def find_alerts(watchlist: list[Watch], items: list[dict], state: dict, now: str) -> list[Alert]:
    t_now = _parse_ts(now)
    alerted = state.get("items", {})
    alerts, taken = [], set()
    for w in watchlist:
        eligible = [i for i in w.rule.find(items)
                    if i["price"] <= w.target and SUSPECT not in (i.get("flags") or [])]
        if not eligible:
            continue
        best = eligible[0]
        last = alerted.get(best["id"], {}).get("alerted_at")
        if last and t_now - _parse_ts(last) < DEDUPE:
            continue
        if best["id"] in taken:  # two rules hit the same item in one run
            continue
        taken.add(best["id"])
        alerts.append(Alert(watch=w, item=best, others=eligible[1:]))
    return alerts


def record(state: dict, delivered: list[Alert], now: str) -> dict:
    """New state with delivered alerts recorded and entries older than a week dropped."""
    t_now = _parse_ts(now)
    items = {k: v for k, v in state.get("items", {}).items()
             if t_now - _parse_ts(v["alerted_at"]) < KEEP_STATE}
    for a in delivered:
        items[a.item["id"]] = {"alerted_at": now, "price": a.item["price"],
                               "target": a.watch.target, "name": a.item["name"]}
    return {"items": dict(sorted(items.items()))}


# -- formatting --------------------------------------------------------------

def site_url() -> str | None:
    if os.environ.get("SITE_URL"):
        return os.environ["SITE_URL"].rstrip("/") + "/"
    repo = os.environ.get("GITHUB_REPOSITORY")
    if repo and "/" in repo:
        owner, name = repo.split("/", 1)
        return f"https://{owner.lower()}.github.io/{name}/"
    return None


def item_url(item: dict) -> str | None:
    base = site_url()
    return f"{base}item.html?id={item['id']}" if base else None


def issue_body(a: Alert) -> str:
    it = a.item
    lines = [
        f"**{it['name']}**",
        "",
        f"- 現價：**${it['price']:,}**（目標 ${a.watch.target:,}）",
    ]
    if it.get("prev_price"):
        lines.append(f"- 前次價：${it['prev_price']:,}")
    lines.append(f"- 分類：{it['category']}" + (f" / {it['group']}" if it.get("group") else ""))
    if a.watch.note:
        lines.append(f"- 備註：{a.watch.note}")
    url = item_url(it)
    if url:
        lines.append(f"- 走勢：{url}")
    lines.append("- 原價屋：https://www.coolpc.com.tw/evaluate.php")
    if a.others:
        lines += ["", f"同條件其他低於目標價的品項（{len(a.others)} 筆）：", ""]
        lines += [f"- ${o['price']:,} {o['name']}" for o in a.others[:OTHERS_SHOWN]]
        if len(a.others) > OTHERS_SHOWN:
            lines.append(f"- …另外 {len(a.others) - OTHERS_SHOWN} 筆")
    lines += ["", f"_watchlist 規則：`{a.watch.rule.key}`_"]
    return "\n".join(lines)


def line_text(alerts: list[Alert]) -> str:
    head = f"【原價屋降價通知】{len(alerts)} 筆"
    blocks = []
    for a in alerts:
        it = a.item
        name = it["name"] if len(it["name"]) <= 60 else it["name"][:59] + "…"
        b = [f"• {a.watch.label}", f"  {name}", f"  ${it['price']:,}（目標 ${a.watch.target:,}）"]
        url = item_url(it)
        if url:
            b.append(f"  {url}")
        blocks.append("\n".join(b))
    text = head
    for n, b in enumerate(blocks):
        rest = len(blocks) - n
        tail = f"\n\n…另外 {rest} 筆，請看 GitHub Issue"
        if len(text) + 2 + len(b) + (len(tail) if rest > 1 else 0) > LINE_MAX_CHARS:
            return text + tail
        text += "\n\n" + b
    return text


# -- channels ----------------------------------------------------------------

class GitHubIssues:
    name = "GitHub Issue"

    def __init__(self, session, token: str | None, repo: str | None):
        self.s, self.token, self.repo = session, token, repo

    def available(self) -> bool:
        return bool(self.token and self.repo)

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28"}

    def _ensure_label(self) -> None:
        r = self.s.post(f"{GITHUB_API}/repos/{self.repo}/labels", headers=self._headers(),
                        json={"name": ALERT_LABEL, "color": "0e8a16", "description": "降價通知"},
                        timeout=HTTP_TIMEOUT)
        if r.status_code not in (201, 422):  # 422 = already exists
            warn(f"建立 {ALERT_LABEL} label 失敗：HTTP {r.status_code}")

    def send(self, alerts: list[Alert]) -> list[Alert]:
        try:
            self._ensure_label()
        except Exception as e:  # noqa: BLE001
            warn(f"建立 label 失敗：{e!r}")
        sent = []
        for a in alerts:
            try:
                r = self.s.post(f"{GITHUB_API}/repos/{self.repo}/issues", headers=self._headers(),
                                json={"title": a.title, "body": issue_body(a), "labels": [ALERT_LABEL]},
                                timeout=HTTP_TIMEOUT)
                if r.status_code == 201:
                    sent.append(a)
                    print(f"{self.name}：已開 {r.json().get('html_url', '')}")
                else:
                    warn(f"{self.name} 失敗（{a.item['id']}）：HTTP {r.status_code} {r.text[:200]}")
            except Exception as e:  # noqa: BLE001
                warn(f"{self.name} 失敗（{a.item['id']}）：{e!r}")
        return sent


class LinePush:
    name = "LINE"

    def __init__(self, session, token: str | None, user_id: str | None):
        self.s, self.token, self.user_id = session, token, user_id

    def available(self) -> bool:
        return bool(self.token and self.user_id)

    def send(self, alerts: list[Alert]) -> list[Alert]:
        try:
            r = self.s.post(LINE_PUSH_URL, timeout=HTTP_TIMEOUT,
                            headers={"Authorization": f"Bearer {self.token}",
                                     "Content-Type": "application/json"},
                            json={"to": self.user_id,
                                  "messages": [{"type": "text", "text": line_text(alerts)}]})
        except Exception as e:  # noqa: BLE001
            warn(f"LINE 推播失敗：{e!r}")
            return []
        if r.status_code == 200:
            print(f"LINE：已推播 1 則（{len(alerts)} 筆）")
            return list(alerts)
        if r.status_code == 429:
            warn("LINE 回應 429：本月免費訊息額度用完或請求太頻繁，這次略過（不影響其他通知）")
        else:
            warn(f"LINE 推播失敗：HTTP {r.status_code} {r.text[:200]}")
        return []


def default_channels(session) -> list:
    env = os.environ
    return [
        GitHubIssues(session, env.get("GITHUB_TOKEN"), env.get("GITHUB_REPOSITORY")),
        LinePush(session, env.get("LINE_CHANNEL_ACCESS_TOKEN"), env.get("LINE_USER_ID")),
    ]


def dispatch(alerts: list[Alert], channels: list) -> list[Alert]:
    """Send through every available channel; return alerts delivered at least once."""
    delivered: dict[int, Alert] = {}
    for ch in channels:
        if not ch.available():
            continue
        try:
            for a in ch.send(alerts):
                delivered[id(a)] = a
        except Exception as e:  # noqa: BLE001 - one channel must never break another
            warn(f"{ch.name} 發生錯誤：{e!r}")
    return [a for a in alerts if id(a) in delivered]


# -- main --------------------------------------------------------------------

def run(data_dir: Path, watchlist_path: Path, now: str, channels: list,
        dry_run: bool = False) -> tuple[list[Alert], list[Alert], bool]:
    """Returns (alerts, delivered, state_written)."""
    latest_path = data_dir / "latest.json"
    if not latest_path.exists():
        raise ConfigError(f"找不到 {latest_path}，請先執行 scraper.update")
    items = json.loads(latest_path.read_text(encoding="utf-8")).get("items", [])
    watchlist = load_watchlist(watchlist_path)
    state_path = data_dir / "alert_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}

    alerts = find_alerts(watchlist, items, state, now)
    for a in alerts:
        print(f"觸發：{a.title}")
    if dry_run or not alerts:
        return alerts, [], False
    if not any(ch.available() for ch in channels):
        warn("沒有可用的通知管道（缺 GITHUB_TOKEN 與 LINE secrets），不記錄狀態")
        return alerts, [], False

    delivered = dispatch(alerts, channels)
    new_state = record(state, delivered, now)
    if new_state != state:
        _atomic_write(state_path, json.dumps(new_state, ensure_ascii=False, indent=1) + "\n")
        return alerts, delivered, True
    return alerts, delivered, False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m scraper.notify", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", default="data", type=Path)
    ap.add_argument("--watchlist", default="config/watchlist.yml", type=Path)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--now", help="override timestamp (ISO8601), for tests")
    args = ap.parse_args(argv)

    import requests

    try:
        alerts, delivered, written = run(args.data_dir, args.watchlist, args.now or now_ts(),
                                         default_channels(requests.Session()), args.dry_run)
    except ConfigError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    print(f"降價通知：觸發 {len(alerts)} 筆，送出 {len(delivered)} 筆")
    _gh_output(alerts=len(alerts), delivered=len(delivered), state_changed=str(written).lower())
    return 0


if __name__ == "__main__":
    sys.exit(main())
