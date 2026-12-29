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


def _decode(raw: bytes) -> object:
    if len(raw) > _LIMIT:
        raise ValueError("The chat observation exceeds the input limit.")
    return json.loads(
        raw.decode(),
        object_pairs_hook=_json_mapping,
        parse_constant=_reject_json_constant,
    )


def _dispatch(root: Path, store: Path, body: object, approval: str | None) -> dict[str, object]:
    from alveo.orchestration.chat_protocol import COMMAND
    from alveo.orchestration.chat_session import stage
    from alveo.orchestration.project_chats import coordinate

    with stage("validate"):
        command = COMMAND.validate_python(body)
    with stage("coordinate"):
        return coordinate(root, store, command, approval)


def _serve(root: Path, store: Path) -> None:
    """One bounded frame in, one flushed receipt out. Abort on ambiguous input."""
    import re
    from time import perf_counter_ns

    from alveo.orchestration.chat_session import Session, request, stage

    session = Session()
    while raw := sys.stdin.buffer.readline(_LIMIT + 2):
        start = perf_counter_ns()
        if not raw.endswith(b"\n"):
            raise ValueError("Incomplete chat request. Restart from --status.")
        frame = _decode(raw[:-1])
        if not isinstance(frame, dict) or set(frame) - {
            "command",
            "cycle",
            "approve_plan",
            "timings",
        }:
            raise ValueError("Supply a chat session frame.")
        cycle = "cycle" in frame
        if cycle and ("command" in frame or "approve_plan" in frame or len(raw) - 1 > 65536):
            raise ValueError("Supply only a bounded continuation without approval.")
        command = frame.get("cycle" if cycle else "command")
        approval = frame.get("approve_plan")
        timed = frame.get("timings", False)
        if not isinstance(command, dict) or not isinstance(timed, bool):
            raise ValueError("Invalid chat session fields.")
        if "approve_plan" in frame and (
            not isinstance(approval, str)
            or not re.fullmatch("[0-9a-f]{64}", approval)
            or command.get("action") in ("observe", "status", "advance")
        ):
            raise ValueError("Use an approval only for the corresponding reviewed operation.")
        times = {"decode": perf_counter_ns() - start} if timed else None
        with request(session, times):
            if cycle:
                from alveo.orchestration.chat_cycle import Cycle, progress

                with stage("validate"):
                    continuation = Cycle.model_validate(command)
                with stage("coordinate"):
                    result = progress(root, store, continuation)
            else:
                result = _dispatch(root, store, command, approval)
        response: dict[str, object] = {"result": result}
        if times is not None:
            times["total"] = perf_counter_ns() - start
            response["timings_ns"] = times
        sys.stdout.buffer.write(
            json.dumps(response, sort_keys=True, separators=(",", ":")).encode() + b"\n"
        )
        sys.stdout.flush()


def chat(
    store: Annotated[
        Path | None, typer.Option(help="Private journal. Defaults to the one from start.")
    ] = None,
    root: ProjectRoot = Path("."),
    approve_plan: Annotated[
        str | None, typer.Option(help="Reserve the exact reviewed host plan once.")
    ] = None,
    session: Annotated[
        bool, typer.Option("--session", help="Keep a foreground JSON Lines pipe for this project.")
    ] = False,
    status: Annotated[
        bool, typer.Option("--status", help="Show bindings, outstanding calls and results.")
    ] = False,
) -> None:
    """Coordinate persistent Codex chats via the project Skill and JSON on stdin."""
    from alveo.bootstrap.discovery import _root_path
    from alveo.bootstrap.start_environment import default_store

    try:
        if store is None:
            store = default_store(_root_path(root))
            if not store.exists():
                raise ValueError("Run alveo start in this folder or supply the original --store.")
        if session:
            if status or approve_plan is not None or sys.stdin.isatty():
                raise ValueError("Use a pipe and supply status or approval per request.")
            _serve(root, store)
            return
        if not status and sys.stdin.isatty():
            raise ValueError("Use the ALVEO Skill or supply chat JSON on stdin.")
        body = {"action": "status"} if status else _decode(sys.stdin.buffer.read(_LIMIT + 1))
        emit(_dispatch(root, store, body, approve_plan))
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


def bridge(
    store: Annotated[Path | None, typer.Option(help="Original private project journal.")] = None,
    root: ProjectRoot = Path("."),
    approve_plan: Annotated[str | None, typer.Option(help="Confirm the exact preview.")] = None,
    status: Annotated[
        bool, typer.Option("--status", help="Read local employee bindings only.")
    ] = False,
) -> None:
    """Reuse OpenBot employees from Codex project chats via the ALVEO Skill."""
    from alveo.bootstrap.discovery import _root_path
    from alveo.bootstrap.start_environment import default_store
    from alveo.orchestration.portable_team import bridge as dispatch
    from alveo.orchestration.portable_team import inspect_team

    try:
        if store is None:
            store = default_store(_root_path(root))
        if not store.exists():
            raise ValueError("Locate the original project journal or complete ALVEO setup first.")
        if status:
            if approve_plan is not None:
                raise ValueError("Status is local and takes no approval.")
            emit(inspect_team(root, store))
        else:
            if sys.stdin.isatty():
                raise ValueError("Use the ALVEO Skill or supply bridge JSON on stdin.")
            emit(dispatch(root, store, _decode(sys.stdin.buffer.read(_LIMIT + 1)), approve_plan))
    except (ValidationError, UnicodeError, json.JSONDecodeError, RecursionError, TypeError):
        fail(
            ValueError("Invalid bridge JSON. Verify the operation and original host observations.")
        )
    except (OSError, sqlite3.Error):
        fail(ValueError("Check the original journal and Desktop. Reconcile before sending."))
    except ValueError as exc:
        fail(exc)
