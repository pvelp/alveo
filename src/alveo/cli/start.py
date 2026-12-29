"""First-use instructions and reviewed chat startup."""

import json
import sys
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from alveo.bootstrap.agent import chat_skill
from alveo.bootstrap.recommendations import Focus
from alveo.cli._output import ProjectRoot, emit, fail
from alveo.config.loader import _json_mapping, _reject_json_constant


def _interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def start_command(
    idea: Annotated[str | None, typer.Argument(help="Describe the project in one line.")] = None,
    root: ProjectRoot = Path("."),
    store: Annotated[Path | None, typer.Option(help="Private journal outside the project.")] = None,
    guide: Annotated[bool, typer.Option("--guide", help="Print the packaged chat Skill.")] = False,
    chat: Annotated[
        bool, typer.Option("--chat", help="Preview a JSON goal or resume registered work.")
    ] = False,
    feature: Annotated[
        str | None, typer.Option(help="Selected Spec Kit feature for --chat on return.")
    ] = None,
    practice_role: Annotated[
        str | None, typer.Option("--practice", help="Read verified practices for a role.")
    ] = None,
    compare: Annotated[
        bool,
        typer.Option("--compare-practice", help="Compare inert guidance for a brief on stdin."),
    ] = False,
    focus: Annotated[Focus | None, typer.Option(help="Team focus or focus for --practice.")] = None,
    size: Annotated[int | None, typer.Option(help="Team size including the lead.")] = None,
    guided: Annotated[
        bool, typer.Option("--guided", help="Use Guided instead of Balanced.")
    ] = False,
    prepare: Annotated[
        bool, typer.Option("--prepare", help="Preview recommended test tools and downloads.")
    ] = False,
    approve_plan: Annotated[
        str | None, typer.Option(help="Apply the reviewed startup digest.")
    ] = None,
) -> None:
    """Start from an idea or use --guide in chat."""
    try:
        if compare and (practice_role is None or sys.stdin.isatty()):
            raise ValueError("Use --compare-practice with --practice ROLE and a brief on stdin.")
        options = size is not None or guided or prepare
        if feature is not None and not chat:
            raise ValueError("Use --feature only with --chat.")
        if chat and (guide or practice_role is not None or idea is not None or _interactive()):
            raise ValueError("Use --chat with a single JSON request on stdin.")
        if guide or practice_role is not None:
            if (
                (guide and (practice_role is not None or focus))
                or store
                or approve_plan is not None
                or idea is not None
                or options
            ):
                raise ValueError("Read the guide or practices separately from startup.")
            if practice_role is not None and compare:
                from alveo.bootstrap.start_team import compare_practice

                raw_brief = sys.stdin.buffer.read(4097)
                if len(raw_brief) > 4096:
                    raise ValueError("Provide a brief of at most 4096 bytes.")
                emit(compare_practice(focus or "general", practice_role, raw_brief.decode()))
            elif practice_role is not None:
                from alveo.bootstrap.start_team import practice

                emit(practice(focus or "general", practice_role))
            else:
                typer.echo(chat_skill().decode(), nl=False)
            return
        interactive = _interactive()
        if idea is not None or interactive:
            from alveo.cli.start_interactive import local_setup

            if approve_plan is not None:
                raise ValueError("Use --approve-plan only with a structured request on stdin.")
            if idea is None:
                idea = typer.prompt("What would you like to build?")
            local_setup(root, store, idea, focus, size, guided, prepare, interactive)
            return
        if sys.stdin.isatty() or focus or options:
            raise ValueError("Provide an idea or pass all startup options in the JSON on stdin.")
        try:
            raw = sys.stdin.buffer.read(262145)
            if len(raw) > 262144:
                raise ValueError
            payload = json.loads(
                raw.decode("utf-8"),
                object_pairs_hook=_json_mapping,
                parse_constant=_reject_json_constant,
            )
        except (ValueError, RecursionError):
            raise ValueError(
                "Provide one valid startup JSON object on stdin. See start --guide."
            ) from None
        if chat and isinstance(payload, dict) and set(payload) == {"work"}:
            from alveo.bootstrap.universal import workspace

            if store or feature or not isinstance(payload["work"], dict):
                raise ValueError("Use a work object and the original project folder.")
            emit(workspace(root, payload["work"], approve_plan))
            return
        from alveo.bootstrap.start import StartRequest, start

        try:
            request = StartRequest.model_validate(payload)
        except ValidationError:
            raise ValueError(
                "Provide one valid startup JSON object on stdin. See start --guide."
            ) from None
        emit(start(root, store, request, approve_plan, chat=chat, feature=feature))
    except ValidationError:
        fail(ValueError("Check the project configuration and startup options."))
    except (ValueError, OSError) as exc:
        fail(exc)
