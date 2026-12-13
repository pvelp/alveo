"""One explicitly approved authoring message. No run, credentials or repository context."""

import os
import pwd
import secrets
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from time import monotonic, sleep

from alveo.bootstrap.discovery import _directory
from alveo.security.intake import _check_owner
from alveo.security.secrets import validate_task_text

from .codex_client import CodexClient
from .desktop import Desktop, validate_prompt


class PendingDelivery(Exception):
    """The owner must reconcile this project with the selected client."""


def _home() -> Path:
    return Path(pwd.getpwuid(os.geteuid()).pw_dir)


@contextmanager
def _claim(project: Path) -> Iterator[Callable[[], None]]:
    """Claim just before transport. Crashes and ambiguous outcomes keep the empty marker."""
    home = _home()
    if home.is_relative_to(project) or project.is_relative_to(home / ".alveo-briefs"):
        raise ValueError
    info = project.stat()
    name = sha256(f"{info.st_dev}:{info.st_ino}".encode()).hexdigest() + ".pending"
    with _directory(None, home.parts[1:]) as parent:
        _check_owner(parent, write_only=True)
        try:
            os.mkdir(".alveo-briefs", 0o700, dir_fd=parent)
            os.fsync(parent)
        except FileExistsError:
            pass
        with _directory(parent, (".alveo-briefs",)) as fd:
            _check_owner(fd)
            claimed: os.stat_result | None = None

            def acquire() -> None:
                nonlocal claimed
                try:
                    marker = os.open(
                        name,
                        os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW,
                        0o600,
                        dir_fd=fd,
                    )
                except FileExistsError:
                    raise PendingDelivery(name) from None
                try:
                    claimed = os.fstat(marker)
                finally:
                    os.close(marker)
                os.fsync(fd)

            try:
                yield acquire
                if claimed is None or not os.path.samestat(
                    claimed, os.stat(name, dir_fd=fd, follow_symlinks=False)
                ):
                    raise ValueError
                os.unlink(name, dir_fd=fd)
                os.fsync(fd)
            except (OSError, ValueError, KeyboardInterrupt) as exc:
                if claimed:
                    raise PendingDelivery(name) from exc
                raise


@dataclass(frozen=True, repr=False)
class Message:
    client: Desktop | CodexClient
    pins: dict[str, str]
    recipient: str
    text: str

    @classmethod
    def openbot(cls, pins: dict[str, str], text: str) -> "Message":
        validate_prompt(text.encode(), "0" * 32)
        recipient = f"OpenBot Desktop {pins['version']} — {pins['agent_name']} ({pins['agent_id']})"
        return cls(Desktop(), pins, recipient, text)

    @classmethod
    def codex(cls, client: CodexClient, pins: dict[str, str], text: str) -> "Message":
        text = (
            "Use the required outer schema with status proposed and the following JSON "
            "serialized as a string in summary.\n" + text
        )
        validate_task_text(text)
        return cls(client, pins, f"Codex {pins['version']} — {client.home}", text)

    def send(self, project: Path, current: Callable[[], None]) -> str:
        current()
        with _claim(project) as acquire:

            def authorize() -> None:
                current()
                acquire()

            if isinstance(self.client, CodexClient):
                result = self.client.send(self.text.encode(), self.pins, current=authorize)
                if result["status"] != "proposed":
                    raise ValueError
            else:
                agent = self.pins["agent_id"]
                receipt = self.client.send(
                    agent, self.text.encode(), secrets.token_hex(16), self.pins, current=authorize
                )
                deadline = monotonic() + 90
                while monotonic() < deadline:
                    result = self.client.status(agent, receipt["delivery_id"], self.pins)
                    if result["status"] == "completed":
                        break
                    if result["status"] not in ("queued", "running"):
                        raise ValueError
                    sleep(0.5)
                else:
                    raise ValueError
            if not result.get("answer"):
                raise ValueError
            return result["answer"]
