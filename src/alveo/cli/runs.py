"""Local workflow run planning and journal inspection commands."""

import json
import sqlite3
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import JsonOutput, ProjectRoot, emit, fail
from alveo.cli.batch import batch
from alveo.cli.workspace import (
    SelectedEmployee,
    SelectedWorkspace,
    SelectionStore,
    employee_selection,
)
from alveo.config.loader import _read_manifest, decode_document
from alveo.config.models import ConfigModel
from alveo.orchestration.packages import PackageError, PackageRequest, check_work_package
from alveo.orchestration.routing import RiskLevel
from alveo.orchestration.runs import (
    RunPlanningError,
    cancel_run,
    check_run,
    enqueue_request_run,
    enqueue_run,
    plan_request_run,
    plan_run,
    plan_work_package,
    show_run,
)
from alveo.orchestration.scheduler import WorkPackage

app = typer.Typer(no_args_is_help=True, help="Prepare and inspect local run plans.")
app.command(name="batch")(batch)
Feature = Annotated[str, typer.Option("--feature", help="Spec Kit feature directory.")]
Task = Annotated[str, typer.Option("--task", help="Canonical Spec Kit task ID.")]
Request = Annotated[str | None, typer.Option("--request", help="Local Markdown or text task file.")]
Store = Annotated[Path, typer.Option("--store", help="Private owner-provisioned event directory.")]
RunId = Annotated[str, typer.Argument(help="Run ID from the enqueue receipt.")]
Risk = Annotated[RiskLevel, typer.Option("--risk", help="Reviewed work risk classification.")]


def _validate_selector(feature: str | None, task: str | None, request: str | None) -> None:
    if request is not None and (feature is not None or task is not None):
        raise RunPlanningError("Choose either --request or --feature and --task.")
    if request is None and (feature is None or task is None):
        raise RunPlanningError("Choose either --request or --feature and --task.")


def _read_package_document[T: ConfigModel](path: Path, model: type[T]) -> T:
    try:
        value = decode_document(_read_manifest(path), as_json=True)
        return model.model_validate_json(json.dumps(value))
    except (OSError, ValueError, RecursionError):
        raise PackageError("Invalid, unreadable or unsupported work package JSON.") from None


@app.command("package", rich_help_panel="Work package tools")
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


@app.command("check-package", rich_help_panel="Work package tools")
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


@app.command("scope", rich_help_panel="Work package tools")
def package_scope(package: Path, store: Store, root: ProjectRoot = Path(".")) -> None:
    """Inspect an isolated task assignment and the current project gap check."""
    from alveo.orchestration.scoped_sdd import scope_report

    try:
        reviewed = _read_package_document(package, WorkPackage)
        if reviewed.frozen_inputs is None or reviewed.frozen_inputs.root != str(
            root.resolve(strict=True)
        ):
            raise PackageError("The work package does not match the selected project root.")
        report = scope_report(reviewed, store)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit(report)


@app.command("gaps", rich_help_panel="Work package tools")
def feature_gaps(
    feature: Feature,
    store: Store,
    revision: Annotated[
        str, typer.Option("--revision", help="Exact independently reviewed revision.")
    ],
    root: ProjectRoot = Path("."),
) -> None:
    """Check canonical task coverage and current independent comparison evidence."""
    from alveo.orchestration.scoped_sdd import feature_gap_report

    try:
        report = feature_gap_report(root, feature, revision, store)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit(report)
    if report["status"] != "covered":
        raise typer.Exit(1)


@app.command("plan")
def plan(
    store: Store,
    feature: Annotated[str | None, typer.Option(help="Spec Kit feature directory.")] = None,
    task: Annotated[str | None, typer.Option(help="Canonical Spec Kit task ID.")] = None,
    request: Request = None,
    workspace: SelectedWorkspace = None,
    employee: SelectedEmployee = None,
    workspace_store: SelectionStore = None,
    root: ProjectRoot = Path("."),
    json_output: JsonOutput = False,
    risk: Risk = "standard",
) -> None:
    """Preview a run for a local request or a Spec Kit task."""
    try:
        _validate_selector(feature, task, request)
        selection = employee_selection(workspace, employee, workspace_store)
        if selection and request is None:
            raise RunPlanningError("Direct employee selection requires --request.")
        if request is not None:
            result = plan_request_run(root, request, store, risk=risk, employee=selection).to_dict()
        else:
            assert feature is not None and task is not None
            result = plan_run(root, feature, task, store, risk=risk).to_dict()
    except (OSError, ValueError) as exc:
        fail(exc)
    if not json_output:
        typer.echo("Run plan")
    emit(result)


@app.command("enqueue")
def enqueue(
    store: Store,
    approve_plan: Annotated[str, typer.Option("--approve-plan", help="Reviewed run plan digest.")],
    feature: Annotated[str | None, typer.Option(help="Spec Kit feature directory.")] = None,
    task: Annotated[str | None, typer.Option(help="Canonical Spec Kit task ID.")] = None,
    request: Request = None,
    workspace: SelectedWorkspace = None,
    employee: SelectedEmployee = None,
    workspace_store: SelectionStore = None,
    root: ProjectRoot = Path("."),
    json_output: JsonOutput = False,
    risk: Risk = "standard",
) -> None:
    """Record a reviewed run plan as planned in the local journal."""
    try:
        _validate_selector(feature, task, request)
        selection = employee_selection(workspace, employee, workspace_store)
        if selection and request is None:
            raise RunPlanningError("Direct employee selection requires --request.")
        if request is not None:
            result = enqueue_request_run(
                root, request, store, approve_plan, risk=risk, employee=selection
            )
        else:
            assert feature is not None and task is not None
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
        result = show_run(root, store, run_id, provider=None)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    if not json_output:
        typer.echo("Stored run plan")
    emit(result)


@app.command("check")
def check(
    run_id: RunId,
    store: Store,
    workspace_store: SelectionStore = None,
    root: ProjectRoot = Path("."),
    json_output: JsonOutput = False,
) -> None:
    """Check that the inputs of a stored run plan are current."""
    try:
        result = check_run(root, store, run_id, provider=None, workspace_store=workspace_store)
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
        result = cancel_run(root, store, run_id, provider=None)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    if not json_output:
        typer.echo("Stored run plan cancelled")
    emit(result)


@app.command("prepare")
def prepare(
    run_id: RunId,
    store: Store,
    root: ProjectRoot = Path("."),
    workspace_store: SelectionStore = None,
    approve: Annotated[str | None, typer.Option(help="Confirm the preview token.")] = None,
    check: Annotated[str | None, typer.Option(help="Check a prepared file by SHA-256.")] = None,
    remove: Annotated[
        str | None, typer.Option(help="Retire and remove a reviewed file by SHA-256.")
    ] = None,
    json_output: JsonOutput = False,
) -> None:
    """Preview a private Markdown task for the owner of an assigned request."""
    from alveo.orchestration.task_files import prepare_task

    try:
        report = prepare_task(
            root, store, run_id, workspace_store, approve=approve, check=check, remove=remove
        )
    except (OSError, sqlite3.Error):
        fail(ValueError("Could not verify the private task file or journal."))
    except ValueError as exc:
        fail(exc)
    if not json_output and report["status"] == "preview":
        typer.echo(
            f"Review the preview. Repeat with --approve {report['approval']} to create the file."
        )
    emit(report)


@app.command("exchange", rich_help_panel="Work package tools")
def exchange_task(
    run_id: RunId,
    store: Store,
    outbox: Annotated[Path, typer.Option(help="Separate empty owner-private directory.")],
    root: ProjectRoot = Path("."),
    workspace_store: SelectionStore = None,
    inbox: Annotated[
        Path | None, typer.Option(help="Read a signed result from a separate private folder.")
    ] = None,
    authority_sha256: Annotated[
        str | None, typer.Option(help="Pin exchange-authority.json in the journal.")
    ] = None,
    approve: Annotated[str | None, typer.Option(help="Approve this exact packet.")] = None,
    approve_destination: Annotated[
        str | None, typer.Option(help="Confirm the recipient and audience.")
    ] = None,
    check: Annotated[str | None, typer.Option(help="Verify the issued exchange digest.")] = None,
    remove: Annotated[str | None, typer.Option(help="Retire the exact packet.")] = None,
    json_output: JsonOutput = False,
) -> None:
    """Stage an approved employee file for manual exchange without transferring it."""
    from alveo.providers.runtimes.exchange import exchange

    try:
        report = exchange(
            root,
            store,
            run_id,
            workspace_store,
            outbox,
            pin=authority_sha256,
            approve=approve,
            destination=approve_destination,
            check=check,
            remove=remove,
            inbox=inbox,
        )
    except (OSError, sqlite3.Error, RecursionError):
        fail(ValueError("Could not verify the private exchange files or journal."))
    except ValueError as exc:
        fail(exc)
    if not json_output and report["state"] == "proposed":
        typer.echo("Review the packet, audience and destination before approval.")
    emit(report)


@app.command("deliver", rich_help_panel="Work package tools")
def deliver_task(
    run_id: RunId,
    store: Store,
    outbox: Annotated[Path, typer.Option(help="Private outbox holding the issued exchange.")],
    packet: Annotated[str, typer.Option(help="SHA-256 of the approved portable exchange.")],
    authority_sha256: Annotated[str, typer.Option(help="Trusted exchange policy pin.")],
    root: ProjectRoot = Path("."),
    workspace_store: SelectionStore = None,
    approve: Annotated[
        str | None, typer.Option(help="Send once using this exact preview digest.")
    ] = None,
    stage: Annotated[str, typer.Option(help="Choose text, change, test or review.")] = "text",
    refresh: Annotated[
        bool, typer.Option("--refresh", help="Read the previously queued Desktop delivery.")
    ] = False,
    binary: Annotated[
        Path | None,
        typer.Option("--codex-binary", help="Pinned Codex executable."),
    ] = None,
    home: Annotated[
        Path | None,
        typer.Option(
            "--codex-home",
            help="Private disposable home with native login.",
        ),
    ] = None,
    boundary: Annotated[
        Path | None,
        typer.Option("--codex-boundary", help="Reviewed macOS worker profile."),
    ] = None,
    json_output: JsonOutput = False,
) -> None:
    """Preview a portable objective, approve one client delivery or inspect its receipt."""
    from alveo.providers.runtimes.delivery import Delivery
    from alveo.providers.runtimes.exchange import exchange

    try:
        report = exchange(
            root,
            store,
            run_id,
            workspace_store,
            outbox,
            pin=authority_sha256,
            check=packet,
            delivery=Delivery(approve, refresh, binary, home, boundary, stage),
        )
    except (OSError, sqlite3.Error, RecursionError):
        fail(
            ValueError("Could not verify the private delivery. Check its receipt before retrying.")
        )
    except ValueError as exc:
        fail(exc)
    if not json_output and report["state"] == "preview":
        if stage == "test":
            typer.echo("Review the patch and offline test profile before running untrusted code.")
        else:
            typer.echo("Review the recipient and inputs. Sending may use paid provider services.")
    emit(report)
    if report["state"] in ("failed", "cancelled", "interrupted", "uncertain"):
        raise typer.Exit(2)


@app.command("delegate")
def delegate_group(
    store: Store,
    root: ProjectRoot = Path("."),
    role: Annotated[str | None, typer.Option(help="Accountable registered team role.")] = None,
    feature: Annotated[str | None, typer.Option()] = None,
    task: Annotated[str | None, typer.Option()] = None,
    request: Request = None,
    approve_plan: Annotated[str | None, typer.Option(help="Reserve this exact group once.")] = None,
    status: bool = False,
    stop: Annotated[
        str | None, typer.Option(help="Request interruption of this peer group.")
    ] = None,
    finish: Annotated[
        str | None, typer.Option(help="Report terminal outcomes for this digest.")
    ] = None,
) -> None:
    """Preview a Codex host group from JSON on stdin. The CLI never launches agents."""
    import sys

    from alveo.orchestration.delegation import MAX_INPUT, delegate

    try:
        if not status and stop is None and sys.stdin.isatty():
            raise ValueError("Provide structured JSON on stdin from the project chat.")
        emit(
            delegate(
                root,
                store,
                role=role,
                feature=feature,
                task=task,
                request=request,
                data=b"" if status or stop is not None else sys.stdin.buffer.read(MAX_INPUT + 1),
                approval=approve_plan,
                finish=finish,
                stop=stop,
                status=status,
            )
        )
    except (ValueError, TypeError, OSError, sqlite3.Error, RecursionError) as exc:
        fail(
            ValueError("Cannot delegate. Check the current plan, scopes and group status.")
            if not isinstance(exc, ValueError) or type(exc) is not ValueError
            else exc
        )
