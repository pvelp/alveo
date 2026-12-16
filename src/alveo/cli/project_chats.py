"""Project chat protocol consumed by the installed coordinator Skill."""

import json
import sqlite3
import sys
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from alveo.cli._output import ProjectRoot, emit, fail
from alveo.config.loader import _json_mapping, _reject_json_constant

_LIMIT = 512 * 1024


def chat(
    store: Annotated[
        Path | None, typer.Option(help="Private journal. Defaults to the one from start.")
    ] = None,
    root: ProjectRoot = Path("."),
    approve_plan: Annotated[
        str | None, typer.Option(help="Reserve the exact reviewed host plan once.")
    ] = None,
    status: Annotated[
        bool, typer.Option("--status", help="Show bindings, outstanding calls and results.")
    ] = False,
) -> None:
    """Coordinate persistent Codex chats via the project Skill and JSON on stdin."""
    from alveo.orchestration.chat_protocol import COMMAND, Advance, Command, Status
    from alveo.orchestration.project_chats import coordinate

    command: Command | Advance
    from alveo.bootstrap.discovery import _root_path
    from alveo.bootstrap.start_environment import default_store

    try:
        if store is None:
            store = default_store(_root_path(root))
            if not store.exists():
                raise ValueError("Run alveo start in this folder or supply the original --store.")
        if status:
            command = Status(action="status")
        else:
            if sys.stdin.isatty():
                raise ValueError("Use the ALVEO Skill or supply chat JSON on stdin.")
            raw = sys.stdin.buffer.read(_LIMIT + 1)
            if len(raw) > _LIMIT:
                raise ValueError("The chat observation exceeds the input limit.")
            command = COMMAND.validate_python(
                json.loads(
                    raw.decode(),
                    object_pairs_hook=_json_mapping,
                    parse_constant=_reject_json_constant,
                )
            )
        emit(coordinate(root, store, command, approve_plan))
    except (ValidationError, UnicodeError, json.JSONDecodeError, RecursionError, TypeError):
        fail(ValueError("Invalid project chat JSON. Check action, IDs and observation fields."))
    except (OSError, sqlite3.Error):
        fail(ValueError("Cannot access the project or private chat journal. Check --status."))
    except ValueError as exc:
        fail(exc)


def web(
    store: Annotated[Path, typer.Option(help="Private team journal outside the project.")],
    root: ProjectRoot = Path("."),
    approve_plan: Annotated[
        str | None, typer.Option(help="Approve this exact tool download.")
    ] = None,
    profile: Annotated[str, typer.Option(help="Select web, react or next.")] = "web",
) -> None:
    """Preview or prepare the pinned offline web test tools."""
    from alveo.providers.runtimes.web_tools import provision

    try:
        emit(provision(root, store, approve_plan, profile))
    except ValueError as exc:
        fail(exc)
    except OSError:
        fail(ValueError("Check the private team journal and local Docker installation."))
