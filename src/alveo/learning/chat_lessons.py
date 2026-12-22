"""Derive inert, replayable suggestions from applied local chat integrations."""

from dataclasses import dataclass
from typing import Any

from alveo.bootstrap.project import _lock_project, registered_manifest
from alveo.learning.experience import ExperienceJournal, _digest, _event_digest
from alveo.learning.sanitize import CandidateDraft, SourceRef
from alveo.orchestration import chat_accept, chat_delivery
from alveo.orchestration.chat_events import ChatLog
from alveo.orchestration.chat_protocol import Board
from alveo.orchestration.runs import _project
from alveo.storage import StoredEvent


@dataclass(frozen=True)
class ChatLesson:
    source: SourceRef
    task_tests: tuple[int, ...]
    integration_tests: int

    @property
    def skill_id(self) -> str:
        return "review-changes" if len(self.task_tests) > 1 else "review-change"

    def steps(self) -> tuple[str, ...]:
        steps = (
            "Check the test results for each proposed change.",
            "Confirm independent review of the same version before acceptance.",
            "Verify the complete result before acceptance.",
        )
        if len(self.task_tests) > 1:
            return (*steps, "Reject separate test results without a complete test of the changes.")
        return steps

    def summary(self) -> dict[str, Any]:
        return {
            "source": self.source.model_dump(mode="json"),
            "skill": self.skill_id,
            "tasks": len(self.task_tests),
            "task_tests": self.task_tests,
            "integration_tests": self.integration_tests,
            "patches": self.steps(),
            "promotion_eligible": False,
        }

    def draft(self, license: str, attribution: str) -> CandidateDraft:
        return CandidateDraft(
            schema_version=1,
            kind="skill",
            id=self.skill_id,
            version="1.0.0",
            rationale="Verify the complete result before acceptance.",
            patches=self.steps(),
            conditions=("The proposed changes have test results.",),
            examples=("Separate tests pass and the complete test fails.",),
            failure_cases=("Missing independent review.", "Review of a different version."),
            eval_proposals=(
                "Verify that missing review is rejected.",
                "Check a failed test of the complete result.",
            ),
            license=license,
            attribution=attribution,
            sources=(self.source,),
        )


def _lesson(log: ChatLog, board: Board, receipt: StoredEvent) -> ChatLesson:
    if (
        not log._journal
        or receipt.kind != chat_accept._RECEIPT
        or receipt.scope != log.project.scope
    ):
        raise ValueError("Missing chat application evidence.")
    claim = log._journal.get_event(receipt.scope, receipt.causation_id or "")
    if not claim or not claim.causation_id:
        raise ValueError("Missing application approval.")
    key = claim.causation_id
    position = log.integrations.get(key)
    integration = next(
        (
            a.integration
            for a in board.attempts.values()
            if a.integration and a.integration.key == key
        ),
        None,
    )
    if (
        not integration
        or not position
        or position[0] >= claim.sequence
        or receipt.sequence != claim.sequence + 1
        or receipt.event_id != _digest([chat_accept._RECEIPT, log.binding, key])
        or len(set(integration.tokens)) != len(integration.tokens)
        or chat_accept.application_state(log, integration) != "applied"
    ):
        raise ValueError("Check integration and application history.")
    jobs = chat_accept._reviewed_jobs(log, board, integration)
    counts = []
    for attempt in jobs:
        if not attempt.job.parent or log.cancelled(attempt.job.parent) or not attempt.test:
            raise ValueError("Missing or cancelled task.")
        counts.append(attempt.test.tests)
    digest = _digest(
        ["chat-lesson-v1", log.binding, position, _event_digest(claim), _event_digest(receipt)]
    )
    return ChatLesson(
        SourceRef(event_id="chat-" + receipt.event_id, source_sha256=digest),
        tuple(counts),
        integration.tests,
    )


def after_application(log: ChatLog, board: Board, receipt: StoredEvent) -> dict[str, Any]:
    """Advisory only. Never report a durable application as failed due to learning."""
    try:
        manifest, _, consent = registered_manifest(log.project.root)
        if (
            not manifest.learning
            or not manifest.learning.enabled
            or consent != log.project.registration_digest
        ):
            return {}
        return {"learning": _lesson(log, board, receipt).summary()}
    except Exception:
        return {"learning": {"state": "unavailable"}}


def _history(feed: ExperienceJournal) -> tuple[ChatLog, Board]:
    feed._require_consent()
    log = ChatLog(feed.root, feed._store.location[0], _project(feed.root, provider=None))
    if (
        log.project.kind != "software"
        or log.location != feed._store.location
        or log.project.scope != feed.scope
    ):
        raise ValueError("Invalid source registration.")
    try:
        return log, chat_delivery.replay(log)
    except (KeyError, AssertionError, IndexError) as exc:
        raise ValueError("Invalid project chat history.") from exc


def verified_lesson(feed: ExperienceJournal, ref: SourceRef) -> ChatLesson:
    """Caller owns the project lock, including during promotion and resolution."""
    log, board = _history(feed)
    event = feed._store.get_event(feed.scope, ref.event_id.removeprefix("chat-"))
    if event is None:
        raise ValueError("Missing original application.")
    lesson = _lesson(log, board, event)
    if lesson.source != ref:
        raise ValueError("Changed chat evidence.")
    return lesson


def discover(feed: ExperienceJournal, after: int, limit: int) -> tuple[list[ChatLesson], int]:
    with _lock_project(feed.root):
        log, board = _history(feed)
        events = feed._store.read_events(
            feed.scope, after_sequence=after, limit=limit, kinds=(chat_accept._RECEIPT,)
        )
        lessons = [_lesson(log, board, row) for row in events]
        feed._require_consent()
        return lessons, events[-1].sequence if events else after
