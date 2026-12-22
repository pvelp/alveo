"""Wait for recorded receipts and drive one approved group to its next boundary."""

from collections.abc import Callable, Iterator
from pathlib import Path
from time import sleep

from alveo.config.models import ConfigModel
from alveo.orchestration import chat_delivery, coordinator
from alveo.orchestration.advisor import Digest
from alveo.orchestration.chat_events import ChatLog, chat_history, host_record
from alveo.orchestration.chat_protocol import Advance, Board, HostId, Token
from alveo.orchestration.group_advance import advance, cursor
from alveo.orchestration.overlap import approved_window
from alveo.orchestration.runs import _digest


class Resume(ConfigModel):
    coordinator: HostId
    group: Token


class Start(Resume):
    cursor: Digest


class Watch(ConfigModel):
    head: int
    offset: int
    prefix: Digest
    running: dict[str, str]


def watch(log: ChatLog, board: Board, group: str) -> Watch:
    """Capture only the already verified turns belonging to this grant."""
    return Watch(
        head=log._head,
        offset=len(log.records),
        prefix=_digest([log.binding, group, log.records]),
        running={
            token: board.running[token]
            for token, job in board.pending.items()
            if board.groups.get(token) == group
            and job.state == "running"
            and token in board.running
            and (job.thread == board.members.get(job.role) or board.local_author(job))
            and board.last_turns.get(job.thread or "") == job.before
        },
    )


def _receipts_only(previous: Watch, current: ChatLog, group: str) -> bool:
    """Never adopt an unrelated journal change as a fresh continuation cursor."""
    offset = previous.offset
    receipts = current.records[offset:]
    return (
        previous.prefix == _digest([current.binding, group, current.records[:offset]])
        and current._head == previous.head + len(receipts)
        and all(
            item.get("kind") == "report"
            and (
                item.get("state") in ("proposed", "approve", "request_changes")
                or (
                    item.get("state") == "failed"
                    and item.get("reassess") is True
                    and item.get("stop_reason") == "incomplete-review"
                )
            )
            and item.get("turn") == previous.running.get(str(item.get("token")))
            and item.get("turn") is not None
            for item in map(host_record, receipts)
        )
    )


def coordinate(
    root: Path,
    store: Path,
    start: Start,
    *,
    guard: Callable[[], None] | None = None,
    baseline: Watch | None = None,
) -> Iterator[dict[str, object]]:
    """Only poll known running turns. The original host records each receipt separately."""
    previous = baseline
    running: dict[str, str] = {}
    while True:
        if guard:
            guard()
        with chat_history(root, store) as log:
            board = chat_delivery.replay(log)
            claim = board.grants.get(start.group)
            position = cursor(log, start.group)
            if (
                not claim
                or claim.coordinator != start.coordinator
                or board.coordinator != start.coordinator
                or (previous is None and start.cursor != position)
            ):
                raise ValueError("Check the original group and current cursor.")
            if start.group in board.stopped:
                state = "blocked"
            elif previous and not _receipts_only(previous, log, start.group):
                state = "reconcile"
            elif not board.pending or approved_window(log, board, claim):
                break
            elif any(
                board.groups.get(token) != start.group
                or (token in board.references and not board.references[token].prompt_sha256)
                or job.state != "running"
                or token not in board.running
                or (job.thread != board.members.get(job.role) and not board.local_author(job))
                or board.last_turns.get(job.thread or "") != job.before
                for token, job in board.pending.items()
            ):
                state = "reconcile"
            else:
                state = "waiting"
                now = coordinator._observed_at()
                if any(
                    coordinator._running_status(log.running_since.get(token), now) != "running"
                    for token in board.pending
                ):
                    state = "reconcile"
                try:
                    if claim.grant and claim.grant.itinerary:
                        from alveo.orchestration.milestone import revalidate

                        revalidate(log, board, claim)
                    for job in claim.pending:
                        chat_delivery._source(log, store, job)
                except (ValueError, OSError):
                    state = "stale"
        # Release the project lock before waiting, writing output or executing tests.
        if state != "waiting":
            yield {"state": state, "accepted": False}
            return
        if running != board.running:
            yield {"state": state, "running": len(board.running), "accepted": False}
        previous = watch(log, board, start.group)
        running = board.running
        sleep(2)

    # advance checks the cursor again under lock. Never supply host observations.
    result = advance(
        root,
        store,
        Advance(
            action="advance", coordinator=start.coordinator, group=start.group, cursor=position
        ),
        guard=guard,
    )
    state = str(result["state"])
    if state == "checking" or result.get("calls"):
        state = "reconcile"
    if result.get("stage") == "integrate" and state in ("passed", "failed"):
        state = "patch" if state == "passed" else "combined-failure"
    # Keep all prompts, private identifiers, file paths and patch bytes out of the stream.
    detail: dict[str, object] = {
        key: result[key] for key in ("step", "role") if state == "refresh" and key in result
    }
    yield {"state": state, "accepted": False, **detail}
