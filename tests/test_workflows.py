"""Checks for workflows that only the owner triggers by hand."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
NTFY_TEST = ROOT / ".github" / "workflows" / "ntfy-test.yml"


def load(path: Path) -> dict:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    # YAML 1.1 reads the bare key `on` as True
    if True in doc:
        doc["on"] = doc.pop(True)
    return doc


def test_ntfy_test_is_manual_only():
    on = load(NTFY_TEST)["on"]
    assert list(on) == ["workflow_dispatch"]  # no push / schedule / pull_request


def test_ntfy_test_has_least_privilege():
    doc = load(NTFY_TEST)
    assert doc["permissions"] == {"contents": "read"}
    for job in doc["jobs"].values():
        assert "permissions" not in job  # no job widens it


def test_ntfy_test_steps_and_secrets():
    (job,) = load(NTFY_TEST)["jobs"].values()
    steps = job["steps"]
    uses = [s.get("uses", "") for s in steps]
    assert any(u.startswith("actions/checkout@") for u in uses)
    assert any(u.startswith("actions/setup-python@") for u in uses)
    runs = [s.get("run", "") for s in steps]
    assert "pip install -r requirements.txt" in runs
    (send,) = [s for s in steps if "--test-ntfy" in s.get("run", "")]
    assert send["run"].strip() == "python -m scraper.notify --test-ntfy"
    assert send["env"] == {"NTFY_TOPIC": "${{ secrets.NTFY_TOPIC }}",
                           "NTFY_SERVER": "${{ secrets.NTFY_SERVER }}"}
    assert "continue-on-error" not in send  # a missing secret must fail the job


def test_missing_topic_in_actions_says_what_to_set(capsys):
    from scraper import notify

    assert notify.send_test_ntfy(object(), env={"GITHUB_ACTIONS": "true", "NTFY_TOPIC": ""}) == 1
    out = capsys.readouterr().out
    assert out.startswith("::error::") and "請先設定 NTFY_TOPIC" in out


def test_notify_doc_points_to_the_workflow():
    doc = (ROOT / "docs" / "NOTIFY.md").read_text(encoding="utf-8")
    section = doc[doc.index("### 3-4"):doc.index("### 通知長相")]
    assert "ntfy-test" in section and "Run workflow" in section
    # the workflow is the main way; the local command is only a note
    assert section.index("ntfy-test") < section.index("--test-ntfy")
    assert "> 備註" in section[section.index("--test-ntfy") - 200:section.index("--test-ntfy")]
