"""One chat-facing entry point for software setup and optional Skill installation."""

from pathlib import Path
from typing import Annotated, Any

import typer

from alveo.bootstrap.chat_skill import skill_connection
from alveo.bootstrap.connect import Team, project_connection
from alveo.bootstrap.recommendations import Focus
from alveo.cli._output import JsonOutput, ProjectRoot, emit, fail
from alveo.cli.runtimes import connection_diagnostics
from alveo.config.models import RuntimeId, SpecProviderId


def connect(
    root: ProjectRoot = Path("."),
    focus: Annotated[
        Focus, typer.Option(help="Match roles and Skills to the current goal.")
    ] = "general",
    team: Annotated[
        Team | None,
        typer.Option(help="Choose starter or solo. Defaults to the registered team or starter."),
    ] = None,
    runtime: Annotated[RuntimeId | None, typer.Option()] = None,
    provider: Annotated[SpecProviderId | None, typer.Option()] = None,
    skill_only: Annotated[
        bool, typer.Option("--skill-only", help="Only add the local Codex Skill.")
    ] = False,
    approve_plan: Annotated[
        str | None, typer.Option(help="Apply the reviewed top-level digest.")
    ] = None,
    binary: Annotated[
        Path | None, typer.Option("--codex-binary", envvar="ALVEO_CODEX_BINARY")
    ] = None,
    json_output: JsonOutput = False,
) -> None:
    """Preview project setup, compatible clients and suggested Skills from chat."""
    try:
        if skill_only:
            if team or runtime or provider or focus != "general":
                raise ValueError("Preview the Skill separately from project options.")
            result = skill_connection(root, approve_plan)
        else:
            diagnostics = connection_diagnostics(binary)
            result = project_connection(
                root,
                team=team,
                runtime=runtime,
                provider=provider,
                focus=focus,
                approval=approve_plan,
            )
            result["diagnostics"] = diagnostics
    except (ValueError, OSError) as exc:
        fail(exc)
    if json_output:
        emit(result)
    else:
        _show(result, approve_plan is not None)


def _show(result: dict[str, Any], applied: bool) -> None:
    if "content" in result:
        typer.echo(f"{result['operation']} {result['path']} in {ascii(result['root'])}")
        typer.echo(result["content"])
        pending = result["operation"] == "create"
    else:
        plan = result["preview"]
        advice = result["recommendations"]
        bot = result["diagnostics"]["openbot-desktop"]
        codex = result["diagnostics"].get("codex", {})
        pending = bool(plan["changes"])
        typer.echo(f"ALVEO · {result['project_id']} · {result['focus']} · {ascii(plan['root'])}")
        typer.echo(f"Workflow  {plan['lifecycle']} · specification provider {plan['provider']}")
        typer.echo(f"Team      {result['team_mode']} · runtime {result['runtime'] or 'unset'}")
        typer.echo(f"Roles     {', '.join(advice['roles']) or 'no starter roles suggested'}")
        typer.echo("Skills    " + ", ".join(item["id"] for item in advice["skills"]))
        count = bot["agent_count"]
        clients = f" · {count} recipients" if count is not None else ""
        typer.echo(f"OpenBot   {bot['session']}{clients}")
        cli = "compatible" if codex.get("supported") else "missing or incompatible"
        typer.echo(f"Codex CLI {cli} · UI and sign-in unchecked")
        typer.echo("Suggestions only. No Skills installed, access granted or work sent.")
        if pending and not applied:
            typer.echo("Proposed file  .alveo/project.json")
    if applied or not pending:
        typer.echo("Saved." if result["changed"] else "Already configured.")
    else:
        typer.echo("Review the full preview with --json before approving.")
        typer.echo(f"Approval digest  {result['digest']}")
