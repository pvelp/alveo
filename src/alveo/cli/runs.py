"""Local workflow run planning and journal inspection commands."""

import json
import sqlite3
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import JsonOutput, ProjectRoot, emit, fail
from alveo.config.loader import _read_manifest, decode_document
from alveo.config.models import ConfigModel
from alveo.orchestration.packages import PackageError, PackageRequest, check_work_package
from alveo.orchestration.routing import RiskLevel
from alveo.orchestration.runs import (
    cancel_run,
    check_run,
    enqueue_run,
    plan_run,
    plan_work_package,
    show_run,
)
from alveo.orchestration.scheduler import WorkPackage

app = typer.Typer(no_args_is_help=True, help="Prepare and inspect local run plans.")
Feature = Annotated[str, typer.Option("--feature", help="Spec Kit feature directory.")]
Task = Annotated[str, typer.Option("--task", help="Canonical Spec Kit task ID.")]
Store = Annotated[Path, typer.Option("--store", help="Private owner-provisioned event directory.")]
RunId = Annotated[str, typer.Argument(help="Run ID from the enqueue receipt.")]
Risk = Annotated[RiskLevel, typer.Option("--risk", help="Reviewed work risk classification.")]


def _read_package_document[T: ConfigModel](path: Path, model: type[T]) -> T:
    try:
        value = decode_document(_read_manifest(path), as_json=True)
        return model.model_validate_json(json.dumps(value))
    except (OSError, ValueError, RecursionError):
        raise PackageError("Invalid, unreadable or unsupported work package JSON.") from None


@app.command("package")
def package_plan(
    request: Path,
    feature: Feature,
    task: Task,
    store: Store,
    root: ProjectRoot = Path("."),
    risk: Risk = "standard",
) -> None:
    """Freeze the current canonical task and declared inputs into a local package preview."""
    try:
        reviewed = _read_package_document(request, PackageRequest)
        result = plan_work_package(root, feature, task, store, reviewed, risk=risk)
    except (OSError, ValueError) as exc:
        fail(exc)
    emit(result.model_dump(mode="json"))


@app.command("check-package")
def package_check(package: Path, store: Store, root: ProjectRoot = Path(".")) -> None:
    """Re-read frozen package inputs within the explicitly selected project and journal."""
    try:
        reviewed = _read_package_document(package, WorkPackage)
        if reviewed.frozen_inputs is None or reviewed.frozen_inputs.root != str(
            root.resolve(strict=True)
        ):
            raise PackageError("The work package does not match the selected project root.")
        result = check_work_package(reviewed, store)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit(asdict(result))
    if result.status != "current":
        raise typer.Exit(2)


@app.command("plan")
def plan(
    feature: Feature,
    task: Task,
    store: Store,
    root: ProjectRoot = Path("."),
    json_output: JsonOutput = False,
    risk: Risk = "standard",
) -> None:
    """Preview a run plan against the current canonical artifacts."""
    try:
        result = plan_run(root, feature, task, store, risk=risk).to_dict()
    except (OSError, ValueError) as exc:
        fail(exc)
    if not json_output:
        typer.echo("Run plan")
    emit(result)


@app.command("enqueue")
def enqueue(
    feature: Feature,
    task: Task,
    store: Store,
    approve_plan: Annotated[str, typer.Option("--approve-plan", help="Reviewed run plan digest.")],
    root: ProjectRoot = Path("."),
    json_output: JsonOutput = False,
    risk: Risk = "standard",
) -> None:
    """Record a reviewed run plan as planned in the local journal."""
    try:
        result = enqueue_run(root, feature, task, store, approve_plan, risk=risk)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    if not json_output:
        typer.echo("Run plan recorded")
    emit(result)


@app.command("show")
def show(
    run_id: RunId,
    store: Store,
    root: ProjectRoot = Path("."),
    json_output: JsonOutput = False,
) -> None:
    """Read a planned run receipt from the current project's journal scope."""
    try:
        result = show_run(root, store, run_id)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    if not json_output:
        typer.echo("Stored run plan")
    emit(result)


@app.command("check")
def check(
    run_id: RunId,
    store: Store,
    root: ProjectRoot = Path("."),
    json_output: JsonOutput = False,
) -> None:
    """Check that the inputs of a stored run plan are current."""
    try:
        result = check_run(root, store, run_id)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    if not json_output:
        typer.echo("Run input check")
    emit(result)
    if result["freshness"] != "current":
        raise typer.Exit(2)


@app.command("cancel")
def cancel(
    run_id: RunId,
    store: Store,
    root: ProjectRoot = Path("."),
    json_output: JsonOutput = False,
) -> None:
    """Cancel a run that is still in the planning journal."""
    try:
        result = cancel_run(root, store, run_id)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    if not json_output:
        typer.echo("Stored run plan cancelled")
    emit(result)
