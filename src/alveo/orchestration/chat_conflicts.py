"""Compare stale private integrations and retest a separately approved resolution."""

import hashlib
import json
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

from alveo.bootstrap._workspace_store import _store_dir
from alveo.config.models import ConfigModel
from alveo.orchestration import chat_accept, chat_astro, chat_delivery, chat_events, chat_project
from alveo.orchestration.advisor import Digest
from alveo.orchestration.chat_events import ChatLog, chat_history
from alveo.orchestration.chat_protocol import Board, CodePin, Execution
from alveo.orchestration.runs import _digest
from alveo.providers.runtimes import chat_code, chat_worktree, code_contract
from alveo.providers.runtimes._packet_store import publish_packet, read_packet
from alveo.storage import EventInput, LocalEventStore, StoredEvent

_CLAIM = "codex.merge-claim"
_RESULT = "codex.merge-tested"


class _Ambiguous(ValueError):
    def __init__(self, count: int) -> None:
        super().__init__("The combined edits require manual review.")
        self.count = count


def _lines(text: str) -> list[str]:
    lines = text.splitlines(keepends=True)
    if len(lines) > 1024 or any(
        line.lstrip().startswith(("<<<<<<<", "|||||||", "=======", ">>>>>>>")) for line in lines
    ):
        raise ValueError
    return lines


def _merge(base: str, current: str, proposed: str) -> str:
    """Combine separated hunks in base coordinates, preserving line endings."""
    original = _lines(base)
    edits = []
    for text in (current, proposed):
        lines = _lines(text)
        matcher = SequenceMatcher(None, original, lines, autojunk=False)
        shared = set(original).intersection(lines)
        for tag, start, end, left, right in matcher.get_opcodes():
            if tag != "equal":
                # Don't infer the intended occurrence of a repeated or moved line.
                if not shared.isdisjoint(original[start:end] + lines[left:right]):
                    raise ValueError
                edits.append((start, end, lines[left:right]))
    merged: list[str] = []
    cursor = 0
    for index, (start, end, replacement) in enumerate(sorted(edits)):
        if index and start <= cursor:
            raise ValueError
        merged.extend(original[cursor:start])
        merged.extend(replacement)
        cursor = end
    return "".join(merged + original[cursor:])


@dataclass(frozen=True)
class _Plan:
    pin: CodePin
    files: dict[str, str]
    changes: dict[str, str]
    overlaps: set[str]
    patch: bytes
    tree: Path
    digest: str
    preview: dict[str, object]


def _plan(log: ChatLog, board: Board, event: Execution, *, reserved_at: str | None = None) -> _Plan:
    """Check all peers before considering a merge, including unaffected tasks."""
    if chat_accept.application_state(log, event) != "pending":
        raise ValueError
    jobs = chat_accept._reviewed_jobs(log, board, event)
    if len({a.job.parent for a in jobs}) != len(jobs):
        raise ValueError
    store = log.location[0]
    base = chat_worktree.path_for(store, event.key).parent / "base"
    revisions = []
    for attempt in jobs:
        objective = chat_delivery._brief(log, store, attempt.job)
        assert attempt.job.code
        scope = attempt.job.code.scope
        scope.check_paths()
        with _store_dir(base) as fd:
            files = code_contract.read_sources(
                fd, (*scope.editable, *scope.context), tuple(scope.create), profile=scope.profile
            )
        revisions.append(chat_delivery._read_revision(log, store, attempt, objective, files))
    original, changes = chat_code.combine([(r.scope, r.files, r.changes) for r in revisions])
    profile = revisions[0].scope.profile
    _, _, versions = chat_accept._verify_bundle(log, event, original, changes, profile)
    scope = chat_code.Scope(
        profile=profile,
        editable=[name for r in revisions for name in r.scope.editable],
        create=[name for r in revisions for name in r.scope.create],
        context=list(dict.fromkeys(name for r in revisions for name in r.scope.context)),
    )
    current = chat_code.snapshot(log.project.root, scope)
    overlaps = {path for path in original if original[path] != current[path]}
    if not overlaps or not overlaps <= changes.keys():
        raise ValueError
    try:
        merged = {path: _merge(original[path], current[path], changes[path]) for path in overlaps}
        changes.update(merged)
        for text in changes.values():
            _lines(text)
        patch = code_contract.make_patch(current, changes, profile=profile)
    except ValueError:
        raise _Ambiguous(len(overlaps)) from None
    pin = jobs[0].job.code
    assert pin
    key = _digest([_CLAIM, log.binding, event.key])
    tree = chat_worktree.path_for(store, key)
    preview: dict[str, object] = {
        "integration": event.key,
        "tasks": [a.job.task for a in jobs],
        "features": [a.job.feature for a in jobs],
        "profile": chat_delivery._identity(profile),
        "files": current,
        "changes": changes,
        "overlapping_files": len(overlaps),
        "worktree": str(tree),
        "accepted": False,
        "state": "preview",
    }
    if pin.project_inputs:
        preview["project_check"] = chat_project.review(
            pin.scope, log.location, pin.project_inputs
        ).plan
    if pin.astro_inputs:
        preview["astro"] = chat_astro.review(
            log.project.root, store, log.location, pin.astro_inputs
        ).plan
    if current != chat_code.snapshot(log.project.root, scope):
        raise ValueError
    digest = _digest([_CLAIM, log.binding, reserved_at or log.last, versions, preview])
    return _Plan(pin, current, changes, overlaps, patch, tree, digest, preview)


def _candidate(log: ChatLog, board: Board, event: Execution) -> dict[str, bytes]:
    """Return only overlapping file candidates. Never pass these to an acceptance plan."""
    plan = _plan(log, board, event)
    return {path: plan.changes[path].encode() for path in plan.overlaps}


def _record(
    log: ChatLog, event: Execution, plan: _Plan, report: code_contract._Report | None = None
) -> EventInput:
    kind = _RESULT if report else _CLAIM
    return EventInput(
        kind=kind,
        actor_id="local-cli",
        correlation_id=log.binding,
        event_id=_digest([kind, log.binding, event.key]),
        causation_id=event.key if not report else _digest([_CLAIM, log.binding, event.key]),
        payload={
            "integration": event.key,
            "approval": plan.digest,
            "profile": event.profile,
            "snapshot": _digest([plan.files, plan.changes]),
            **({"report": report.model_dump(mode="json")} if report else {}),
            **(
                {"patch_sha256": hashlib.sha256(plan.patch).hexdigest()}
                if report and report.status == "passed"
                else {}
            ),
        },
    )


def _verify_record(row: StoredEvent, expected: EventInput) -> None:
    if (
        row.kind != expected.kind
        or row.actor_id != expected.actor_id
        or row.correlation_id != expected.correlation_id
        or row.causation_id != expected.causation_id
        or row.schema_version != 1
        or row.revision != 1
        or json.loads(row.payload_json) != expected.payload
    ):
        raise ValueError("Check the merge grant, selected files and test evidence.")


class _Receipt(ConfigModel):
    integration: Digest
    approval: Digest
    profile: Digest
    snapshot: Digest
    report: code_contract._Report
    patch_sha256: Digest | None = None


def _records(
    log: ChatLog, journal: LocalEventStore, event: Execution
) -> tuple[StoredEvent | None, StoredEvent | None]:
    claim, result = (
        journal.get_event(log.project.scope, _digest([kind, log.binding, event.key]))
        for kind in (_CLAIM, _RESULT)
    )
    if not result:
        return claim, None
    # Validate the journal pair even if the owner has since changed the checkout.
    receipt = _Receipt.model_validate_json(result.payload_json)
    if (
        not claim
        or result.sequence != claim.sequence + 1
        or receipt.integration != event.key
        or receipt.profile != event.profile
        or (receipt.report.status == "passed") != bool(receipt.patch_sha256)
        or (receipt.report.status == "passed" and not receipt.report.tests)
    ):
        raise ValueError("Check the original merge and test records.")
    for row, kind, cause, excluded in (
        (claim, _CLAIM, event.key, {"report", "patch_sha256"}),
        (result, _RESULT, claim.event_id, set()),
    ):
        _verify_record(
            row,
            EventInput(
                kind=kind,
                actor_id="local-cli",
                event_id=row.event_id,
                correlation_id=log.binding,
                causation_id=cause,
                payload=receipt.model_dump(mode="json", exclude=excluded, exclude_none=True),
            ),
        )
    return claim, result


def require_settled(
    log: ChatLog, board: Board, feature: str | None, task: str | None, scope: chat_code.Scope
) -> None:
    """Keep the original tasks and intersecting scopes held across an uncertain retest."""
    for attempt in board.attempts.values():
        event = attempt.integration
        if not event or attempt.replacement or event.state != "passed":
            continue
        old = attempt.job
        if (old.feature, old.task) != (feature, task):
            assert old.code
            try:
                chat_code.disjoint([old.code.scope, scope])
            except ValueError:
                pass
            else:
                continue
        journal = LocalEventStore(log.location[0], create=False, expected_location=log.location)
        claim, result = _records(log, journal, event)
        if claim and not result:
            raise ValueError("Reconcile the previous merge before reusing this task or scope.")


def _inspect(log: ChatLog, board: Board, event: Execution) -> _Plan | dict[str, object]:
    """Return an exact first preview or a revalidated receipt, never a second grant."""
    store = log.location[0]
    journal = LocalEventStore(store, create=False, expected_location=log.location)
    claim, result = _records(log, journal, event)
    if claim is not None and result is None:
        return {"state": "reconcile", "next": "reconcile", "accepted": False}
    if not claim or not result:
        return _plan(log, board, event)
    # The first later chat event links back to the exact cursor at reservation.
    # ChatLog already checked this chain. Always rebuild the rest of the plan live.
    later = journal.read_events(
        log.project.scope, after_sequence=claim.sequence, kinds=(chat_events._KIND,), limit=1
    )
    cursor = later[0].causation_id if later else log.last
    if not cursor:
        raise ValueError("Missing chat history for the original merge.")
    plan = _plan(log, board, event, reserved_at=cursor)
    _verify_record(claim, _record(log, event, plan))
    payload = json.loads(result.payload_json)
    if not isinstance(payload, dict):
        raise ValueError("Missing merge evidence.")
    report = code_contract._Report.model_validate(payload.get("report"))
    _verify_record(result, _record(log, event, plan, report))
    chat_worktree.verify(plan.tree, plan.files | plan.changes, profile=plan.pin.scope.profile)
    receipt: dict[str, object] = {
        "state": report.status,
        "tests": report.tests,
        "integration": event.key,
        "overlapping_files": len(plan.overlaps),
        "worktree": str(plan.tree),
        "accepted": False,
        "next": "manual-review",
    }
    if report.status == "passed":
        pin = hashlib.sha256(plan.patch).hexdigest()
        if (
            not report.tests
            or read_packet(store, pin, expected_location=log.location) != plan.patch
        ):
            raise ValueError("Check the original merge tests and private patch.")
        receipt.update(
            next="needs-independent-review",
            patch_sha256=pin,
            artifact=str(store / f"task-{pin}.md"),
            patch=plan.patch.decode(),
        )
    return receipt


def conflict_report(log: ChatLog, board: Board, event: Execution) -> dict[str, object]:
    """Summarize a stale integration without disclosing any inputs or changing its state."""
    try:
        status = _inspect(log, board, event)
    except _Ambiguous as error:
        return {"decision": "manual-review", "overlapping_files": error.count}
    except (OSError, ValueError):
        return {"decision": "unavailable", "overlapping_files": 0}
    if isinstance(status, _Plan):
        return {"decision": "needs-retest", "overlapping_files": len(status.overlaps)}
    return {"decision": status["next"], "overlapping_files": status.get("overlapping_files", 0)}


def resolve_conflict(
    root: Path, store: Path, task: str, approval: str | None, *, feature: str | None = None
) -> dict[str, object]:
    """Reserve one isolated retest. Never make a resolution eligible for direct acceptance."""
    with chat_history(root, store) as log:
        board = chat_delivery.replay(log)
        event = chat_accept._integration(board, task, feature)
        status = _inspect(log, board, event)
        if not isinstance(status, _Plan):
            if approval is not None:
                raise ValueError("Merge already claimed. Check its receipt before continuing.")
            return status
        plan = status
        if approval is None:
            return {**plan.preview, "digest": plan.digest}
        if approval != plan.digest:
            raise ValueError("The reviewed merge changed. Preview again.")
        chat_delivery.preflight(log, plan.pin, automatic=event.tokens[0] in board.groups)
        if _plan(log, board, event) != plan:
            raise ValueError("The merge inputs changed before reservation.")
        journal = LocalEventStore(store, create=False, expected_location=log.location)
        claim = journal.append(
            log.project.scope, _record(log, event, plan), expected_sequence=log._head
        )
        if claim.sequence != log._head + 1:
            raise ValueError("Merge already reserved. Check the original receipt.")

    profile = plan.pin.scope.profile
    postimage = plan.files | plan.changes

    def recheck(fresh: ChatLog) -> None:
        if (
            fresh._head != claim.sequence
            or journal.get_event(fresh.project.scope, claim.event_id) != claim
            or _plan(fresh, chat_delivery.replay(fresh), event) != plan
        ):
            raise ValueError("The merge grant or inputs changed.")

    def current() -> None:
        with chat_history(root, store) as fresh:
            recheck(fresh)
        chat_worktree.verify(plan.tree, postimage, profile=profile)

    try:
        with chat_history(root, store) as fresh:
            recheck(fresh)
        chat_worktree.materialize(
            log.location[0],
            claim.event_id,
            plan.files,
            plan.changes,
            profile=profile,
            expected_location=log.location,
        )
        current()
        report = chat_delivery.run_checks(log, plan.pin, postimage, current)
        with chat_history(root, store) as fresh:
            recheck(fresh)
            chat_worktree.verify(plan.tree, postimage, profile=profile)
            if report.status == "passed":
                pin = hashlib.sha256(plan.patch).hexdigest()
                publish_packet(store, pin, plan.patch, expected_location=log.location)
            journal.append(
                fresh.project.scope,
                _record(fresh, event, plan, report),
                expected_sequence=claim.sequence,
            )
    except (OSError, ValueError):
        raise ValueError("Merge needs reconciliation. Inspect the private worktree.") from None
    with chat_history(root, store) as fresh:
        receipt = _inspect(fresh, chat_delivery.replay(fresh), event)
        if isinstance(receipt, _Plan):
            raise ValueError("Check the original merge receipt.")
        return receipt
