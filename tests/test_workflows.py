"""Checks for the GitHub Actions workflows."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
NTFY_TEST = WORKFLOWS / "ntfy-test.yml"


def load(path: Path) -> dict:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    # YAML 1.1 reads the bare key `on` as True
    if True in doc:
        doc["on"] = doc.pop(True)
    return doc


def steps_of(name: str) -> list[dict]:
    (job,) = load(WORKFLOWS / name)["jobs"].values()
    return job["steps"]


# -- pages.yml ----------------------------------------------------------------------

def test_pages_retries_only_the_deploy_step():
    # "Fetching artifact metadata failed" left the site 11 hours behind on 2026-12-21
    steps = steps_of("pages.yml")
    uses = [s.get("uses", "") for s in steps]
    # a second upload with the same name would be a different error
    assert sum(u.startswith("actions/upload-pages-artifact@") for u in uses) == 1
    deploys = [s for s in steps if s.get("uses", "").startswith("actions/deploy-pages@")]
    assert [s["id"] for s in deploys] == ["deploy", "deploy2", "deploy3"]
    assert [s.get("if") for s in deploys] == [
        None, "steps.deploy.outcome == 'failure'", "steps.deploy2.outcome == 'failure'"]
    assert [s.get("continue-on-error", False) for s in deploys] == [True, True, False]  # the last one must fail the job
    waits = [s for s in steps if s.get("run", "").startswith("sleep ")]
    assert [s["if"] for s in waits] == [s["if"] for s in deploys[1:]]
    url = load(WORKFLOWS / "pages.yml")["jobs"]["deploy"]["environment"]["url"]
    for s in deploys:
        assert f"steps.{s['id']}.outputs.page_url" in url


def test_pages_records_the_last_successful_check():
    doc = load(WORKFLOWS / "pages.yml")
    assert doc["permissions"] == {"contents": "read", "pages": "write", "id-token": "write", "actions": "read"}
    steps = steps_of("pages.yml")
    (check,) = [s for s in steps if "checked.json" in s.get("run", "")]
    assert "workflows/scrape.yml/runs?status=success" in check["run"]
    assert "|| true" in check["run"]                    # the API being down must not stop a deploy
    assert '{"checked_at": "%s"}' in check["run"]       # what common.js reads
    assert "checked_at" in (ROOT / "site" / "common.js").read_text(encoding="utf-8")
    upload = next(i for i, s in enumerate(steps) if "upload-pages-artifact" in s.get("uses", ""))
    assert steps.index(check) < upload


# -- all workflows ------------------------------------------------------------------

def test_actions_run_on_a_supported_node():
    # these majors still run on Node 20, which GitHub is removing from its runners
    node20 = {"actions/checkout@v4", "actions/setup-python@v5", "actions/configure-pages@v5",
              "actions/deploy-pages@v4", "actions/upload-pages-artifact@v3", "actions/upload-pages-artifact@v4"}
    for path in WORKFLOWS.glob("*.yml"):
        used = set(re.findall(r"uses:\s*(\S+)", path.read_text(encoding="utf-8")))
        assert used and not used & node20, path.name


def test_tests_workflow_is_read_only_and_ignores_data_commits():
    doc = load(WORKFLOWS / "tests.yml")
    assert doc["permissions"] == {"contents": "read"}
    assert doc["on"]["push"] == {"branches": ["main"], "paths-ignore": ["data/**"]}
    assert "secrets." not in (WORKFLOWS / "tests.yml").read_text(encoding="utf-8")
    assert any("pytest" in s.get("run", "") for s in steps_of("tests.yml"))


# -- ntfy-test.yml --------------------------------------------------------------------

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
