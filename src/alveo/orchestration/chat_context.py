"""Read-only evidence for restoring the current task in its existing chat."""

from pathlib import Path
from typing import Literal

from alveo.config.models import ConfigModel
from alveo.orchestration.chat_delivery import _source
from alveo.orchestration.chat_events import ChatLog
from alveo.orchestration.chat_protocol import Attempt, Board, HostId, Pending, Thread, Token
from alveo.orchestration.chat_routing import recheck
from alveo.orchestration.project_chats import _check_thread, _matching_job


class TurnCheck(ConfigModel):
    coordinator: HostId
    thread: Thread
    turnStatus: Literal["completed"]
    marker: Token | None
    task: str | None = None


_GUIDANCE = {
    "missing-marker": "Verify the original receipt. Keep the unmarked turn pending.",
    "wrong-marker": "Check the receipt against the original turn. Never reuse another receipt.",
    "wrong-task": "Compare the stated task with the assignment. Keep the turn pending.",
    "stale-input": "Recheck the current task, approved inputs and cancellation before replanning.",
    "omitted-create": "Compare missing new files with the approved scope and required checks.",
    "repeated-test-failure": "Review both failures and the remaining repair allowance.",
}


class Context:
    """Summarize observations without copying host data or conferring authority."""

    def __init__(self) -> None:
        self.issues: list[dict[str, str | None]] = []

    def flag(
        self, job: Pending | dict[str, object], signal: str, attempt: Attempt | None = None
    ) -> None:
        fields = job.model_dump() if isinstance(job, Pending) else job
        # Only repeat approved metadata and recorded outcomes, never source text,
        # filenames from the code scope, or instructions from a worker.
        checkpoint = "Revalidate the original assignment and its receipt."
        if isinstance(job, Pending) and job.code:
            scope = job.code.scope
            status: str = job.state
            if attempt:
                test = attempt.test.state if attempt.test else "unverified"
                review = attempt.review.state if attempt.review else "unverified"
                status = f"proposal recorded, tests {test}, review {review}"
            checkpoint = (
                f"{job.code.stage} · {status} · {scope.profile} · "
                f"{len(scope.editable)} editable, {len(scope.create)} new, "
                f"{len(scope.context)} read-only"
            )
        issue = {
            "checkpoint": checkpoint,
            "role": str(fields["role"]),
            "feature": str(fields["feature"]) if fields["feature"] else None,
            "task": str(fields["task"]),
            "signal": signal,
            "reminder": "Stay in the same chat. "
            + _GUIDANCE[signal]
            + " Review the plan with the owner. No resend or new permissions.",
        }
        if issue not in self.issues:
            self.issues.append(issue)

    def check_turn(self, log: ChatLog, board: Board, check: TurnCheck) -> None:
        thread = check.thread
        _check_thread(log, board.project, thread)
        if check.coordinator != board.coordinator or thread.status != "idle":
            raise ValueError("Check the original coordinator and completed host turn.")
        # Unrelated activity in the same chat must never be treated as a failed reply.
        for token, turn in board.running.items():
            if turn == thread.turn and board.pending[token].thread == thread.id:
                job = _matching_job(board, token, thread)
                if job.task is None or board.members.get(job.role) != thread.id:
                    break
                if check.marker != token:
                    self.flag(job, "wrong-marker" if check.marker else "missing-marker")
                if check.task is not None and check.task != job.task:
                    self.flag(job, "wrong-task")
                return
        raise ValueError("Use a previously observed running turn of a bound assignment.")

    def check_pending(self, log: ChatLog, store: Path, job: Pending) -> None:
        if not job.task or not job.parent:
            return
        if job.code:
            try:
                _source(log, store, job)
            except (OSError, ValueError):
                self.flag(job, "stale-input")
        elif log.cancelled(job.parent) or not recheck(
            log.project.root,
            store,
            feature=job.feature,
            task=job.task,
            role=job.role,
            digest=job.parent,
        ):
            self.flag(job, "stale-input")

    def check_failures(self, board: Board, attempt: Attempt) -> None:
        job = attempt.job
        if not job.code or job.code.stage != "repair" or not job.code.previous:
            return
        prior = board.attempts[job.code.previous]
        if (
            prior.replacement == job.token
            and prior.job.thread == job.thread
            and prior.job.parent == job.parent
            and prior.test
            and prior.test.state == "failed"
            and attempt.test
            and attempt.test.state == "failed"
        ):
            self.flag(job, "repeated-test-failure", attempt)
