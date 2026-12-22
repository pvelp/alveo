"""Owner-local, advisory review practices derived from applied integrations."""

from itertools import islice
from typing import Any

from alveo.bootstrap.project import registered_manifest
from alveo.learning.candidate import SourceRights
from alveo.learning.chat_lessons import ChatLesson, _lesson
from alveo.learning.promotion import Record
from alveo.orchestration import chat_accept, chat_delivery
from alveo.orchestration.chat_events import ChatLog
from alveo.orchestration.chat_protocol import Board
from alveo.orchestration.hook_lifecycle import skill_transition
from alveo.orchestration.runs import _digest


def _withdrawn(log: ChatLog, skill: str) -> bool:
    """A negative Evolution decision vetoes this practice. No receipt grants permission."""
    assert log._journal
    stream = "learning-promotion-" + _digest(
        [log.project.registration_instance, "skill", skill, "1.0.0"]
    )
    rows = log._journal.read_events(log.project.scope, correlation_id=stream, limit=9)
    for row in rows:
        record = Record.model_validate_json(row.payload_json)
        command = record.command
        if (
            row.kind != "learning.private-promotion"
            or row.event_id != record.revision
            or command.action in ("revoke", "rollback")
            or command.result == "evaluation-failed"
            or command.observation == "withdraw-recommended"
        ):
            return True
        # A recorded release must still trace to its candidate and all four decisions.
        if command.action == "promote" and (
            skill_transition(log._journal, log.project.registration_instance, row)
            != "skill.released"
        ):
            raise ValueError("Incomplete practice release evidence.")
    return len(rows) == 9


def _matching(
    log: ChatLog, board: Board, profile: str, grouped: bool
) -> tuple[list[ChatLesson], int]:
    if not log._journal:
        return [], 0
    toolchain = chat_delivery._profile(profile)
    matches = []
    repaired = 0
    # Each successful integration key appears once, including multi-task changes.
    for key in islice(reversed(log.integrations), 64):
        receipt = log._journal.get_event(
            log.project.scope, _digest([chat_accept._RECEIPT, log.binding, key])
        )
        if not receipt:
            continue
        lesson = _lesson(log, board, receipt)
        if (len(lesson.task_tests) > 1) != grouped:
            continue
        jobs = [a for a in board.attempts.values() if a.integration and a.integration.key == key]
        if jobs and all(
            a.job.code
            and a.job.code.scope.profile == profile
            and a.job.code.toolchain == toolchain
            and a.test
            and a.test.profile == toolchain
            and a.integration
            and a.integration.profile == toolchain
            for a in jobs
        ):
            matches.append(lesson)
            if any(a.job.code and a.job.code.stage == "repair" for a in jobs):
                repaired += 1
            if len(matches) == 8:
                break
    return matches, repaired


def practices(
    log: ChatLog,
    board: Board,
    profile: str,
    tasks: int,
    *,
    draft_rights: SourceRights | None = None,
) -> dict[str, Any]:
    """Read under the caller's project lock. Only fixed guidance may enter a prompt."""
    manifest, _, consent = registered_manifest(log.project.root)
    if (
        not manifest.learning
        or not manifest.learning.enabled
        or consent != log.project.registration_digest
    ):
        raise ValueError("Check project learning consent.")
    lessons, repaired = _matching(log, board, profile, tasks > 1)
    state = "insufficient-evidence"
    guidance = None
    if lessons and _withdrawn(log, lessons[0].skill_id):
        state = "withdrawn"
        lessons = []
        repaired = 0
    elif len(lessons) >= 2:
        state = "suggested"
        guidance = (
            "Before returning your proposal, trace the supplied tests against the exact "
            "change an independent reviewer will see. Flag gaps without claiming a test run."
        )
        if tasks > 1:
            guidance += (
                " Check assumptions shared across changes. Separate passing results cannot "
                "establish that the combined result works."
            )
        if repaired >= 2:
            guidance += (
                " Identify a regression case before drafting. Compare the expected result "
                "with both the original and proposed behavior within the assigned scope."
            )
    if draft_rights:
        # Recurrence is an eligibility check. ADR-064 pins one reviewed source per draft.
        selected = [
            item for item in lessons if item.source.source_sha256 == draft_rights.source_sha256
        ]
        if state != "suggested" or len(selected) != 1:
            raise ValueError("Select one source from a current recurring practice.")
        return (
            selected[0]
            .draft(draft_rights.license, draft_rights.attribution)
            .model_dump(mode="json")
        )
    return {
        "state": state,
        "profile": profile,
        "grouped": tasks > 1,
        "samples": len(lessons),
        "repaired_samples": repaired,
        "sources": [lesson.source.model_dump(mode="json") for lesson in lessons],
        "guidance": guidance,
        "activated": False,
    }


def assignment_advice(log: ChatLog, board: Board, profile: str, tasks: int) -> dict[str, Any]:
    """Optional only. Removing guidance also invalidates a prior preview digest."""
    try:
        report = practices(log, board, profile, tasks)
        return report if report["guidance"] else {}
    except Exception:
        return {}
