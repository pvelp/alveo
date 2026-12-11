import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from alveo.security.audit import AuditError, AuditJournal, bind_effect_audit
from alveo.security.authority import (
    AuthorityAssignment,
    AuthorityRole,
    AuthorityRoster,
    IdentityKind,
)
from alveo.security.policy import Principal, Resource
from alveo.storage import EventInput, LocalEventStore, ProjectScope

SCOPE = ProjectScope(tenant_id="organization", project_id="application")
OTHER = ProjectScope(tenant_id="organization", project_id="other-project")
REVIEWER = Principal(
    actor_id="separate-reviewer", tenant_id="organization", project_id="application"
)
WORKER = Principal(actor_id="worker", tenant_id="organization", project_id="application")
ROSTER = AuthorityRoster(
    tenant_id=SCOPE.tenant_id,
    project_id=SCOPE.project_id,
    assignments=(
        AuthorityAssignment(REVIEWER, AuthorityRole.REVIEWER, IdentityKind.HUMAN),
        AuthorityAssignment(WORKER, AuthorityRole.EXECUTOR, IdentityKind.SERVICE),
    ),
)
INSTANCE = "c" * 64
RESOURCE = Resource(
    tenant_id=SCOPE.tenant_id,
    project_id=SCOPE.project_id,
    object_id="private-resource-path",
    version="private-original",
    audience="internal",
)


def _store(path: Path) -> LocalEventStore:
    directory = path / "state"
    directory.mkdir(mode=0o700)
    return LocalEventStore(directory)


def _event(identifier: str, kind: str = "effect.dispatch-claimed") -> EventInput:
    return EventInput(
        event_id=identifier,
        actor_id=WORKER.actor_id,
        kind=kind,
        correlation_id="private-effect",
        causation_id="private-parent",
        payload={"detail": "private-payload"},
    )


def _bind(event: EventInput) -> EventInput:
    return bind_effect_audit(
        SCOPE,
        event,
        resource=RESOURCE,
        approval_ref="private-approval",
        evidence_ref="private-evidence",
        registration_instance=INSTANCE,
    )


def test_scoped_audit_pages_are_redacted_bounded_and_registration_bound(tmp_path: Path):
    store = _store(tmp_path)
    previous = store.append(SCOPE, _event("legacy"))
    claim = _bind(_event("claim"))
    first = store.append(SCOPE, claim)
    assert store.append(SCOPE, claim) == first
    observation = store.append(SCOPE, _bind(_event("receipt", "effect.consumed")))
    journal = AuditJournal(store)
    empty = journal.page(SCOPE, REVIEWER, ROSTER, registration_instance=INSTANCE, limit=1)
    assert not empty.entries and empty.after_sequence == previous.sequence
    page = journal.page(
        SCOPE,
        REVIEWER,
        ROSTER,
        registration_instance=INSTANCE,
        after_sequence=empty.after_sequence,
    )
    assert [row.decision for row in page.entries] == ["dispatch-authorized", "applied"]
    assert page.entries[0].actor_sha256 == page.entries[1].actor_sha256
    assert WORKER.actor_id not in repr(page.entries)
    assert page.after_sequence == observation.sequence
    assert page.entries[0].resource_sha256 == page.entries[1].resource_sha256
    assert page.entries[0].effect_sha256 == page.entries[1].effect_sha256
    assert "private-" not in json.dumps([row.model_dump(mode="json") for row in page.entries])
    assert not journal.page(SCOPE, REVIEWER, ROSTER, registration_instance="d" * 64).entries
    with pytest.raises(AuditError, match="audit access"):
        journal.page(SCOPE, WORKER, ROSTER, registration_instance=INSTANCE)
    with pytest.raises(AuditError, match="audit access"):
        journal.page(OTHER, REVIEWER, ROSTER, registration_instance=INSTANCE)
    with pytest.raises(ValueError, match="limit"):
        journal.page(SCOPE, REVIEWER, ROSTER, registration_instance=INSTANCE, limit=101)


def test_expired_entries_stay_in_execution_history_and_page_advances(tmp_path: Path):
    store = _store(tmp_path)
    event = store.append(SCOPE, _bind(_event("claim")))
    after_retention = datetime.fromisoformat(event.created_at) + timedelta(days=91)
    page = AuditJournal(store, clock=lambda: after_retention).page(
        SCOPE, REVIEWER, ROSTER, registration_instance=INSTANCE
    )
    assert not page.entries and page.after_sequence == event.sequence
    assert store.get_event(SCOPE, event.event_id) == event


def test_untrusted_event_clock_cannot_change_sealed_audit_retention(tmp_path: Path):
    store = _store(tmp_path)
    event = store.append(SCOPE, _bind(_event("claim")))
    expected = AuditJournal(store).page(SCOPE, REVIEWER, ROSTER, registration_instance=INSTANCE)
    assert len(expected.entries) == 1
    corrupted = datetime.fromisoformat(event.created_at) - timedelta(days=120)
    with sqlite3.connect(store.location[0] / "events.sqlite3") as connection:
        connection.execute(
            "UPDATE execution_event SET created_at = ? WHERE event_id = ?",
            (corrupted.isoformat(), event.event_id),
        )
    assert (
        AuditJournal(store).page(SCOPE, REVIEWER, ROSTER, registration_instance=INSTANCE)
        == expected
    )


@pytest.mark.parametrize("damage", ["digest", "strip-audit", "operational-payload"])
def test_tampering_with_one_committed_record_fails_closed(tmp_path: Path, damage: str):
    store = _store(tmp_path)
    event = store.append(SCOPE, _bind(_event("claim")))
    payload = json.loads(event.payload_json)
    if damage == "digest":
        payload["audit"]["resource_sha256"] = "0" * 64
    elif damage == "strip-audit":
        del payload["audit"]
    else:
        payload["detail"] = "changed payload"
    with sqlite3.connect(store.location[0] / "events.sqlite3") as connection:
        connection.execute(
            "UPDATE execution_event SET payload_json = ? WHERE event_id = ?",
            (json.dumps(payload), event.event_id),
        )
    with pytest.raises(AuditError, match="integrity"):
        AuditJournal(store).page(SCOPE, REVIEWER, ROSTER, registration_instance=INSTANCE)


def test_owner_cli_reads_only_the_current_registered_project(tmp_path: Path):
    from dataclasses import replace

    from typer.testing import CliRunner

    from alveo.bootstrap.project import apply_plan, compile_plan
    from alveo.cli import app
    from alveo.config import BootstrapManifest
    from alveo.orchestration.runs import _project

    root = tmp_path / "workspace"
    root.mkdir()
    constitution = root / ".specify/memory/constitution.md"
    constitution.parent.mkdir(parents=True)
    constitution.write_text("# Owner rules\n")
    manifest = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "test", "kind": "software", "roots": ["."]}}
    )
    plan = compile_plan(manifest, root)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    project = _project(root)
    store = _store(tmp_path)
    current = bind_effect_audit(
        project.scope,
        _event("claim"),
        resource=replace(
            RESOURCE, tenant_id=project.scope.tenant_id, project_id=project.scope.project_id
        ),
        approval_ref="private-approval",
        evidence_ref="private-evidence",
        registration_instance=project.registration_instance,
    )
    store.append(project.scope, current)
    store.append(SCOPE, _bind(_event("somewhere-else")))
    result = CliRunner().invoke(
        app, ["audit", "read", "--root", str(root), "--store", str(store.location[0])]
    )
    assert result.exit_code == 0, result.output
    assert [entry["decision"] for entry in json.loads(result.stdout)["entries"]] == [
        "dispatch-authorized"
    ]
    assert "private-" not in result.stdout
