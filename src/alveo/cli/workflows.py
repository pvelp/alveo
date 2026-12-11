"""Inspect workflow profiles, routing decisions, and declarative definitions."""

from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import JsonOutput, emit, fail
from alveo.config import load_manifest
from alveo.orchestration.lifecycle import resolve_lifecycle
from alveo.orchestration.profile import software_lifecycle
from alveo.orchestration.routing import RouteRequest, route_work

app = typer.Typer(no_args_is_help=True, help="Inspect and validate workflow definitions.")


@app.command("profile")
def profile(json_output: JsonOutput = False) -> None:
    """Show the pinned AI-DLC profile for software projects."""
    if not json_output:
        typer.echo("Default software workflow profile")
    inventory = software_lifecycle()
    inventory["stage_route"] = resolve_lifecycle("software", canonical_provider="none").to_dict()
    emit(inventory)


@app.command("route")
def route(
    work: Annotated[str, typer.Option("--work", help="Classified work kind.")],
    risk: Annotated[
        str, typer.Option("--risk", help="Risk classification: low, standard, or high.")
    ],
    config: Annotated[Path, typer.Option("--config", help="Project bootstrap manifest.")],
    prefer: Annotated[
        str | None, typer.Option("--prefer", help="Preferred workflow profile.")
    ] = None,
    json_output: JsonOutput = False,
) -> None:
    """Preview routing for the supplied work and risk classification."""
    try:
        manifest = load_manifest(config)
        decision = route_work(
            RouteRequest.model_validate(
                {
                    "mode": manifest.team.mode,
                    "work": work,
                    "risk": risk,
                    "preferred_profile": prefer,
                    "allow_direct": manifest.workflow.allow_direct,
                    "requires_independent_review": manifest.quality is not None,
                }
            )
        )
    except (OSError, ValueError) as exc:
        fail(exc)
    if not json_output:
        typer.echo("Workflow routing preview")
    emit(decision.to_dict())


@app.command("validate")
def validate(path: Path, json_output: JsonOutput = False) -> None:
    """Compile and validate a declarative JSON workflow."""
    from alveo.orchestration.workflow import load_workflow

    try:
        compiled = load_workflow(path)
    except (OSError, ValueError) as exc:
        fail(exc)
    if not json_output:
        typer.echo("Validated workflow")
    emit(compiled.to_dict())


@app.command("advise")
def advise(
    workflow: Path,
    inputs: Annotated[Path, typer.Option("--inputs", help="Reviewed advisor observation JSON.")],
    json_output: JsonOutput = False,
) -> None:
    """Preview scoped worker recommendations and a sequential alternative."""
    from alveo.orchestration.advisor import load_advisor_inputs, propose
    from alveo.orchestration.workflow import load_workflow

    try:
        proposal = propose(load_workflow(workflow), load_advisor_inputs(inputs))
    except (OSError, ValueError) as exc:
        fail(exc)
    if not json_output:
        typer.echo("Workflow advisor preview")
    emit(proposal.model_dump(mode="json"))


@app.command("template")
def template(name: str, json_output: JsonOutput = False) -> None:
    """Load a packaged workflow definition by name."""
    from alveo.orchestration.workflow import load_template

    try:
        compiled = load_template(name)
    except (OSError, ValueError) as exc:
        fail(exc)
    if not json_output:
        typer.echo("Workflow template")
    emit(compiled.to_dict())
