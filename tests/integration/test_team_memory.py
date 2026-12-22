"""Exercise the local team memory interface on registered disposable projects."""

import json

import pytest
from test_team_chat import FEATURE, site
from typer.testing import CliRunner

from alveo.cli import app
from alveo.knowledge.journal import registered_owner_scope
from alveo.knowledge.provenance import ArtifactReader

ADR = "docs/project/adr.md"


def prepared(tmp_path):
    root, store = site(tmp_path, spec=True)
    (root / ADR).parent.mkdir(parents=True)
    (root / ADR).write_text(
        "# Decisions\n\n- Decision [storage]: SQLite\n"
        "~~~md\n- Decision [storage]: Redis\n~~~\n"
        "<!--\n- Decision [hidden]: old\n-->\n"
    )
    folder = root / FEATURE
    (folder / "spec.md").write_text(
        "- **FR-001-001** Preserve drafts.\n- FR-001-002 Hide unpublished content.\n"
    )
    (folder / "tasks.md").write_text("- [ ] T001 FR-001-001 Build feed\n- [ ] T002 FR-001-002\n")
    (folder / "plan.md").write_text(
        "- Constraint [network]: offline\n- Decision [storage]: SQLite\n"
    )
    (folder / "evidence").mkdir()
    (folder / "evidence/tests.md").write_text(
        "- Evidence [unit]: Empty feeds passed.\n- Correction [draft]: expose -> hide\n"
    )
    return root, store


def invoke(root, *args, data=None, fail=False):
    command = ["team", "memory", "--root", str(root), "--json", *args]
    if data is not None:
        command.append("--check")
    result = CliRunner().invoke(app, command, input=data)
    if fail:
        assert result.exit_code == 2 and "No such command" not in result.output, result.output
        return result.output
    assert result.exit_code == 0, (result.output, result.exception)
    return json.loads(result.stdout)


def view(root, *args, **kwargs):
    return invoke(root, "--feature", FEATURE, *args, **kwargs)


def test_current_memory_is_cited_task_scoped_and_read_only(tmp_path):
    root, store = prepared(tmp_path)
    other = root / "specs/002-other"
    other.mkdir()
    (other / "spec.md").write_text("- FR-002-001 Unrelated topic.\n")
    (root / "chat.txt").write_text("- Decision [storage]: Unrelated chat.")
    snapshot = view(root, "--task", "T001")
    assert snapshot["state"] == "current" and not snapshot["accepted"]
    assert snapshot["facts"]["storage"]["value"] == "SQLite"
    assert len(snapshot["facts"]["storage"]["sources"]) == 2
    assert {s["path"] for s in snapshot["facts"]["storage"]["sources"]} == {
        ADR,
        f"{FEATURE}/plan.md",
    }
    assert snapshot["facts"]["network"]["kind"] == "constraint"
    assert snapshot["facts"]["unit"]["kind"] == "evidence"
    assert snapshot["facts"]["FR-001-001"]["value"] == "Preserve drafts."
    assert "FR-001-002" not in snapshot["facts"]
    assert "hidden" not in json.dumps(snapshot) and "Unrelated" not in json.dumps(snapshot)
    assert str(root) not in json.dumps(snapshot)
    assert snapshot == view(root, "--task", "T001")
    assert list(store.iterdir()) == []
    view(root, "--task", "T999", fail=True)


def test_conflicts_and_revisions_are_never_silently_resolved(tmp_path):
    root, _ = prepared(tmp_path)
    before = view(root)
    (root / ADR).write_text("- Decision [storage]: Postgres\n")
    after = view(root)
    assert before["revision"] != after["revision"]
    assert after["state"] == "conflict" and "storage" not in after["facts"]
    assert after["conflicts"] == ["storage"]
    (root / ADR).write_text("- Decision [storage]: SQLite\n")
    resolved = view(root)
    assert resolved["state"] == "current" and resolved["revision"] != before["revision"]


def test_private_project_and_access_are_rechecked(tmp_path):
    from alveo.orchestration.memory import project_memory

    root, _ = prepared(tmp_path)
    other = tmp_path / "other"
    other.mkdir()
    second, _ = prepared(other)
    _, scope, _ = registered_owner_scope(root)
    assert view(root)["revision"] != view(second)["revision"]
    private = ArtifactReader(
        root, scope, "internal", authorize=lambda r: r.artifact.kind != "evidence"
    )
    result = project_memory(root, FEATURE, reader=private)
    assert "Empty feeds" not in json.dumps(result) and "tests.md" not in json.dumps(result)
    with pytest.raises(ValueError):
        project_memory(second, FEATURE, reader=private)
    with pytest.raises(ValueError):
        project_memory(
            root, FEATURE, reader=ArtifactReader(root, scope, "public", authorize=lambda _: True)
        )
    reads = 0

    def revoke(ref):
        nonlocal reads
        if ref.artifact.kind == "adr":
            reads += 1
        return reads <= 2

    with pytest.raises(ValueError):
        project_memory(
            root, FEATURE, reader=ArtifactReader(root, scope, "internal", authorize=revoke)
        )


def test_unregistered_secret_and_oversize_inputs(tmp_path):
    invoke(tmp_path, fail=True)
    root, _ = prepared(tmp_path)
    (root / ADR).write_text("- Decision [flag]: hidden\npassword: not-a-real-password\n")
    result = view(root)
    assert "hidden" not in json.dumps(result) and result["state"] == "incomplete"
    (root / ADR).write_text("".join(f"- Decision [mode-{i}]: one\n" for i in range(100)))
    result = view(root)
    assert result["state"] == "incomplete" and len(result["facts"]) <= 64
    view(root, "--feature", "../outside", fail=True)


def test_registered_markdown_project(tmp_path):
    root, _ = site(tmp_path)
    (root / "architecture.md").write_text("- Decision [layout]: grid")
    (root / "request.md").write_text("- FR-100-001 Keep the menu accessible.")
    report = invoke(root)
    assert report["facts"]["layout"]["value"] == "grid"
    assert report["facts"]["FR-100-001"]["value"] == "Keep the menu accessible."


def test_only_canonical_records_are_opened_and_cited(tmp_path, monkeypatch):
    import hashlib
    import os

    root, _ = prepared(tmp_path)
    (root / "architecture.md").write_text("- Decision [storage]: outside")
    (root / "transcript.jsonl").write_text("- Decision [storage]: secret")
    (root / FEATURE / "contracts").mkdir()
    for folder in ("contracts", "evidence"):
        (root / FEATURE / folder / "transcript.md").write_text("- Evidence [fromchat]: Example")
    (root / FEATURE / "evidence/log.md").write_text("- Decision [storage]: test-only")
    opened = []
    original = os.open

    def observe(path, *args, **kwargs):
        descriptor = original(path, *args, **kwargs)
        opened.append(str(path))
        return descriptor

    monkeypatch.setattr(os, "open", observe)
    result = view(root)
    assert result["state"] == "current"
    assert not any(
        name.endswith(("transcript.jsonl", "architecture.md", "transcript.md")) for name in opened
    )
    assert "fromchat" not in result["facts"]
    assert any(name.endswith("adr.md") for name in opened)
    for source in result["facts"]["storage"]["sources"]:
        data = (root / source["path"]).read_bytes()
        assert source["sha256"] == hashlib.sha256(data).hexdigest()
        assert data.splitlines()[source["line"] - 1] == b"- Decision [storage]: SQLite"


def test_conflicting_decision_is_actionable_without_json(tmp_path):
    root, _ = prepared(tmp_path)
    (root / ADR).write_text("- Decision [storage]: Postgres")
    result = CliRunner().invoke(app, ["team", "memory", "--root", str(root), "--feature", FEATURE])
    assert result.exit_code == 0
    assert "storage" in result.stdout and ADR + ":1" in result.stdout
    assert "plan.md:2" in result.stdout and "Postgres" not in result.stdout


def test_absent_task_requirement_link_is_not_a_pass(tmp_path):
    root, _ = prepared(tmp_path)
    (root / FEATURE / "tasks.md").write_text("- [ ] T001 No link here\n- [ ] T002 FR-001-999")
    for task in ("T001", "T002"):
        assert view(root, "--task", task)["state"] == "incomplete"
        assert check(root, task=task, complete=True)["state"] == "unknown"


@pytest.mark.parametrize("filename", ["plan.md", "tasks.md"])
def test_missing_feature_authority_is_incomplete(tmp_path, filename):
    root, _ = prepared(tmp_path)
    (root / FEATURE / filename).rename(root / FEATURE / "withdrawn.md")
    snapshot = view(root)
    assert snapshot["state"] == "incomplete"
    payload = json.dumps(
        {
            "revision": snapshot["revision"],
            "observed": {"storage": "SQLite", "draft": "hide", "network": "offline"},
            "covered": ["FR-001-001", "FR-001-002"],
        }
    )
    assert view(root, data=payload)["state"] == "unknown"


def check(root, *, revision=None, observed=None, covered=(), complete=False, task="T001"):
    args = ("--task", task)
    if revision is None:
        revision = view(root, *args)["revision"]
    return view(
        root,
        *args,
        data=json.dumps(
            dict(
                revision=revision, observed=observed or {}, covered=list(covered), complete=complete
            )
        ),
    )


def test_health_explicit_contradiction_omission_recurrence(tmp_path):
    root, store = prepared(tmp_path)
    result = check(
        root, observed={"storage": "Redis", "draft": "expose", "network": "offline"}, complete=True
    )
    assert result["state"] == "attention" and not result["accepted"]
    assert {item["key"]: item["signal"] for item in result["signals"]} == {
        "storage": "contradicted-decision",
        "draft": "repeated-mistake",
        "FR-001-001": "missed-requirement",
    }
    assert all(item["sources"] for item in result["signals"])
    assert "same chat" in result["next_action"]
    assert "Redis" not in json.dumps(result)
    assert list(store.iterdir()) == []


def test_partial_or_ambiguous_evidence_is_never_an_omission_or_repeat(tmp_path):
    root, _ = prepared(tmp_path)
    partial = check(root, observed={"draft": "archive", "storage": "SQLite"})
    assert partial["state"] == "unknown" and not partial["signals"]
    assert set(partial["unknown"]) == {"draft", "network", "FR-001-001"}
    full = check(
        root,
        observed={"draft": "hide", "storage": "SQLite", "network": "offline"},
        covered=["FR-001-001"],
    )
    assert full["state"] == "clear" and not full["signals"] and not full["accepted"]
    unexpected = check(
        root, observed={"not-in-scope": "value"}, covered=["FR-001-002"], complete=True
    )
    assert unexpected["state"] == "unknown" and not unexpected["signals"]
    assert "not-in-scope" not in json.dumps(unexpected)
    violated = check(root, observed={"network": "online"})
    assert [s["signal"] for s in violated["signals"]] == ["violated-constraint"]


def test_health_does_not_judge_prior_revision_different_task_or_conflict(tmp_path):
    root, _ = prepared(tmp_path)
    previous = view(root, "--task", "T001")["revision"]
    assert check(root, revision=previous, task="T002", complete=True)["state"] == "unknown"
    (root / ADR).write_text("- Decision [storage]: Postgres")
    conflict = check(root, observed={"storage": "Postgres"}, complete=True)
    assert conflict["state"] == "unknown" and not conflict["signals"]
    (root / ADR).write_text("- Decision [storage]: SQLite\n\n")
    stale = check(root, revision=previous, observed={"storage": "Postgres"}, complete=True)
    assert stale["state"] == "unknown" and not stale["signals"]


@pytest.mark.parametrize(
    "extra",
    [
        '"complete":true,"complete":false',
        '"transcript":"private material"',
        '"complete":"true"',
        '"covered":["FR-001-001","FR-001-001"]',
        '"observed":{"storage":"first","storage":"second"}',
        '"observed":{"storage":"' + ("x" * 16400) + '"}',
    ],
)
def test_check_rejects_malformed_without_echo(tmp_path, extra):
    root, _ = prepared(tmp_path)
    payload = '{"revision":"' + view(root)["revision"] + '",' + extra + "}"
    message = view(root, data=payload, fail=True)
    assert "private material" not in message and "No such option" not in message
