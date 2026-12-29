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

CHECK_GUIDANCE = {
    **_GUIDANCE,
    "reminder-spent": "The same-chat reminder was already used. Do not resend. Inspect the turn.",
    "unverified": "No current check. Verify the task in the same chat before continuing.",
    "current": "The latest checked turn matches the assignment. Keep the existing review gates.",
    "activity": "New activity followed the assignment. Confirm the current scope in the same chat.",
    "unconfirmed": "Check delivery in the same chat before continuing. Never resend blindly.",
    "in-progress": "Wait for the original turn and check its receipt in the same chat.",
    "recovered": "A checked reply replaced the stale result in the same chat. Continue review.",
}


class Context:
    """Summarize observations without copying host data or conferring authority."""

    def __init__(self) -> None:
        self.issues: list[dict[str, str | None]] = []
        self.checked: set[str] = set()
        self.recovery: dict[str, dict[str, str | None]] = {}

    def health(self, board: Board) -> dict[str, str]:
        """Only a checked, current turn can be clear. Any unresolved signal wins."""
        health = dict.fromkeys(board.members, "unknown")
        for result in board.results:
            role = str(result["role"])
            thread = board.members.get(role)
            if not thread:
                continue
            current = result["thread"] == thread and result["turn"] == board.last_turns.get(thread)
            health[role] = "clear" if current and result["token"] in self.checked else "unknown"
        for job in board.pending.values():
            current = job.thread is not None and board.last_turns.get(job.thread) == job.before
            health[job.role] = "clear" if current and job.token in self.checked else "unknown"
        health.update(dict.fromkeys(self.recovery, "attention"))
        return health

    def checks(self, board: Board, health: dict[str, str]) -> dict[str, dict[str, str]]:
        """Explain the next precaution, including direct activity before any failed handoff."""
        reasons = dict.fromkeys(board.members, "unverified")
        stale = set()
        for result in board.results:
            role = str(result["role"])
            thread = board.members.get(role)
            if not thread or result["thread"] != thread:
                continue
            key = (thread, role, result["feature"], result["task"])
            recovered = key in stale and result["state"] == "review"
            if result["state"] == "stale":
                stale.add(key)
            elif result["state"] != "not-sent":
                stale.discard(key)
            if board.last_turns.get(thread) != result["turn"]:
                continue
            if result["token"] in self.checked:
                reasons[role] = "recovered" if recovered else "current"
        for role, thread in board.members.items():
            if (
                thread
                and thread in board.activity
                and board.last_turns.get(thread) == board.activity[thread]
            ):
                reasons[role] = "activity"
        for job in board.pending.values():
            if job.role in reasons:
                waiting = "unconfirmed" if job.state == "reserved" else "in-progress"
                reasons[job.role] = "current" if health[job.role] == "clear" else waiting
        for role, issue in self.recovery.items():
            reasons[role] = str(issue["signal"])
        for job in board.pending.values():
            group = board.groups.get(job.token)
            if (
                group
                and job.parent
                and (group, job.parent) in board.reminded
                and reasons.get(job.role) in {"wrong-marker", "missing-marker", "wrong-task"}
            ):
                reasons[job.role] = "reminder-spent"
                self.recovery[job.role]["reminder"] = CHECK_GUIDANCE["reminder-spent"]
        # A repair keeps the verified author. Pending turns still require
        # reconciliation, even when the next operation is already known.
        continuity = {
            attempt.job.role
            for token, attempt in board.attempts.items()
            if token in self.checked
            and attempt.job.thread == board.members.get(attempt.job.role)
            and board.next_step(token) == "repair"
        }
        routes = dict.fromkeys(board.members, "bound")
        for role in continuity:
            routes[role] = "continue"
        for job in board.pending.values():
            routes[job.role] = "reconcile"
        for role, reason in reasons.items():
            if role in self.recovery or reason == "activity":
                routes[role] = "restore"
        return {
            role: {"reason": reason, "next": CHECK_GUIDANCE[reason], "context": routes[role]}
            for role, reason in reasons.items()
        }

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
            # Prepare one local draft per employee, even beyond the display limit.
            # Keep task references separate from instructions for the handoff.
            role = str(fields["role"])
            self.recovery.setdefault(
                role,
                {
                    **issue,
                    "reminder": (
                        f"Continue as {role} in this same chat only after owner review. "
                        "Confirm the current task, approved scope and remaining checks. "
                        "Use the current receipt and keep the original attempt limits."
                    ),
                },
            )

    def check_turn(self, log: ChatLog, board: Board, check: TurnCheck) -> None:
        thread = check.thread
        _check_thread(log, board.project, thread)
        if check.coordinator != board.coordinator or thread.status != "idle":
            raise ValueError("Check the original coordinator and completed host turn.")
        # Unrelated activity in the same chat must never be treated as a failed reply.
        for token, turn in board.running.items():
            if turn == thread.turn and board.pending[token].thread == thread.id:
                job = _matching_job(log, board, token, thread)
                if job.task is None or board.members.get(job.role) != thread.id:
                    break
                if check.marker != token:
                    self.flag(job, "wrong-marker" if check.marker else "missing-marker")
                if check.task is not None and check.task != job.task:
                    self.flag(job, "wrong-task")
                self.checked.add(token)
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
        # A distinct proposal may still have one approved Balanced repair.
        if job.token in board.groups and board.next_step(job.token) == "repair":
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
