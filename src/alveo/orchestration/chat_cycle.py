"""Nonblocking chat turns for a single already authorized Balanced grant."""

import os
from contextlib import ExitStack
from pathlib import Path

from pydantic import Field

from alveo.bootstrap._workspace_store import _store_dir
from alveo.config.models import ConfigModel
from alveo.orchestration import balanced
from alveo.orchestration.advisor import Digest
from alveo.orchestration.chat_context import Context
from alveo.orchestration.chat_delivery import replay
from alveo.orchestration.chat_events import chat_history
from alveo.orchestration.chat_protocol import Advance, HostId, Thread, Token
from alveo.orchestration.continuation import _STATES, _Lease, _lease, _selection, _Stop
from alveo.orchestration.coordinator import _recorded
from alveo.orchestration.foreground import Resume, watch
from alveo.orchestration.group_advance import _select, advance


class Cycle(ConfigModel):
    coordinator: HostId
    host_unavailable: bool = Field(default=False, strict=True)
    group: Token | None = None
    cursor: Digest | None = None
    threads: list[Thread] = Field(default_factory=list, max_length=32)


def progress(root: Path, store: Path, request: Cycle) -> dict[str, object]:
    """Never hold the journal lock while a test runs or the host fetches metadata."""
    if request.host_unavailable and (request.cursor or request.threads):
        raise ValueError("An unavailable host cannot supply fresh observations.")
    if bool(request.threads) != bool(request.cursor) or (request.cursor and not request.group):
        raise ValueError("Supply the group and refresh cursor with fresh observations.")
    with ExitStack() as stack:
        with chat_history(root, store) as log:
            board = replay(log)
            if board.coordinator != request.coordinator:
                raise ValueError("Check the original coordinator.")
            group = request.group
            if not group:
                candidates = balanced.unresolved(log, board)
                if len(candidates) != 1:
                    return {"state": "select" if candidates else "idle", "accepted": False}
                group = candidates[0]
            key, position, grant = _selection(
                log, board, Resume(coordinator=request.coordinator, group=group)
            )
            if request.cursor and position != request.cursor:
                raise ValueError("The group changed.")
            cmd = Advance(
                action="advance",
                group=group,
                coordinator=request.coordinator,
                cursor=position,
                threads=request.threads,
            )
            base: dict[str, object] = {"group": group, "accepted": False}
            if grant.itinerary:
                base.update(wave=grant.itinerary.wave, waves=grant.itinerary.waves)
            if group in board.stopped:
                return {**base, "state": "blocked"}
            if board.pending:
                report = _recorded(log, store, board, Context())
                confirmed = watch(log, board, group).running
                uncertain = bool(
                    request.host_unavailable
                    or report["blockers"]
                    or report["context"]
                    or set(confirmed) != set(board.pending)
                )
                from alveo.orchestration.overlap import approved_window

                if uncertain or not approved_window(log, board, board.grants[group]):
                    return {
                        **base,
                        "state": "reconcile" if uncertain else "waiting",
                        "running": len(confirmed),
                        **(
                            {"wait_guidance": report["wait_guidance"]}
                            if "wait_guidance" in report and set(confirmed) == set(board.pending)
                            else {}
                        ),
                    }
            wave = False
            if request.threads:
                needed = _select(log, board, cmd, fresh=False)
                if not isinstance(needed, dict) or needed.get("state") != "refresh":
                    raise ValueError("Fresh host input was not requested.")
                wave = needed.get("step") == "wave"
            with _lease(log.location, key, create=True) as (lease, active, directory):
                if not lease or active:
                    return {**base, "state": "busy"}
                runner = _Lease(log.location, key, os.dup(lease.fd))
                stack.callback(os.close, runner.fd)
                runner.update(directory, "starting")

        # Retain only the group lease. Re-enter the private directory under
        # its short lock, in the same order as stop and detached runners.
        def update(state: str) -> str:
            with _store_dir(store, runner.location) as current:
                return runner.update(current, state)

        def guard() -> None:
            update("running")

        try:
            outcome = advance(root, store, cmd, guard=guard, return_position=True)
            state = str(outcome["state"])
            if outcome.get("stage") == "integrate" and state in ("passed", "failed"):
                state = "patch" if state == "passed" else "combined-failure"
            if state == "checking":
                state = "reconcile"
            update(state if state in _STATES else "idle")
            if request.host_unavailable and state == "refresh":
                # Withhold the cursor. The host must refresh observations on return.
                return {**base, "state": "wait", "reason": "host-unavailable"}
            if state == "reserved":
                if wave and grant.itinerary:
                    base["wave"] = grant.itinerary.wave + 1
                return {**outcome, **base}
            return {
                **base,
                "state": state,
                **{k: outcome[k] for k in ("step", "role", "cursor") if k in outcome},
            }
        except _Stop:
            return {**base, "state": update("stopped")}
