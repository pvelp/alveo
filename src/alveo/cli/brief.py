"""Interactive, independent project brief authoring."""

import os
import stat
import sys
import termios
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path, PurePosixPath
from typing import Literal
from uuid import uuid4

import typer

from alveo.bootstrap.discovery import _directory, _read
from alveo.context.brief import SOURCE_LIMIT, draft_prompt, parse_questions, question_prompt, render
from alveo.providers.runtimes.brief import Message, PendingDelivery
from alveo.providers.runtimes.codex_client import CodexClient
from alveo.providers.runtimes.desktop import Desktop
from alveo.storage._atomic import rename_no_replace

_SOURCE = "brief.md"
_PROPOSAL = "brief.proposed.md"


class _Stop(ValueError):
    """Only operator-facing messages authored here may be echoed."""


def _interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def _confirm(action: str) -> None:
    # A multiline paste into a free-text prompt must not consent to a later send.
    if sys.stdin.isatty():
        termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)
    if not typer.confirm(action, default=False):
        typer.echo("Cancelled. No brief saved.")
        raise typer.Exit()


def _stamp(fd: int, name: str) -> tuple[int, int, int] | None:
    try:
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise _Stop("Use regular, single-link brief files only.")
    return info.st_dev, info.st_ino, info.st_ctime_ns


def _save(fd: int, target: str, text: str, current: Callable[[], None]) -> None:
    current()
    temp = f".brief-{uuid4().hex}.tmp"
    handle = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=fd)

    def owned() -> bool:
        return os.path.samestat(os.fstat(handle), os.stat(temp, dir_fd=fd, follow_symlinks=False))

    with os.fdopen(handle, "wb") as stream:
        published = False
        try:
            stream.write(text.encode())
            stream.flush()
            os.fsync(handle)
            current()
            if not owned() or os.fstat(handle).st_nlink != 1:
                raise _Stop("Temporary file changed.")
            rename_no_replace(fd, temp, fd, target)
            published = True
        finally:
            if not published:
                with suppress(FileNotFoundError):
                    if owned():
                        os.unlink(temp, dir_fd=fd)
    os.fsync(fd)


def _select(runtime: str, project: Path) -> Callable[[int, str], Message]:
    if runtime == "openbot":
        typer.echo("Choose an isolated agent with Local scripts and no project access.")
        desktop = Desktop()
        try:
            agents = desktop.agents()
            if not agents:
                raise ValueError
            index = 0
            if len(agents) > 1:
                for number, agent in enumerate(agents, start=1):
                    typer.echo(f"{number}. {agent['name']} ({agent['id']})")
                index = typer.prompt("Agent number", type=int) - 1
                if not 0 <= index < len(agents):
                    raise _Stop("Select one of the listed agents.")
            selected = agents[index]
            pins = desktop.identity(selected["id"])
            if pins["agent_name"] != selected["name"]:
                raise ValueError
        except (OSError, ValueError):
            raise _Stop(
                "Check OpenBot Desktop 0.88.0 or 0.89.0 and the agent's Local scripts access."
            ) from None
        return lambda turn, text: Message.openbot(pins, text)

    if runtime != "codex":
        raise _Stop("Choose openbot or codex.")
    typer.echo("Use two fresh, independently signed-in Codex homes and a reviewed sandbox policy.")

    def path(label: str) -> Path:
        value = Path(typer.prompt(label)).expanduser()
        if not str(value).isprintable() or not value.is_absolute() or value.is_relative_to(project):
            raise _Stop("Use absolute paths outside this project.")
        return value

    binary = path("Codex 0.175.0 binary")
    boundary = path("Sandbox policy")
    homes = (path("Questions home"), path("Draft home"))
    if homes[0].samefile(homes[1]):
        raise _Stop("Use distinct Codex homes.")
    clients = [CodexClient(binary, home, boundary) for home in homes]
    try:
        identities = [client.identity() for client in clients]
    except ValueError:
        raise _Stop("Check the pinned Codex binary, private homes and boundary.") from None
    return lambda turn, text: Message.codex(clients[turn], identities[turn], text)


def _author(fd: int, project: Path, runtime: str | None) -> None:
    stamp = _stamp(fd, _SOURCE)
    target = _PROPOSAL if stamp else _SOURCE

    def current() -> None:
        if not os.path.samestat(os.fstat(fd), project.stat()) or _stamp(fd, _SOURCE) != stamp:
            raise _Stop("Project or brief.md changed. Review it before starting again.")
        if _stamp(fd, target) is not None:
            raise _Stop(f"{target} already exists. Move it yourself to keep both versions.")

    current()
    typer.echo("Use plain text without secrets, links, private paths or personal contact details.")
    if stamp:
        _confirm("Read brief.md from the current directory for local preview")
        current()
        idea = _read(fd, PurePosixPath(_SOURCE), SOURCE_LIMIT).decode().replace("\r\n", "\n")
    else:
        idea = typer.prompt("Describe your project in one line")
    current()
    try:
        first = question_prompt(idea)
    except ValueError:
        raise _Stop("Use up to 16 KiB of plain text without links or private data.") from None
    select = _select(
        runtime or typer.prompt("AI client (openbot or codex)", default="openbot"), project
    )

    def exchange(turn: int, prompt: str) -> str:
        current()
        message = select(turn, prompt)
        typer.echo(f"\nMessage {turn + 1} of 2 to {message.recipient}\n")
        typer.echo(message.text)
        typer.echo("\nThe provider may retain this text and charge your account.")
        _confirm(f"Send this message to {message.recipient}")
        typer.echo("Waiting for the client…")
        result = message.send(project, current)
        current()
        return result

    raw = exchange(0, first)
    try:
        questions = parse_questions(raw)
    except ValueError:
        raise _Stop("The client did not return a safe list of up to five questions.") from None
    answers = []
    if questions:
        typer.echo("Questions from the client. Press Enter to leave a decision open.")
        for number, question in enumerate(questions, start=1):
            reply = typer.prompt(f"{number}. {question}", default="", show_default=False)
            answers.append((question, reply.strip()))
    try:
        second = draft_prompt(idea, answers)
    except ValueError:
        raise _Stop("Use plain answers of at most 600 characters. No answers sent.") from None
    result = exchange(1, second)
    try:
        proposal = render(idea, answers, result)
    except ValueError:
        raise _Stop("The client did not return a safe structured draft. No brief saved.") from None
    typer.echo(f"\nProposed {target} for review\n")
    typer.echo(proposal)
    _confirm(f"Create {target} in the current directory")
    _save(fd, target, proposal, current)
    typer.echo(f"Created {target}. No requirements accepted or tasks started.")


def brief(runtime: Literal["openbot", "codex"] | None = None) -> None:
    """Turn an idea or brief.md into a reviewed draft with OpenBot or Codex."""
    try:
        if not _interactive():
            raise _Stop("Run alveo brief in an interactive terminal.")
        project = Path.cwd()
        with _directory(None, project.parts[1:]) as fd:
            _author(fd, project, runtime)
    except (typer.Exit, typer.Abort):
        raise
    except PendingDelivery as exc:
        typer.echo(
            f"Pending delivery. Check the client before any further send. After reconciliation "
            f"move the marker ~/.alveo-briefs/{exc} out of that directory.",
            err=True,
        )
    except _Stop as exc:
        typer.echo(str(exc), err=True)
    except (ValueError, KeyError, OSError, RuntimeError, termios.error):
        typer.echo(
            "Stopped. Check the selected files, text limits and client response. "
            "No automatic retry.",
            err=True,
        )
    else:
        return
    raise typer.Exit(2)
