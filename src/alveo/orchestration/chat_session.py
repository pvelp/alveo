"""Ephemeral identity guard and nested local measurements for a pipe client."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from time import perf_counter_ns
from typing import TYPE_CHECKING

from alveo.storage import StoredEvent

if TYPE_CHECKING:
    from alveo.providers.runtimes.testbox import WebPayloads


@dataclass
class Session:
    binding: tuple[str, int, int] | None = None
    _web_payloads: "WebPayloads" = field(
        default_factory=dict, init=False, repr=False, compare=False
    )

    def check(self, binding: tuple[str, int, int]) -> None:
        if self.binding is None:
            self.binding = binding
        elif self.binding != binding:
            raise ValueError("Project, team or journal changed. Restart from --status.")


type VerifiedRows = dict[int, StoredEvent]

_active: ContextVar[tuple[Session, VerifiedRows] | None] = ContextVar("chat_session", default=None)
_times: ContextVar[dict[str, int] | None] = ContextVar("chat_times", default=None)


def check_binding(binding: str, device: int, inode: int) -> VerifiedRows | None:
    """Only share immutable, verified journal rows within one bound request."""
    active = _active.get()
    if active is None:
        return None
    session, rows = active
    session.check((binding, device, inode))
    return rows


@contextmanager
def request(session: Session, times: dict[str, int] | None) -> Iterator[None]:
    from alveo.providers.runtimes.testbox import command_scope

    identity = _active.set((session, {}))
    metrics = _times.set(times)
    try:
        with command_scope(session._web_payloads):
            yield
    finally:
        _times.reset(metrics)
        _active.reset(identity)


@contextmanager
def stage(name: str) -> Iterator[None]:
    times = _times.get()
    if times is None:
        yield
        return
    start = perf_counter_ns()
    try:
        yield
    finally:
        times[name] = times.get(name, 0) + perf_counter_ns() - start
