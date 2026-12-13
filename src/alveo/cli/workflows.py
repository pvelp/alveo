"""Inspect workflow profiles, routing decisions, and declarative definitions."""

import json
import sqlite3
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import JsonOutput, ProjectRoot, emit, fail
from alveo.cli.team_decisions import decision, parse_bindings
from alveo.cli.workspace import (
    SelectedEmployee,
    SelectedWorkspace,
    SelectionStore,
    employee_selection,
)
from alveo.config import load_manifest
from alveo.orchestration.lifecycle import resolve_lifecycle
from alveo.orchestration.profile import software_lifecycle
from alveo.orchestration.routing import RouteRequest, WorkflowProfile, route_work

app = typer.Typer(no_args_is_help=True, help="Inspect and validate workflow definitions.")

app.command("decision")(decision)


@app.command("profile")
def profile(json_output: JsonOutput = False) -> None:
    """Show the pinned AI-DLC profile for software projects."""
    if not json_output:
        typer.echo("Default software workflow profile")
    inventory = software_lifecycle()
    inventory["stage_route"] = resolve_lifecycle("software", canonical_provider="none").to_dict()
    emit(inventory)


@app.command("bind")
def bind(
    feature: Annotated[
        str, typer.Option("--feature", help="Canonical Spec Kit feature directory.")
    ],
    task: Annotated[str, typer.Option("--task", help="Task ID from the selected feature.")],
    root: ProjectRoot = Path("."),
    depth: Annotated[WorkflowProfile, typer.Option("--depth")] = "standard",
    native_state: Annotated[
        str | None, typer.Option("--native-state", help="Project-relative native state snapshot.")
    ] = None,
) -> None:
    """Preview how AI-DLC stages refer to an existing Spec Kit feature and task."""
    from alveo.providers.specs.aidlc_bridge import bind_speckit_lifecycle, inspect_native_state

    try:
        binding = bind_speckit_lifecycle(root, feature, task, depth=depth)
        report = binding.to_dict()
        if native_state is not None:
            report["native_handoff"] = inspect_native_state(binding, native_state)
    except (OSError, ValueError) as exc:
        fail(exc)
    emit(report)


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
    workspace: SelectedWorkspace = None,
    employee: SelectedEmployee = None,
    workspace_store: SelectionStore = None,
    store: Annotated[
        Path | None, typer.Option("--store", help="Refresh from a private scheduler journal.")
    ] = None,
    bind: Annotated[
        list[str] | None,
        typer.Option("--bind", help="Bind STEP=PACKAGE to journal progress. Repeat per step."),
    ] = None,
    previous: Annotated[
        Path | None, typer.Option("--previous", help="Previous advice JSON or checkpoint.")
    ] = None,
) -> None:
    """Preview scoped worker recommendations and a sequential alternative."""
    from alveo.config.loader import _read_manifest, decode_document
    from alveo.orchestration.advisor import load_advisor_inputs, propose
    from alveo.orchestration.advisor_events import AdvisorCheckpoint, observe_advisor
    from alveo.orchestration.workflow import load_workflow

    try:
        selection = employee_selection(workspace, employee, workspace_store)
        graph, observations = load_workflow(workflow), load_advisor_inputs(inputs)
        if store is None:
            if bind or previous:
                raise ValueError("Select --store to use --bind or --previous.")
            result = propose(graph, observations, employee=selection).model_dump(mode="json")
        else:
            bindings = parse_bindings(bind)
            checkpoint = None
            if previous is not None:
                document = decode_document(_read_manifest(previous), as_json=True)
                if not isinstance(document, dict):
                    raise ValueError("Select the JSON from an earlier journal observation.")
                checkpoint = AdvisorCheckpoint.model_validate_json(
                    json.dumps(document.get("checkpoint", document))
                )
            result = observe_advisor(
                graph,
                observations,
                store,
                bindings=bindings,
                previous=checkpoint,
                employee=selection,
                request=observations.trigger == "request",
            ).model_dump(mode="json")
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    if not json_output:
        typer.echo("Workflow advisor preview")
    emit(result)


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


@app.command("observe-operation")
def observe_operation(
    store: Annotated[Path, typer.Option("--store")],
    authority_sha256: Annotated[str, typer.Option("--authority-sha256")],
    root: Annotated[Path, typer.Option("--root")] = Path("."),
    approve: str | None = None,
    wait_seconds: Annotated[int, typer.Option("--wait-seconds", min=0, max=300)] = 0,
) -> None:
    """Review or consume one pinned Operation completion and invoke Evolution."""
    from alveo.orchestration.operation import OperationListener

    try:
        listener = OperationListener(root, store)
        result = (
            listener.preview(authority_sha256)
            if approve is None
            else listener.consume(authority_sha256, approve, wait_seconds=wait_seconds)
        )
    except (OSError, ValueError, sqlite3.Error, KeyError, RecursionError):
        fail(ValueError("Verify the current Operation grant and independent work evidence."))
    emit(result)
    if result.get("status") == "waiting" or result.get("outcome") == "invalid-import":
        raise typer.Exit(1)
