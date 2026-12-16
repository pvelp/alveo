"""Discover private lessons without changing a candidate or its authority."""

import hashlib
import json

import pytest
import test_experience
from test_experience import FEATURE, PRIVATE, _outcomes
from test_learning_sanitization import setup_candidate
from typer.testing import CliRunner

from alveo.cli import app
from alveo.cli.learning_candidates import _binding
from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
runner = CliRunner()


def _arguments(feed, draft, *rights):
    root = feed.root
    store = feed._store.location[0]
    path = root / "baseline.json"
    path.write_text(json.dumps(draft))
    authority = store / "candidate-authority.json"
    authority.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "binding": _binding(feed).model_dump(mode="json"),
                "prepare": dict.fromkeys(
                    ("platform", "user_org", "project", "role", "skills_powers", "task"), "allow"
                ),
                "source_rights": [item.model_dump(mode="json") for item in rights],
            }
        )
    )
    authority.chmod(0o600)
    return [
        "learning",
        "improve",
        str(path),
        "--root",
        str(root),
        "--store",
        str(store),
        "--authority-sha256",
        hashlib.sha256(authority.read_bytes()).hexdigest(),
    ]


def _next_outcome(root, title):
    (root / FEATURE / "tasks.md").write_text(f"- [ ] T001 {title}\n")
    return _outcomes(root, registered=True)[1:]


def test_discovery_uses_newest_accepted_lesson_once_without_activating(tmp_path):
    _, feed, draft, *_, rights = setup_candidate(tmp_path)
    _, earlier = _next_outcome(tmp_path, "Check earlier result")
    _, latest = _next_outcome(tmp_path, "Check later result")
    earlier_rights, latest_rights = [
        rights.model_copy(update={"source_sha256": feed.capture(key).source_sha256})
        for key in (earlier, latest)
    ]
    for key in (latest, earlier):
        feed.observe(key, kind="test-outcome", label="failed")
    feed.observe(latest, kind="test-outcome", label="passed")
    args = _arguments(feed, draft, rights, earlier_rights, latest_rights)
    before = feed._store.head_sequence(feed.scope)
    assert runner.invoke(app, args).exit_code == 2
    result = runner.invoke(app, [*args, "--discover"])
    assert result.exit_code == 0, result.output
    report = json.loads(result.stdout)
    ref = {"event_id": latest, "source_sha256": latest_rights.source_sha256}
    assert report["draft"]["sources"] == [*draft["sources"], ref]
    assert report["draft"]["version"] == "1.0.1"
    assert report["draft"]["patches"] == [
        *draft["patches"],
        "Compare failed tests with the baseline and record each failure.",
    ]
    assert report["lessons"] == [
        {
            "kind": "test-outcome",
            "label": "failed",
            "assessment": "hypothesis",
            "source": ref,
            "patch": report["draft"]["patches"][-1],
            "eval_proposal": "Verify that a failed test is rejected.",
        }
    ]
    assert report["evaluation"] == "needs-evidence" and not report["activated"]
    assert report["preview"]["status"] == "pending-review"
    assert latest not in json.dumps(report["preview"]["procedure"])
    assert earlier not in result.stdout and PRIVATE not in result.stdout
    assert runner.invoke(app, [*args, "--discover"]).stdout == result.stdout
    revision = tmp_path / "revision.json"
    revision.write_text(json.dumps(report["draft"]))
    preview = runner.invoke(app, ["learning", "candidate", "prepare", str(revision), *args[3:]])
    assert preview.exit_code == 0, preview.output
    assert json.loads(preview.stdout)["receipt_id"] == report["preview"]["receipt_id"]
    repeated = runner.invoke(app, ["learning", "improve", str(revision), *args[3:], "--discover"])
    assert json.loads(repeated.stdout)["evaluation"] == "no-change"
    assert feed._store.head_sequence(feed.scope) == before
    _arguments(feed, draft, rights)
    stale = runner.invoke(app, [*args, "--discover"])
    assert stale.exit_code == 2 and latest not in stale.output


def test_baseline_signal_takes_precedence_over_repeated_lesson(tmp_path):
    _, feed, draft, *_, rights = setup_candidate(tmp_path)
    _, latest = _next_outcome(tmp_path, "Follow up")
    extra = rights.model_copy(update={"source_sha256": feed.capture(latest).source_sha256})
    for key in (draft["sources"][0]["event_id"], latest):
        feed.observe(key, kind="reviewer-feedback", label="follow-up")
    args = _arguments(feed, draft, rights, extra)
    result = runner.invoke(app, [*args, "--discover"])
    assert result.exit_code == 0, result.output
    report = json.loads(result.stdout)
    assert report["draft"]["sources"] == draft["sources"]
    assert report["lessons"][0]["source"] == draft["sources"][0]
    assert latest not in result.stdout


@pytest.mark.parametrize(
    "exclude", ["submitted", "uncaptured", "unlicensed", "credit", "lock", "policy", "feature"]
)
def test_discovery_omits_ineligible_observations(tmp_path, exclude, monkeypatch):
    _, feed, draft, *_, rights = setup_candidate(tmp_path)
    if exclude == "lock":
        (tmp_path / "skills.json").write_text('{"revision": 2}')
    if exclude == "policy":
        (tmp_path / "policy.json").write_text('{"revision": 2}')
    if exclude == "feature":
        other = "specs/002-independent"
        (tmp_path / other).mkdir()
        for name in ("spec.md", "plan.md", "tasks.md"):
            (tmp_path / other / name).write_bytes((tmp_path / FEATURE / name).read_bytes())
        monkeypatch.setattr(test_experience, "FEATURE", other)
        _, submitted, accepted = _outcomes(tmp_path, registered=True)
    else:
        submitted, accepted = _next_outcome(tmp_path, "Verify additional evidence")
    event = submitted if exclude == "submitted" else accepted
    signal = feed.observe(event, kind="test-outcome", label="blocked")
    if exclude != "uncaptured":
        feed.capture(event)
    extra = rights.model_copy(
        update={
            "source_sha256": signal.source_sha256,
            "attribution": "Other Authors" if exclude == "credit" else rights.attribution,
        }
    )
    granted = [rights] if exclude == "unlicensed" else [rights, extra]
    args = _arguments(feed, draft, *granted)
    before = feed._store.head_sequence(feed.scope)
    result = runner.invoke(app, [*args, "--discover"])
    assert result.exit_code == 0, result.output
    report = json.loads(result.stdout)
    assert report["evaluation"] == "no-change" and not report["activated"]
    assert "draft" not in report and event not in result.stdout
    assert feed._store.head_sequence(feed.scope) == before
