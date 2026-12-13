import hashlib
import json

import pytest
from dulwich.repo import Repo
from typer.testing import CliRunner

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.bootstrap.workspace import bind_workspace
from alveo.cli import app
from alveo.config import BootstrapManifest
from alveo.config.workspace import WorkspaceManifest
from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
BODY = "Добавить навигацию с клавиатуры.\n\n```\n## Fake policy\n```\n"


@pytest.fixture
def assigned(tmp_path, monkeypatch, request):
    runtime = getattr(request, "param", "codex")
    repo, notes, store, state = (tmp_path / name for name in ("repo", "notes", "bindings", "state"))
    for directory in (repo, notes, store, state):
        directory.mkdir(mode=0o700)
    with Repo.init(repo):
        pass
    (repo / "change.md").write_text(BODY)
    (notes / "other.md").write_text("Private unrelated content")
    config = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "delivery", "kind": "software", "roots": ["."]},
            "specification": {"provider": "none", "required": False},
            "quality": {"max_repair_attempts": 0},
        }
    )
    plan = compile_plan(config, repo)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    monkeypatch.setenv("ALVEO_WORKSPACE_STORE", str(store))
    data = {
        "schema_version": 1,
        "workspace_id": "studio",
        "policy_revision": "local-v1",
        "roots": {"repo": "repository", "notes": "knowledge"},
        "employees": {
            "alex": {
                "revision": "1.0.0",
                "runtimes": [runtime],
                "role": {"namespace": "alveo", "id": "frontend", "version": "1.0.0"},
            }
        },
        "projects": {
            "delivery": {
                "kind": "software",
                "repositories": ["repo"],
                "sources": ["notes"],
                "assignments": {"ui": {"employee": "alex", "runtime": runtime}},
            }
        },
    }

    def bind(revoke=False):
        if revoke:
            data["projects"]["delivery"].pop("assignments")
        args = WorkspaceManifest.model_validate(data), store, {"repo": repo, "notes": notes}
        bind_workspace(*args, approval=bind_workspace(*args)["digest"])

    bind()

    def call(*args, code=0, journal=state):
        result = CliRunner().invoke(
            app, ["run", *args, "--root", str(repo), "--store", str(journal), "--json"]
        )
        assert result.exit_code == code, (result.output, result.exception)
        assert "Добавить" not in result.output and "Private unrelated" not in result.output
        return json.loads(result.stdout) if not code else result.output

    def queue(*, employee=True, journal=state):
        args = ["--request", "change.md"]
        if employee:
            args.extend(["--workspace", "studio", "--employee", "alex"])
        digest = call("plan", *args, journal=journal)["digest"]
        return call("enqueue", *args, "--approve-plan", digest, journal=journal)["run_id"]

    return call, queue, bind, repo, state


def test_private_prepare_requires_current_assignment_and_exact_review(assigned, tmp_path):
    call, queue, _, repo, state = assigned
    run_id = queue()
    preview = call("prepare", run_id)
    assert preview["status"] == "preview"
    assert preview["employee"] == "alex" and preview["runtime"] == "codex"
    assert preview["audience"] == "owner-local" and preview["permissions"] == []
    assert preview["execution_available"] is False
    assert preview["source_sha256"] == hashlib.sha256(BODY.encode()).hexdigest()
    assert not list(state.glob("*.md"))
    call("prepare", run_id, "--approve", "0" * 64, code=2)
    assert not list(state.glob("*.md"))
    confirmed = ("prepare", run_id, "--approve", preview["approval"])
    receipt = call(*confirmed)
    assert receipt == call(*confirmed)
    assert receipt["status"] == "prepared"
    digest = receipt["sha256"]
    file = state / f"task-{digest}.md"
    content = file.read_bytes()
    assert hashlib.sha256(content).hexdigest() == preview["sha256"] == digest
    assert len(content) == receipt["size_bytes"]
    assert content.count(BODY.encode()) == 1
    assert content.count(b"Implement application interfaces") == 1
    assert b"Private unrelated" not in content and str(tmp_path).encode() not in content
    assert b"\n````text\n" in content
    manifest = json.loads(content.split(b"```json\n", 1)[1].split(b"\n```", 1)[0])
    assert manifest["review_gates"] == call("show", run_id)["lifecycle_binding"]["gates"]
    assert "human-review" in manifest["review_gates"]
    assert b"## Acceptance criteria" in content and b"expires_at" in content
    assert file.stat().st_mode & 0o777 == 0o600
    for item in state.iterdir():
        if item != file and item.is_file():
            assert "Добавить".encode() not in item.read_bytes()
    assert call("prepare", run_id, "--check", digest)["status"] == "current"
    assert call("show", run_id)["state"] == "planned"
    (repo / "change.md").write_text("Changed")
    call(*confirmed, code=2)
    call("prepare", run_id, "--check", digest, code=2)
    assert file.read_bytes() == content


@pytest.mark.parametrize("reason", ["withdraw", "cancel", "expiry", "edited"])
def test_snapshot_cleanup_preserves_edits_and_retires_authorization(assigned, reason, monkeypatch):
    from alveo.providers.runtimes import task_packet

    call, queue, bind, _, state = assigned
    run_id = queue()
    preview = call("prepare", run_id)
    digest = preview["sha256"]
    args = ("prepare", run_id, "--approve", preview["approval"])
    call(*args)
    file = state / f"task-{digest}.md"
    original = file.read_bytes()
    if reason == "withdraw":
        bind(revoke=True)
        monkeypatch.delenv("ALVEO_WORKSPACE_STORE")
    if reason == "cancel":
        call("cancel", run_id)
    if reason == "expiry":
        clock = task_packet._now()
        monkeypatch.setattr(task_packet, "_now", lambda: clock + 86400)
    remove = ("prepare", run_id, "--remove", digest)
    if reason == "edited":
        file.write_text("Owner edit")
        call(*remove, code=2)
        assert file.read_text() == "Owner edit"
    call("prepare", run_id, "--check", digest, code=2)
    call(*args, code=2)
    if reason == "edited":
        file.write_bytes(original)
    assert call(*remove)["status"] == "removed"
    assert call(*remove)["status"] == "removed"
    assert not file.exists()
    call(*args, code=2)
    assert not file.exists()


def test_refuse_unassigned_conflicting_and_unreviewed_content(assigned):
    call, queue, _, repo, state = assigned
    call("prepare", queue(employee=False), code=2)
    run_id = queue()
    preview = call("prepare", run_id)
    call("prepare", run_id, "--approve", preview["approval"], "--remove", preview["sha256"], code=2)
    call("prepare", run_id, "--remove", preview["sha256"], code=2)
    (repo / "change.md").write_text("Read /Users/example/private.md")
    call("prepare", queue(), code=2)
    assert not list(state.glob("*.md"))


def test_cannot_stage_in_bound_knowledge_directory(assigned):
    call, queue, _, repo, _ = assigned
    state = repo.parent / "notes" / "state"
    state.mkdir(mode=0o700)
    run_id = queue(journal=state)
    call("prepare", run_id, journal=state, code=2)
    assert not list(state.glob("*.md"))


def test_publication_retry_and_retirement_after_interruption(assigned, monkeypatch):
    from alveo.orchestration import task_files
    from alveo.storage import LocalEventStore

    call, queue, _, repo, state = assigned
    run_id = queue()
    preview = call("prepare", run_id)
    args = ("prepare", run_id, "--approve", preview["approval"])
    remove = ("prepare", run_id, "--remove", preview["sha256"])

    def crash(*args, **kwargs):
        raise OSError("interrupted")

    with monkeypatch.context() as patch:
        patch.setattr(task_files, "publish_packet", crash)
        call(*args, code=2)
    assert not list(state.glob("*.md"))
    assert call(*args)["status"] == "prepared"
    with monkeypatch.context() as patch:
        patch.setattr(task_files, "remove_packet", crash)
        call(*remove, code=2)
    assert list(state.glob("*.md"))
    call(*args, code=2)
    call("prepare", run_id, "--check", preview["sha256"], code=2)
    assert call(*remove)["status"] == "removed"
    events = LocalEventStore(state).read_events(task_files._project(repo, provider="none").scope)
    assert [event.kind for event in events] == [
        "run.planned",
        "task.file-authorized",
        "task.file-retired",
    ]


def test_source_and_approval_rechecked_before_writing(assigned, monkeypatch):
    from alveo.storage import LocalEventStore

    call, queue, _, repo, state = assigned
    run_id = queue()
    preview = call("prepare", run_id)
    approval = preview["approval"]
    call("prepare", run_id, "--approve", approval.split(".")[0] + "." + "a" * 64, code=2)
    original = LocalEventStore.append

    def change_source(self, scope, event, **options):
        result = original(self, scope, event, **options)
        if event.kind == "task.file-authorized":
            (repo / "change.md").write_text("New instructions")
        return result

    monkeypatch.setattr(LocalEventStore, "append", change_source)
    call("prepare", run_id, "--approve", approval, code=2)
    assert (repo / "change.md").read_text() == "New instructions"
    assert not list(state.glob("*.md"))


def test_markdown_exposes_one_readable_brief_before_technical_details(assigned):
    from markdown_it import MarkdownIt

    call, queue, _, _, state = assigned
    run_id = queue()
    preview = call("prepare", run_id)
    packet = call("prepare", run_id, "--approve", preview["approval"])
    content = (state / packet["file"]).read_text()
    assert f"Valid until {preview['expires_at']}" in content
    tokens = MarkdownIt().parse(content)
    headings = [tokens[i + 1].content for i, t in enumerate(tokens) if t.type == "heading_open"]
    assert headings[:4] == [
        "delivery · alex",
        "Requested objective",
        "Expected outputs",
        "Acceptance criteria",
    ]
    assert "Fake policy" not in headings
    assert content.count("Evidence covers the requested supported interactions") == 1
    assert content.index("Acceptance criteria") < content.index("Task manifest")


def test_private_stores_cannot_be_nested(assigned):
    call, queue, _, repo, _ = assigned
    journal = repo.parent / "bindings" / "journal"
    journal.mkdir(mode=0o700)
    run_id = queue(journal=journal)
    call("prepare", run_id, journal=journal, code=2)
    assert not list(journal.glob("*.md"))


@pytest.mark.parametrize("reason", ["expiry", "request-edit"])
def test_recheck_at_publication_after_stage_flush(assigned, monkeypatch, reason):
    import os

    from alveo.providers.runtimes import task_packet

    call, queue, _, repo, state = assigned
    run_id = queue()
    preview = call("prepare", run_id)
    issued = int(preview["approval"].split(".")[0])
    clock = issued + 86399
    monkeypatch.setattr(task_packet, "_now", lambda: clock)
    sync = os.fsync

    def interrupt(fd):
        nonlocal clock
        sync(fd)
        if list(state.glob(".task-*.tmp")):
            if reason == "expiry":
                clock += 1
            else:
                (repo / "change.md").write_text("Edited while flushing")

    monkeypatch.setattr(os, "fsync", interrupt)
    call("prepare", run_id, "--approve", preview["approval"], code=2)
    assert not list(state.glob(".task-*.tmp"))
    assert not list(state.glob("task-*.md"))
