"""One private merge and pinned retest per approved integration."""

import json
from pathlib import Path

import pytest
import test_astro_balanced as astro_fixture
import test_project_balanced as project_fixture
from test_chat_accept import command, invoke, ready, reviewed_pair
from test_chat_delivery import REQUEST, SOURCE, TEST, runner
from test_coordinator import view
from typer.testing import CliRunner

from alveo.cli import app
from alveo.providers.runtimes import testbox

OWNER = "# owner note\n" + SOURCE
MERGED = "# owner note\ndef f():\n    return 1\n"


def args(paths, task=REQUEST, approval=None):
    options = command(paths, task, approval)
    options[1] = "resolve"
    return options


def resolve(paths, approval=None, *, task=REQUEST, deny=False):
    output = CliRunner().invoke(app, args(paths, task, approval))
    if deny:
        assert output.exit_code == 2 and "No such command" not in output.output, output
        return output.output
    assert output.exit_code == 0, (output.output, output.exception)
    return json.loads(output.stdout)


def stale(tmp_path, monkeypatch):
    paths, original = ready(tmp_path, monkeypatch)
    (paths[0] / "app.py").write_text(OWNER)
    return paths, original


def test_preview_is_read_only_and_installed(tmp_path, monkeypatch, wheel_cli, installed_command):
    paths, _ = stale(tmp_path, monkeypatch)
    preview = json.loads(installed_command(wheel_cli, *args(paths)))
    assert preview == resolve(paths)
    assert preview["state"] == "preview"
    assert preview["tasks"] == [REQUEST]
    assert preview["changes"] == {"app.py": MERGED}
    assert preview["files"] == {"app.py": OWNER, "test_app.py": TEST}
    assert not Path(preview["worktree"]).exists()


def test_only_fresh_grant_retests_exact_bytes_and_returns_private_patch(tmp_path, monkeypatch):
    paths, original = stale(tmp_path, monkeypatch)
    seen = runner(monkeypatch, "passed")
    preview = resolve(paths)
    resolve(paths, original["patch_sha256"], deny=True)
    assert not Path(preview["worktree"]).exists()
    receipt = resolve(paths, preview["digest"])
    assert receipt["state"] == "passed" and receipt["tests"] == 1
    assert receipt["accepted"] is False and receipt["next"] == "needs-independent-review"
    assert Path(receipt["artifact"]).read_bytes() == receipt["patch"].encode()
    assert "+    return 1" in receipt["patch"] and " # owner note" in receipt["patch"]
    tree = Path(receipt["worktree"])
    assert tree == Path(preview["worktree"])
    assert (tree / "app.py").read_text() == MERGED
    assert (tree.parent / "base/app.py").read_text() == OWNER
    assert (Path(original["worktree"]) / "app.py").read_text() == SOURCE.replace("0", "1")
    assert resolve(paths) == receipt
    resolve(paths, preview["digest"], deny=True)
    invoke(paths, approval=preview["digest"], deny=True)
    assert seen == [{"app.py": MERGED, "test_app.py": TEST}]
    assert (paths[0] / "app.py").read_text() == OWNER
    assert view(paths)["delivery"][0]["conflict"]["decision"] == "needs-independent-review"
    (tree / "app.py").write_text("tampered")
    resolve(paths, deny=True)


def test_one_ambiguous_hunk_stops_every_task(tmp_path, monkeypatch):
    paths, checklist = reviewed_pair(tmp_path, monkeypatch)
    before = checklist.read_bytes()
    (paths[0] / "app.py").write_text(OWNER)
    (paths[0] / "other.py").write_text(SOURCE.replace("0", "8"))
    seen = runner(monkeypatch)
    assert "manual" in resolve(paths, task="T001", deny=True).lower()
    assert not seen and checklist.read_bytes() == before


def test_multi_task_retest_includes_unchanged_peer_and_context(tmp_path, monkeypatch):
    paths, checklist = reviewed_pair(tmp_path, monkeypatch)
    before = checklist.read_bytes()
    (paths[0] / "app.py").write_text(OWNER)
    seen = runner(monkeypatch, "passed")
    preview = resolve(paths, task="T002")
    assert sorted(preview["tasks"]) == ["T001", "T002"]
    assert resolve(paths, preview["digest"], task="T002")["state"] == "passed"
    assert seen == [
        {
            "app.py": MERGED,
            "other.py": SOURCE.replace("0", "1"),
            "test_app.py": TEST,
            "test_other.py": TEST.replace("from app", "from other"),
        }
    ]
    assert checklist.read_bytes() == before and (paths[0] / "other.py").read_text() == SOURCE


@pytest.mark.parametrize("target", ["app.py", "test_app.py", REQUEST])
def test_changed_input_invalidates_grant_before_reservation(tmp_path, monkeypatch, target):
    paths, _ = stale(tmp_path, monkeypatch)
    preview = resolve(paths)
    file = paths[0] / target
    file.write_text("# changed\n" + file.read_text())
    resolve(paths, preview["digest"], deny=True)
    assert not Path(preview["worktree"]).exists()


def test_failing_retest_never_returns_a_patch_or_repeats(tmp_path, monkeypatch):
    paths, _ = stale(tmp_path, monkeypatch)
    seen = runner(monkeypatch, "failed")
    digest = resolve(paths)["digest"]
    receipt = resolve(paths, digest)
    assert receipt["state"] == "failed" and receipt["next"] == "manual-review"
    assert "artifact" not in receipt and "patch" not in receipt
    assert resolve(paths) == receipt
    resolve(paths, digest, deny=True)
    assert len(seen) == 1 and (paths[0] / "app.py").read_text() == OWNER


@pytest.mark.parametrize("damage", ["drift", "zero", "interrupted", "tree"])
def test_uncertain_test_requires_reconciliation_even_after_restart(tmp_path, monkeypatch, damage):
    paths, _ = stale(tmp_path, monkeypatch)
    preview = resolve(paths)
    target = paths[0] / "app.py"

    def interrupt(files, profile, *, current):
        current()
        if damage == "interrupted":
            raise ValueError("lost runner")
        if damage == "drift":
            target.write_text("# concurrent edit\n" + OWNER)
        if damage == "tree":
            (Path(preview["worktree"]) / "app.py").write_text("tampered")
        return {"status": "passed", "tests": 0 if damage == "zero" else 1}

    monkeypatch.setattr(testbox, "run_tests", interrupt)
    resolve(paths, preview["digest"], deny=True)
    assert Path(preview["worktree"]).exists()
    assert view(paths)["delivery"][0]["conflict"]["decision"] == "reconcile"
    assert resolve(paths)["state"] == "reconcile"
    resolve(paths, preview["digest"], deny=True)
    assert target.read_text() == ("# concurrent edit\n" if damage == "drift" else "") + OWNER


def test_unavailable_isolation_cannot_consume_the_test(tmp_path, monkeypatch):
    paths, _ = stale(tmp_path, monkeypatch)
    preview = resolve(paths)

    def unavailable(profile):
        raise ValueError("unavailable")

    monkeypatch.setattr(testbox, "preflight", unavailable)
    resolve(paths, preview["digest"], deny=True)
    assert not Path(preview["worktree"]).exists()
    assert resolve(paths) == preview


def test_cancellation_between_review_and_grant_prevents_retest(tmp_path, monkeypatch):
    from test_chat_delivery import call

    from alveo.orchestration.runs import cancel_run, enqueue_request_run

    paths, _ = stale(tmp_path, monkeypatch)
    parent = next(row["parent"] for row in call(paths)["results"] if row["state"] == "proposed")
    enqueue_request_run(paths[0], REQUEST, paths[1], parent)
    preview = resolve(paths)
    cancel_run(*paths, parent, provider="none")
    resolve(paths, preview["digest"], deny=True)
    assert not Path(preview["worktree"]).exists()


project_selection = project_fixture.selection
astro_selection = astro_fixture.selection


def reviewed_adapter(paths, body, source, answer):
    from test_balanced import APPROVE, advance
    from test_chat_delivery import LATER, approve, call, integrate, result

    target = paths[0] / answer["files"][0]["path"]
    target.write_text("// title\n// retained\n" + source)
    answer["files"][0]["content"] = "// title\n// retained\n" + answer["files"][0]["content"]
    reservation = approve(paths, body)
    group = reservation["group"]
    (op,) = reservation["calls"]
    result(paths, op, answer)
    advance(paths, group, op, "test")
    (review,) = advance(paths, group, op, "review")["calls"]
    result(paths, review, APPROVE, LATER)
    assert call(paths, {**integrate(op), "group": group})["state"] == "passed"
    target.write_text("// owner\n// retained\n" + source)
    return resolve(paths)


def test_project_retest_displays_exact_private_command_and_rechecks_it(
    project_selection, monkeypatch
):
    from alveo.providers.runtimes import project_checks

    paths, body, settings = project_selection
    seen = []

    def check(image, argv, files, *, current):
        current()
        assert list(argv) == project_fixture.ARGV
        seen.append(files)
        return {"status": "passed", "tests": 2}

    monkeypatch.setattr(project_checks, "preflight", lambda image: None)
    monkeypatch.setattr(project_checks, "run", check)
    preview = reviewed_adapter(paths, body, project_fixture.SOURCE, project_fixture.proposal())
    assert preview.get("project_check", {}).get("argv") == project_fixture.ARGV
    original = settings.read_text()
    settings.write_text(original + " ")
    resolve(paths, preview["digest"], deny=True)
    settings.write_text(original)
    assert resolve(paths, preview["digest"])["state"] == "passed"
    assert len(seen) == 3
    assert seen[-1]["sum.js"] == "// owner\n// retained\nmodule.exports = (a,b) => a + b;\n"


def test_astro_retest_displays_inventory_and_requires_both_checks(astro_selection, monkeypatch):
    from copy import deepcopy

    from alveo.providers.runtimes import astro

    paths, body, _, inventory = astro_selection
    seen = []

    def check(root, cache, store, checks, digest, files, current):
        current()
        seen.append(files)
        return {"status": "passed", "tests": 2 if len(seen) < 3 else 1}

    monkeypatch.setattr(astro, "run_snapshot", check)
    preview = reviewed_adapter(paths, body, "Sample", deepcopy(astro_fixture.ANSWER))
    assert preview.get("astro") == inventory
    resolve(paths, preview["digest"], deny=True)
    assert resolve(paths)["state"] == "reconcile"
    assert seen[-1][astro_fixture.PAGE] == "// owner\n// retained\n<h1>New version</h1>"


def interrupted_merge(paths, monkeypatch):
    def interrupted(files, profile, *, current):
        current()
        raise ValueError("runner interrupted")

    monkeypatch.setattr(testbox, "run_tests", interrupted)
    resolve(paths, resolve(paths)["digest"], deny=True)
    assert resolve(paths)["state"] == "reconcile"


@pytest.mark.parametrize("other_request", [False, True])
def test_unresolved_merge_holds_reassignment_and_overlapping_files(
    tmp_path, monkeypatch, other_request
):
    from test_chat_delivery import SCOPE, call, order

    paths, _ = stale(tmp_path, monkeypatch)
    interrupted_merge(paths, monkeypatch)
    body = order(paths)
    if other_request:
        (paths[0] / "other.md").write_text("Fix the API.")
        body.update(request="other.md", code={"other.md": SCOPE})
    call(paths, body, deny=True)
    assert resolve(paths)["state"] == "reconcile"


def test_reverting_owner_edits_cannot_bypass_an_unresolved_merge(tmp_path, monkeypatch):
    paths, _ = stale(tmp_path, monkeypatch)
    interrupted_merge(paths, monkeypatch)
    (paths[0] / "app.py").write_text(SOURCE)
    invoke(paths, deny=True)
    assert view(paths)["delivery"][0]["conflict"]["decision"] == "reconcile"
    assert (paths[0] / "app.py").read_text() == SOURCE


@pytest.mark.parametrize("outcome", ["passed", "failed"])
def test_activity_expires_unspent_approval_but_preserves_completed_merge(
    tmp_path, monkeypatch, outcome
):
    from test_chat_delivery import ARCH, FIXED, LATER, call
    from test_team_chat import thread

    paths, _ = stale(tmp_path, monkeypatch)
    seen = runner(monkeypatch, outcome)
    expired = resolve(paths)
    call(paths, {"action": "observe", "thread": thread(paths, ARCH, LATER)})
    resolve(paths, expired["digest"], deny=True)
    fresh = resolve(paths)
    receipt = resolve(paths, fresh["digest"])
    call(paths, {"action": "observe", "thread": thread(paths, ARCH, FIXED)})
    assert resolve(paths) == receipt
    assert view(paths)["delivery"][0]["conflict"]["decision"] == receipt["next"]
    resolve(paths, fresh["digest"], deny=True)
    assert len(seen) == 1


def test_malformed_result_cannot_release_an_unresolved_merge(tmp_path, monkeypatch):
    from test_chat_delivery import call, order

    from alveo.orchestration.chat_events import chat_history
    from alveo.orchestration.runs import _digest
    from alveo.storage import EventInput, LocalEventStore

    paths, original = stale(tmp_path, monkeypatch)
    interrupted_merge(paths, monkeypatch)
    with chat_history(*paths) as log:
        journal = LocalEventStore(paths[1], create=False)
        claim = journal.latest_event(
            log.project.scope, kind="codex.merge-claim", correlation_id=log.binding
        )
        journal.append(
            log.project.scope,
            EventInput(
                kind="codex.merge-tested",
                actor_id="local-cli",
                event_id=_digest(["codex.merge-tested", log.binding, original["key"]]),
                correlation_id=log.binding,
                causation_id=claim.event_id,
                payload={"report": {"status": "passed", "tests": 0}},
            ),
        )
    call(paths, order(paths), deny=True)
    (paths[0] / "app.py").write_text(SOURCE)
    invoke(paths, deny=True)


def test_matching_completed_merge_releases_the_scope_for_review(tmp_path, monkeypatch):
    from test_chat_delivery import call, order

    paths, _ = stale(tmp_path, monkeypatch)
    runner(monkeypatch, "passed")
    assert resolve(paths, resolve(paths)["digest"])["state"] == "passed"
    assert call(paths, order(paths))["state"] == "preview"
