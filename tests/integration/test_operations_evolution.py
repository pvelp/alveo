"""Office identity, advisory guidance and signed learning use separate local scopes."""

import json
import time
from contextlib import closing
from pathlib import Path

import pytest
from test_locked_skill_lifecycle import owner as registry_owner  # noqa: F401

from alveo.bootstrap.professions import Record
from alveo.bootstrap.role_library import playbook
from alveo.bootstrap.universal import workspace
from alveo.learning.sanitize import PROFESSIONAL_RULES
from alveo.orchestration.live_office import LiveOffice
from alveo.registry.lifecycle import RegistryLifecycle
from alveo.storage import LocalEventStore, supports_fixed_wal


@pytest.fixture(autouse=True)
def private_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))


def save(root: Path, **request: object) -> Record:
    preview = workspace(root, request)
    assert preview and preview["state"] == "preview"
    saved = workspace(root, request, preview["digest"])
    assert saved and saved["state"] == "saved"
    state: Record = saved["workspace"]
    return state


def confirm(office: LiveOffice, action: str, **fields: str) -> None:
    revision = office({"op": "state"})["revision"]
    plan = office(dict(op="preview", action=action, revision=revision, **fields))
    assert office(dict(op="confirm", digest=plan["digest"]))["ok"]


@pytest.mark.parametrize(
    ("domain", "role", "project"),
    [
        ("marketplace", "product-analyst", "catalogue"),
        ("video", "sound-designer", "audio"),
        ("travel", "travel-agent", "sales"),
    ],
)
def test_reuse_keeps_guidance_local_and_playbook_advisory(
    tmp_path: Path, domain: str, role: str, project: str
) -> None:
    origin, target = tmp_path / "origin", tmp_path / "target"
    origin.mkdir()
    target.mkdir()
    source = save(origin, idea="First project", domain=domain, roles=[role])
    reviewer = "reviewer" if domain == "video" else "editor"
    save(target, idea="Second project", domain=domain, roles=[reviewer])
    local = save(
        target,
        action="profession",
        role=role,
        department=project,
        duties="Check the draft",
        limits="Keep all material local",
        criteria="Compare with signed inputs",
    )
    previous = local["employees"][-1]["id"]
    employee = source["employees"][0]["id"]
    thread = dict(id="00000000-0000-4000-8000-000000000001", cwd=str(origin), title="Private")
    save(origin, action="bind-chat", role=role, employee=employee, thread=thread)
    lookup = dict(op="profile", employee=employee, project=project)
    with closing(LiveOffice(origin)) as first, closing(LiveOffice(target)) as second:
        confirm(first, "note", employee=employee, project=project, kind="decision", text="Use Elm")
        confirm(first, "create", role=role, project=project, title="Elm draft")
        before = first(lookup)
        assert before["notes"] == [{"kind": "decision", "text": "Use Elm"}]
        assert before["history"][0]["title"] == "Elm draft"
        assert "error" in second(lookup)
        attached = save(
            target, action="reuse", role=role, employee=employee, **{"from": source["id"]}
        )
        assert "Elm" not in json.dumps(attached) and thread["id"] not in json.dumps(attached)
        staff = second({"op": "state"})["employees"]
        assert not next(e for e in staff if e["id"] == employee)["chat"]
        card = second(lookup)
        assert card["avatar"] == before["avatar"] and card["id"] == employee
        assert card["notes"] == card["history"] == []
        assert card["playbook"] == second(dict(op="playbook", role=role)) == playbook(role)
        assert not card["playbook"]["grants"]
        skill = local["skills"][role]
        assert skill["sha256"] != before["guidance"]["sha256"]
        assert card["guidance"] == {k: skill[k] for k in ("origin", "version", "sha256")}
        confirm(
            second, "note", employee=employee, project=project, kind="preference", text="Use Oak"
        )
        confirm(second, "create", role=role, project=project, title="Oak draft")
        task = second(lookup)["history"][0]["id"]
        start = dict(op="preview", action="start", task=task)
        assert "digest" in second(dict(start, revision=second({"op": "state"})["revision"]))
        save(target, action="withdraw", role=role, sha256=skill["sha256"])
        withdrawn = second(lookup)
        assert withdrawn["guidance"] == {}
        assert withdrawn["playbook"] == card["playbook"]
        assert withdrawn["notes"] == [{"kind": "preference", "text": "Use Oak"}]
        assert "error" in second(dict(start, revision=second({"op": "state"})["revision"]))
        assert first(lookup) == before
        save(target, action="detach", role=role)
        assert "error" in second(lookup)
        restored = second(dict(lookup, employee=previous))
        assert restored["notes"] == restored["history"] == []
        rebound = dict(thread, id="00000000-0000-4000-8000-000000000002")
        save(origin, action="bind-chat", role=role, employee=employee, thread=rebound)
        changed = first(lookup)
        assert changed["id"] == employee and changed["avatar"] == before["avatar"]
        assert changed["notes"] == changed["history"] == []


@pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
def test_office_comparison_needs_signed_promotion_and_separate_adoption(
    tmp_path: Path,
    registry_owner: tuple[Path, Path],  # noqa: F811
) -> None:
    from test_learning_promotion import environment, evidence
    from test_learning_sanitization import submit
    from test_learning_transfer import coordinator, promote, transition

    from alveo.learning.promotion import PromotionJournal

    root = tmp_path / "travel"
    root.mkdir()
    state = save(root, idea="Travel agency", roles=["travel-agent"])
    employee = state["employees"][0]["id"]
    lookup = dict(op="profile", employee=employee, project="sales")
    with closing(LiveOffice(root)) as office:
        confirm(office, "note", employee=employee, project="sales", kind="decision", text="Use Elm")
        card = office(lookup)
        role = card["playbook"]["role"]
        baseline = card["guidance"]["sha256"]
        # Registered Evolution journals remain separate from the universal workspace.
        original, first, keys, feed = environment(tmp_path / "learning")
        policy = original.load().model_copy(update={"baseline_sha256": baseline})
        service = PromotionJournal(original.candidates, lambda: policy)
        stored = feed._store.get_event(feed.scope, first.receipt_id)
        draft = {
            **first.procedure.model_dump(mode="json"),
            "sources": json.loads(stored.payload_json)["sources"],
            "patches": [PROFESSIONAL_RULES[role]],
        }
        private = submit(service.candidates, dict(draft, examples=[card["notes"][0]["text"]]))
        assert private.procedure is None
        receipt = submit(service.candidates, draft)
        assert receipt.status == "pending-review"
        packet = evidence(receipt, feed.scope, baseline_sha256=baseline)
        request = dict(action="evaluate", role=role, **packet.model_dump(mode="json"))
        comparison = workspace(root, request)
        assert comparison and comparison["result"]["passed"]
        assert not comparison["result"]["activation"]
        assert "Use Elm" not in json.dumps(comparison["result"])
        resolver, adopter = coordinator(service, RegistryLifecycle(*registry_owner))
        expires = int(time.time()) + 600
        with pytest.raises(ValueError):
            resolver.preview(expires)
        promote(service, keys, receipt, packet)
        pin = resolver.preview(expires)
        assert pin.procedure_sha256 == packet.plan.candidate.sha256
        with pytest.raises(ValueError):
            resolver.resolve_for_role(pin, role)
        data = pin.signing_bytes()
        export = keys["human"].sign(data)
        with pytest.raises(ValueError):
            resolver.adopt(pin, export, export)
        resolver.adopt(pin, export, adopter.sign(data))
        assert resolver.resolve_for_role(pin, role) == PROFESSIONAL_RULES[role]
        with pytest.raises(ValueError):
            resolver.resolve_for_role(pin, "editor")
        journal = LocalEventStore(registry_owner[1], create=False)
        (adoption,) = journal.read_events(resolver.scope)
        exported = adoption.payload_json + resolver.resolve(pin).model_dump_json()
        for marker in ("Use Elm", employee, state["id"], receipt.receipt_id):
            assert marker not in exported
        transition(service, keys, receipt, "revoke")
        with pytest.raises(ValueError):
            resolver.resolve_for_role(pin, role)
        assert office(lookup) == card
        save(root, action="withdraw", role=role, sha256=baseline)
        with pytest.raises(ValueError):
            workspace(root, request)
