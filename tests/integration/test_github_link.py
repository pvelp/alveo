"""GitHub task references exercised with synthetic host observations only."""

import json

import pytest
from test_team_chat import FEATURE, site
from typer.testing import CliRunner

from alveo.cli import app

ISSUE = "https://github.com/example/widgets/issues/14"
PULL = "https://github.com/example/widgets/pull/21"
REVISION = "2026-12-15T12:34:56Z"


def link(
    p, url=ISSUE, *, approval=None, receipt=None, revision=REVISION, feature=FEATURE, deny=False
):
    args = [
        "project",
        "github",
        "--root",
        str(p[0]),
        "--store",
        str(p[1]),
        "--feature",
        feature,
        "--task",
        "T001",
        "--url",
        url,
    ]
    if approval:
        args += ["--approve-plan", approval]
    if receipt is not None:
        args += ["--receipt"]
    if revision:
        args += ["--revision", revision]
    result = CliRunner().invoke(app, args, input=json.dumps(receipt) if receipt else "")
    assert result.exit_code == (2 if deny else 0), (result.output, result.exception)
    assert "No such command" not in result.output
    assert "Implement API" not in result.output
    if not deny:
        return json.loads(result.stdout)


@pytest.mark.parametrize("target", [ISSUE, PULL])
def test_reviewed_reference_claim_uncertainty_and_exact_receipt(tmp_path, target):
    p = site(tmp_path, spec=True)
    task_file = p[0] / FEATURE / "tasks.md"
    original = task_file.read_bytes()
    preview = link(p, target)
    assert preview["state"] == "preview"
    assert f"{FEATURE}/tasks.md" in preview["comment"] and "T001" in preview["comment"]
    assert preview["url"] == target and not list(p[1].iterdir())
    digest = preview["digest"]
    link(p, target, approval=digest, revision="2026-12-16T12:34:56Z", deny=True)
    link(p, target + "1", approval=digest, deny=True)
    assert not list(p[1].iterdir())
    fresh = link(p, target, approval=digest)
    assert fresh["state"] == "reserved" and fresh["comment"] == preview["comment"]
    link(p, target, approval=digest, deny=True)
    assert link(p, target)["state"] == "reconcile"
    proof = {"url": target + "#issuecomment-456", "body": preview["comment"]}
    link(p, target, receipt={**proof, "body": "not the same"}, deny=True)
    link(p, target, receipt={**proof, "url": target + "1#issuecomment-456"}, deny=True)
    link(p, target, receipt=proof, approval=digest, deny=True)
    assert task_file.read_bytes() == original
    task_file.write_text("- [x] T004 Replaced\n")
    recorded = link(p, target, receipt=proof)
    assert recorded["state"] == "linked" and recorded["receipt"] == proof["url"]
    assert link(p, target)["state"] == "linked"
    link(p, target, approval=digest, deny=True)
    assert task_file.read_text() == "- [x] T004 Replaced\n"


def test_recheck_source_provider_and_missing_host_observation(tmp_path):
    p = site(tmp_path, spec=True)
    preview = link(p)
    assert link(p, revision=None)["state"] == "unverified"
    link(p, approval=preview["digest"], revision=None, deny=True)
    (p[0] / FEATURE / "plan.md").write_text("Edited after review")
    link(p, approval=preview["digest"], deny=True)
    assert not list(p[1].iterdir())
    other = tmp_path / "other"
    other.mkdir()
    link(site(other), deny=True)


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com.example.com/a/b/issues/1",
        "https://user@github.com/a/b/issues/42",
        "https://github.com/org/../issues/42",
        ISSUE + "?x=3",
        ISSUE + "#fragment",
        "http://github.com/a/b/pull/1",
        "https://github.com/a/b/issues/0",
    ],
)
def test_reject_ambiguous_destinations(tmp_path, url):
    p = site(tmp_path, spec=True)
    link(p, url, deny=True)
    assert not list(p[1].iterdir())


def test_replay_under_an_alias_cannot_issue_another_claim(tmp_path):
    p = site(tmp_path, spec=True)
    approval = link(p)["digest"]
    link(p, approval=approval)
    for alias in (ISSUE.replace("issues", "pull"), ISSUE.replace("widgets", "Widgets")):
        link(p, alias, deny=True)


def test_case_variant_of_feature_cannot_duplicate_claim(tmp_path):
    import shutil

    p = site(tmp_path, spec=True)
    alternate = "specs/001-Site"
    if not (p[0] / alternate).exists():
        shutil.copytree(p[0] / FEATURE, p[0] / alternate)
    link(p, approval=link(p)["digest"])
    link(p, feature=alternate, deny=True)
