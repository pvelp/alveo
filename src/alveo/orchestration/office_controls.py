"""One private host interaction. A browser supplies a selection, never authority."""

import os
import secrets
from pathlib import Path
from time import monotonic
from typing import Any, Literal

from pydantic import Field, field_validator

from alveo.config.models import ConfigModel, StableId
from alveo.orchestration.advisor import Digest
from alveo.orchestration.chat_context import Context
from alveo.orchestration.chat_delivery import replay
from alveo.orchestration.chat_events import ChatLog, chat_history
from alveo.orchestration.chat_protocol import Assign, Board, HostId, Next, Thread
from alveo.orchestration.continuation import _lease
from alveo.orchestration.coordinator import _planning, _recorded
from alveo.orchestration.office_requests import Choice, OfficeGroup, chat_pins, preview
from alveo.orchestration.project_chats import _check_snapshots, _coordinate
from alveo.orchestration.runs import _digest


class Selection(ConfigModel):
    action: Literal["assign", "review", "pause", "open-chat"]
    role: StableId
    pin: Digest
    task: str | None = Field(default=None, pattern=r"^T[0-9]{3,8}$")


class Host(ConfigModel):
    coordinator: HostId
    threads: list[Thread] = Field(min_length=1, max_length=32)

    @field_validator("threads", mode="before")
    @classmethod
    def unarchived(cls, value: object) -> list[dict[str, Any]]:
        if not isinstance(value, list) or not all(
            isinstance(row, dict) and row.get("archived") is False for row in value
        ):
            raise ValueError("Confirm current unarchived chats.")
        return [{k: v for k, v in row.items() if k != "archived"} for row in value]


def _verify_host(log: ChatLog, board: Board, host: Host) -> None:
    if host.coordinator != board.coordinator:
        raise ValueError("Check the original coordinator.")
    _check_snapshots(log, board, host.threads)
    active = {
        job.thread: board.running[k] for k, job in board.pending.items() if k in board.running
    }
    for thread in host.threads:
        if thread.status != ("active" if thread.id in active else "idle") or (
            thread.turn != active.get(thread.id, board.last_turns.get(thread.id))
        ):
            raise ValueError("Observe the original turns before continuing.")


class Transaction:
    """Rebuild the exact host preview under lock, once per confirmation."""

    def __init__(self, root: Path, store: Path, feature: str | None, choice: Selection):
        self.root, self.store, self.feature, self.choice = root, store, feature, choice
        self._salt = secrets.token_hex(16)
        self._deadline = monotonic() + 180
        self._preview: str | None = None
        self._spent = False

    def prepare(self, host: Host) -> dict[str, Any]:
        if self._spent or self._preview is not None:
            raise ValueError("Use a fresh selection.")
        result = self._execute(host, None)
        self._preview = str(result["digest"])
        return result

    def confirm(self, host: Host, digest: str) -> dict[str, Any]:
        if self._spent or not self._preview or digest != self._preview:
            self._spent = True
            raise ValueError("Review this selection first.")
        self._spent = True
        return self._execute(host, digest)

    def _plan(
        self, log: ChatLog, host: Host, body: dict[str, Any], approval: str | None
    ) -> dict[str, Any]:
        digest = _digest(
            [
                "office-control-v1",
                self._salt,
                log.binding,
                log.last,
                log._head,
                self.feature,
                self.choice.model_dump(),
                host.model_dump(),
                body,
            ]
        )
        if monotonic() >= self._deadline or (approval is not None and digest != approval):
            raise ValueError("The selection expired or changed.")
        return {
            **body,
            "state": "preview",
            "action": self.choice.action,
            "role": self.choice.role,
            "accepted": False,
            "digest": digest,
        }

    def _execute(self, host: Host, approval: str | None) -> dict[str, Any]:
        choice = self.choice
        with chat_history(self.root, self.store) as log:
            board = replay(log)
            _verify_host(log, board, host)
            text: list[dict[str, object]] = []
            report = _recorded(log, self.store, board, Context(), text_work=text)
            command: Assign | Next
            if choice.action == "assign":
                if not choice.task or not self.feature:
                    raise ValueError("Select one ready task.")
                rows = _planning(log, self.store, board, self.feature, report, office=True)["queue"]
                group = OfficeGroup(
                    **host.model_dump(),
                    requests=[Choice(task=choice.task, role=choice.role, pin=choice.pin)],
                )
                prepared = preview(log, self.store, self.feature, rows, group)
                command = Assign.model_validate(prepared["command"])
                details = prepared["preview"]
            else:
                if (
                    choice.task
                    or chat_pins(log, board, report, text).get(choice.role) != choice.pin
                ):
                    raise ValueError("Refresh this employee.")
                if choice.action == "open-chat":
                    plan = self._plan(log, host, {"calls": [], "opened": False}, approval)
                    if approval is None:
                        return plan
                    return {
                        **plan,
                        "state": "target-matched",
                        "target": board.members[choice.role],
                        "tool": "navigate_to_codex_page",
                    }
                if choice.action == "pause":
                    return self._pause(log, board, host, approval)
                matches = [
                    token
                    for token, attempt in board.attempts.items()
                    if not attempt.replacement
                    and attempt.job.role == choice.role
                    and attempt.job.feature == self.feature
                    and board.next_step(token) == "review"
                ]
                if len(matches) != 1:
                    raise ValueError("Select an author with one tested proposal.")
                token = matches[0]
                grant = board.groups.get(token)
                command = Next(
                    action="next",
                    token=token,
                    group=grant,
                    step="review" if grant else None,
                    coordinator=host.coordinator,
                    threads=host.threads,
                )
                details = _coordinate(log, self.store, command, None, preview_review=True)
            if not isinstance(details, dict) or details["state"] != "preview":
                raise ValueError("A fresh review is needed.")
            plan = self._plan(log, host, details, approval)
            if approval is None:
                return plan
            automatic = isinstance(command, Next) and command.group is not None
            receipt = _coordinate(
                log, self.store, command, None if automatic else str(details["digest"])
            )
            if not isinstance(receipt, dict) or receipt.get("state") != "reserved":
                raise ValueError("Check the original reservation. Never retry automatically.")
            return receipt

    def _pause(
        self, log: ChatLog, board: Board, host: Host, approval: str | None
    ) -> dict[str, Any]:
        matches = []
        for group, claim in board.grants.items():
            if group in board.stopped or not any(
                job.role == self.choice.role and job.feature == self.feature
                for job in claim.pending
            ):
                continue
            key = _digest([log.binding, group])
            with _lease(log.location, key, create=False) as (lease, active, directory):
                if (
                    lease
                    and active
                    and lease.update(directory) in ("starting", "running", "waiting")
                ):
                    matches.append(group)
        if len(matches) != 1:
            raise ValueError("A single active local runner is required.")
        group = matches[0]
        with _lease(log.location, _digest([log.binding, group]), create=False) as (
            lease,
            active,
            directory,
        ):
            if (
                not lease
                or not active
                or lease.update(directory) not in ("starting", "running", "waiting")
            ):
                raise ValueError("The runner is no longer active.")
            stat = os.fstat(lease.fd)
            info = {
                "calls": [],
                "group": group,
                "runner": _digest([stat.st_ino, stat.st_mtime_ns]),
                "tasks": [job.task for job in board.grants[group].pending],
            }
            plan = self._plan(log, host, info, approval)
            if approval is not None:
                plan["state"] = lease.update(directory, "stopping")
            return plan
