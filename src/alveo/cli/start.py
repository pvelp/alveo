"""First-use instructions and reviewed chat startup."""

import json
import sys
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from alveo.bootstrap.agent import chat_skill
from alveo.bootstrap.recommendations import Focus
from alveo.bootstrap.start import StartRequest, start
from alveo.bootstrap.start_team import practice
from alveo.cli._output import ProjectRoot, emit, fail
from alveo.config.loader import _json_mapping, _reject_json_constant


def start_command(
    root: ProjectRoot = Path("."),
    store: Annotated[Path | None, typer.Option(help="Private journal outside the project.")] = None,
    guide: Annotated[bool, typer.Option("--guide", help="Print the packaged chat Skill.")] = False,
    practice_role: Annotated[
        str | None, typer.Option("--practice", help="Read verified practices for a role.")
    ] = None,
    focus: Annotated[Focus | None, typer.Option(help="Focus for --practice.")] = None,
    approve_plan: Annotated[
        str | None, typer.Option(help="Apply the reviewed startup digest.")
    ] = None,
) -> None:
    """Start from chat with --guide or a JSON request on stdin."""
    try:
        if guide or practice_role is not None:
            if (
                (guide and (practice_role is not None or focus))
                or store
                or approve_plan is not None
            ):
                raise ValueError("Read the guide or practices separately from startup.")
            if practice_role is not None:
                emit(practice(focus or "general", practice_role))
            else:
                typer.echo(chat_skill().decode(), nl=False)
            return
        if focus:
            raise ValueError("Pass focus in the startup JSON.")
        if sys.stdin.isatty() and approve_plan is None:
            typer.echo(chat_skill().decode(), nl=False)
            return
        try:
            raw = sys.stdin.buffer.read(262145)
            if len(raw) > 262144:
                raise ValueError
            request = StartRequest.model_validate(
                json.loads(
                    raw.decode("utf-8"),
                    object_pairs_hook=_json_mapping,
                    parse_constant=_reject_json_constant,
                )
            )
        except (ValueError, RecursionError):
            raise ValueError(
                "Provide one valid startup JSON object on stdin. See start --guide."
            ) from None
        emit(start(root, store, request, approve_plan))
    except ValidationError:
        fail(ValueError("Check the project configuration and startup options."))
    except (ValueError, OSError) as exc:
        fail(exc)
