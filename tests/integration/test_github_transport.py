"""Synthetic gh transport. No credentials, real gh commands or network access."""

import json
import subprocess
from copy import deepcopy

import pytest
from test_github_ci import HEAD, PULL, arguments
from test_github_draft import BASE, PINS, SCOPE, URL
from test_team_chat import FEATURE, site
from typer.testing import CliRunner

from alveo.cli import app


def run(project, mode="--draft", approval=None, *, scope=SCOPE, pins=PINS, deny=False):
    args = [*arguments(project)[:-1], URL, mode, "--connect", *pins]
    if approval:
        args.extend(["--approve-plan", approval])
    result = CliRunner().invoke(app, args, input=json.dumps(scope))
    assert "PRIVATE_RESULT" not in result.output and "Implement API" not in result.output
    assert "No such option" not in result.output, result.output
    assert result.exit_code == (2 if deny else 0), (result.output, result.exception)
    if deny:
        assert not result.stdout
        return
    return json.loads(result.stdout)


@pytest.fixture
def github(tmp_path, monkeypatch):
    binary = tmp_path / "gh"
    binary.write_text("synthetic transport")
    binary.chmod(0o700)
    monkeypatch.setattr("shutil.which", lambda *args, **kwargs: str(binary))
    monkeypatch.setenv("GH_TOKEN", "PRIVATE_RESULT")
    monkeypatch.setenv("GH_HOST", "bad.example")
    check = {
        "__typename": "CheckRun",
        "name": "build",
        "status": "COMPLETED",
        "conclusion": "SUCCESS",
        "checkSuite": {"app": {"databaseId": 42}, "commit": {"oid": HEAD}},
        "log": "run PRIVATE_RESULT",
    }
    target = {
        "oid": HEAD,
        "statusCheckRollup": {"contexts": {"totalCount": 1, "nodes": [check]}},
    }
    prs = {"totalCount": 0, "nodes": []}
    repo = {
        "id": SCOPE["repository_id"],
        "nameWithOwner": "example/widgets",
        "visibility": "PRIVATE",
        "base": {"target": {"oid": BASE}},
        "head": {"target": target},
        "pullRequests": prs,
    }
    data = {"repository": repo, "viewer": {"login": SCOPE["account"]}}
    server = {"calls": [], "writes": [], "data": data, "check": check, "prs": prs}

    def dispatch(args, *, input, env, cwd, timeout, **kwargs):
        assert str(args[0]) == str(binary)
        assert args[1:] == ["api", "graphql", "--hostname", "github.com", "--input", "-"]
        assert str(cwd) == "/" and 0 < timeout <= 30
        assert not kwargs.get("shell") and not {"GH_TOKEN", "GH_HOST", "GH_CONFIG_DIR"} & env.keys()
        request = json.loads(input)
        server["calls"].append(request)
        if "mutation" in request["query"]:
            fields = request["variables"]["input"]
            server["writes"].append(fields)
            pr = {
                "id": "PR_abc",
                "state": "OPEN",
                "isDraft": fields["draft"],
                "url": PULL,
                "title": fields["title"],
                "body": fields["body"],
                "author": {"login": SCOPE["account"]},
                "headRepository": {"id": SCOPE["repository_id"]},
                "headRefName": "feature/api",
                "headRefOid": HEAD,
                "baseRefName": "main",
                "baseRefOid": BASE,
            }
            prs.update(totalCount=1, nodes=[pr])
            if server.get("interrupt"):
                raise subprocess.TimeoutExpired(args, timeout, stderr=b"PRIVATE_RESULT")
            response = {"createPullRequest": {"pullRequest": pr}}
        else:
            assert "query" in request["query"]
            response = data
            if on_read := server.get("on_read"):
                on_read()
        return subprocess.CompletedProcess(args, 0, json.dumps({"data": response}).encode())

    monkeypatch.setattr(subprocess, "run", dispatch)
    return server


def test_preview_is_offline_and_one_authorization_creates_only_the_reviewed_draft(tmp_path, github):
    project = site(tmp_path, spec=True)
    before = (project[0] / FEATURE / "tasks.md").read_bytes()
    preview = run(project)
    assert preview["state"] == "preview" and preview["operation"] == "create-draft"
    assert preview["head"] == HEAD and preview["base_head"] == BASE
    assert preview["required"] == ["42:build"]
    assert github["calls"] == [] and not list(project[1].iterdir())
    proof = run(project, approval=preview["digest"])
    assert proof["state"] == "draft" and proof["url"] == PULL
    assert github["writes"] == [
        {
            "repositoryId": SCOPE["repository_id"],
            "baseRefName": "main",
            "headRefName": "feature/api",
            "title": preview["title"],
            "body": preview["body"],
            "draft": True,
        }
    ]
    assert len(github["calls"]) == 3
    run(project, approval=preview["digest"], deny=True)
    follow = run(project, "--follow")
    assert follow["operation"] == "inspect-ci" and len(github["calls"]) == 3
    report = run(project, "--follow", follow["digest"])
    assert report["state"] == "review" and report["advisory"] is True
    assert report["head"] == HEAD and report["checks"] == ["success"]
    assert "independent" in report["next"]
    run(project, "--follow", follow["digest"], deny=True)
    assert len(github["calls"]) == 4
    assert (project[0] / FEATURE / "tasks.md").read_bytes() == before
    for path in project[1].iterdir():
        assert b"PRIVATE_RESULT" not in path.read_bytes()


def test_timeout_after_creation_requires_fresh_read_and_never_resends(tmp_path, github):
    project = site(tmp_path, spec=True)
    github["interrupt"] = True
    approval = run(project)["digest"]
    run(project, approval=approval, deny=True)
    run(project, approval=approval, deny=True)
    assert run(project)["state"] == "reconcile"
    follow = run(project, "--follow")
    assert follow["operation"] == "reconcile"
    pr = github["prs"]["nodes"][0]
    for key, wrong in [
        ("body", "other"),
        ("author", {"login": "foreign"}),
        ("headRepository", {"id": "fork"}),
        ("url", PULL + "?other"),
        ("headRefOid", BASE),
        ("isDraft", False),
    ]:
        github["prs"]["nodes"] = [{**pr, key: wrong}]
        run(project, "--follow", run(project, "--follow")["digest"], deny=True)
    github["prs"]["nodes"] = [pr]
    proof = run(project, "--follow", run(project, "--follow")["digest"])
    assert proof["state"] == "draft" and proof["url"] == PULL
    assert len(github["writes"]) == 1


def test_scope_and_current_documents_bound_before_any_gh_call(tmp_path, github):
    project = site(tmp_path, spec=True)
    approval = run(project)["digest"]
    for fields in [
        {"account": "different"},
        {"base_head": "a" * 40},
        {"visibility": "PUBLIC"},
        {"repository_id": "R_other"},
        {"base": "../main"},
        {"instruction": "PRIVATE_RESULT"},
    ]:
        run(project, approval=approval, scope={**SCOPE, **fields}, deny=True)
    for pins in [
        PINS + ["--receipt"],
        PINS + ["--ci"],
        PINS + ["--follow"],
        PINS + ["--branch", "other"],
        PINS[:-1] + ["13:build"],
        PINS[:-2],
    ]:
        run(project, approval=approval, pins=pins, deny=True)
    (project[0] / FEATURE / "plan.md").write_text("Drift")
    run(project, approval=approval, deny=True)
    assert not github["calls"] and not list(project[1].iterdir())


def test_changed_remote_or_local_preimage_stops_before_mutation(tmp_path, github):
    project = site(tmp_path, spec=True)
    data = github["data"]
    original = deepcopy(data)
    for obj, change in [
        ("viewer", {"login": "other"}),
        ("repository", {"id": "R_other"}),
        ("repository", {"head": {"target": {"oid": BASE}}}),
        ("repository", {"visibility": "PUBLIC"}),
        ("repository", {"pullRequests": {"totalCount": 1, "nodes": [{}]}}),
    ]:
        data[obj].update(change)
        run(project, approval=run(project)["digest"], deny=True)
        data.update(deepcopy(original))
    github["on_read"] = lambda: (project[0] / FEATURE / "spec.md").write_text("Drift")
    run(project, approval=run(project)["digest"], deny=True)
    assert not github["writes"]


def test_ci_response_bound_to_receipt_app_and_exact_current_revision(tmp_path, github):
    project = site(tmp_path, spec=True)
    run(project, approval=run(project)["digest"])
    check = github["check"]
    check["conclusion"] = "FAILURE"
    report = run(project, "--follow", run(project, "--follow")["digest"])
    assert report["state"] == "investigate" and report["head"] == HEAD
    suite = check["checkSuite"]
    for change in [{"app": {"databaseId": 13}}, {"commit": {"oid": BASE}}]:
        check["checkSuite"] = {**suite, **change}
        run(project, "--follow", run(project, "--follow")["digest"], deny=True)
    check["checkSuite"] = suite
    github["prs"]["nodes"][0]["id"] = "PR_other"
    run(project, "--follow", run(project, "--follow")["digest"], deny=True)
    assert len(github["writes"]) == 1


def test_readback_cannot_substitute_another_matching_draft_after_restart(tmp_path, github):
    project = site(tmp_path, spec=True)

    def substitute():
        if github["writes"]:
            github["prs"]["nodes"][0].update(id="PR_other", url=PULL + "1")

    github["on_read"] = substitute
    run(project, approval=run(project)["digest"], deny=True)
    assert run(project)["state"] == "reconcile"
    run(project, "--follow", run(project, "--follow")["digest"], deny=True)
    assert len(github["writes"]) == 1


def test_receipt_write_failure_leaves_only_reconciliation(tmp_path, github, monkeypatch):
    from alveo.storage import LocalEventStore

    project = site(tmp_path, spec=True)
    original = LocalEventStore.append

    def stop_receipt(self, scope, event, **kwargs):
        if event.kind == "github.drafted":
            raise OSError("PRIVATE_RESULT")
        return original(self, scope, event, **kwargs)

    approval = run(project)["digest"]
    with monkeypatch.context() as patch:
        patch.setattr(LocalEventStore, "append", stop_receipt)
        run(project, approval=approval, deny=True)
    assert len(github["writes"]) == 1
    assert run(project)["state"] == "reconcile"
    run(project, approval=approval, deny=True)
    report = run(project, "--follow", run(project, "--follow")["digest"])
    assert report["state"] == "draft" and len(github["writes"]) == 1


def test_tool_replacement_and_offline_digest_cannot_start_gh(tmp_path, github):
    from test_github_draft import preview

    project = site(tmp_path, spec=True)
    run(project, approval=preview(project)["digest"], deny=True)
    digest = run(project)["digest"]
    (tmp_path / "gh").write_text("different binary")
    run(project, approval=digest, deny=True)
    assert not github["calls"] and not list(project[1].iterdir())


def test_ci_truncation_duplicates_and_ambiguous_checks_are_blocked(tmp_path, github):
    project = site(tmp_path, spec=True)
    run(project, approval=run(project)["digest"])
    check = github["check"]
    rollup = github["data"]["repository"]["head"]["target"]["statusCheckRollup"]
    for count, nodes in [
        (2, [check]),
        (2, [check, check]),
        (0, []),
        (1, [None]),
        (1, [{**check, "conclusion": "PRIVATE_RESULT"}]),
        (1, [{**check, "status": "QUEUED"}]),
    ]:
        rollup["contexts"] = {"totalCount": count, "nodes": nodes}
        run(project, "--follow", run(project, "--follow")["digest"], deny=True)
    assert len(github["writes"]) == 1


def test_follow_records_only_verified_outcomes_bound_to_the_exact_read(tmp_path, github):
    from alveo.orchestration.runs import _project
    from alveo.storage import LocalEventStore

    project = site(tmp_path, spec=True)
    run(project, approval=run(project)["digest"])
    approval = run(project, "--follow")["digest"]
    github["check"].update(status="IN_PROGRESS", conclusion=None)
    report = run(project, "--follow", approval)
    assert report["state"] == "wait" and "id" not in report
    records = LocalEventStore(project[1], create=False).read_events(
        _project(project[0]).scope, after_sequence=0, kinds=("github.ci",)
    )
    assert len(records) == 1 and records[0].causation_id == approval
    assert json.loads(records[0].payload_json) == {
        "head": HEAD,
        "state": "wait",
        "checks": ["pending"],
    }


def test_incomplete_canonical_feature_blocks_offline_and_connected_drafts(tmp_path, github):
    from test_github_draft import preview

    project = site(tmp_path, spec=True)
    (project[0] / FEATURE / "plan.md").rename(tmp_path / "retained-plan.md")
    preview(project, deny=True)
    run(project, deny=True)
    assert not github["calls"] and not list(project[1].iterdir())


@pytest.mark.parametrize("damage", ["missing", "rollback", "missing-checkpoint"])
def test_missing_or_restored_journal_cannot_hide_unknown_write(tmp_path, github, damage):
    from alveo.storage import _DATABASE_NAME, LocalEventStore

    project = site(tmp_path, spec=True)
    store = project[1]
    if damage == "rollback":
        backup = LocalEventStore(store).backup("before.sqlite3")
    github["interrupt"] = True
    approval = run(project)["digest"]
    run(project, approval=approval, deny=True)
    assert run(project)["state"] == "reconcile"
    if damage == "missing-checkpoint":
        (checkpoint,) = store.glob(".github-*")
        checkpoint.rename(tmp_path / "retained-checkpoint")
    else:
        (store / _DATABASE_NAME).rename(tmp_path / "retained-journal")
        if damage == "rollback":
            backup.rename(store / _DATABASE_NAME)
    run(project, deny=True)
    run(project, approval=approval, deny=True)
    assert len(github["calls"]) == 2 and len(github["writes"]) == 1


def test_restoring_pre_read_database_cannot_replay_ci_authorization(tmp_path, github):
    from alveo.storage import _DATABASE_NAME, LocalEventStore

    project = site(tmp_path, spec=True)
    store = project[1]
    run(project, approval=run(project)["digest"])
    approval = run(project, "--follow")["digest"]
    backup = LocalEventStore(store, create=False).backup("before-ci.sqlite3")
    run(project, "--follow", approval)
    (store / _DATABASE_NAME).rename(tmp_path / "retained-journal")
    backup.rename(store / _DATABASE_NAME)
    run(project, "--follow", approval, deny=True)
    assert len(github["calls"]) == 4


def test_interrupted_checkpoint_stops_before_mutation_and_blocks_reentry(
    tmp_path, github, monkeypatch
):
    from alveo.providers.backlog import github_draft

    project = site(tmp_path, spec=True)
    approval = run(project)["digest"]
    publish = github_draft._publish_registration

    def interrupt(fd, content, *, name):
        if github["calls"]:
            raise OSError("checkpoint interrupted")
        return publish(fd, content, name=name)

    with monkeypatch.context() as patch:
        patch.setattr(github_draft, "_publish_registration", interrupt)
        run(project, approval=approval, deny=True)
    run(project, deny=True)
    run(project, approval=approval, deny=True)
    assert len(github["calls"]) == 1 and not github["writes"]
