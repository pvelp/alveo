"""Operate the deterministic offline finance profile."""

import json
import signal
import sqlite3
import sys
from dataclasses import asdict
from pathlib import Path
from time import monotonic, sleep
from typing import Annotated

import typer

from alveo.cli._output import JsonOutput, ProjectRoot, emit, fail
from alveo.config.loader import (
    _json_mapping,
    _read_manifest,
    _reject_json_constant,
    _validate_text,
)
from alveo.config.models import ConfigModel
from alveo.finance.csv import CsvTransferApproval, export_csv, import_csv, inspect_csv
from alveo.finance.ledger import (
    CorrectionRequest,
    LedgerError,
    Receipt,
    TransactionRequest,
    TransferApproval,
    TransferRequest,
)
from alveo.finance.reports import ForecastBatch
from alveo.finance.reports import monthly as monthly_report
from alveo.finance.scheduling import (
    FinanceSchedules,
    ForegroundLimits,
    ReportSchedule,
    load_finance_power,
)
from alveo.finance.standalone import (
    FinancePlanRequest,
    StandaloneFinance,
    execute_finance_plan,
    finance_target,
    open_finance,
    prepare_finance_plan,
)

app = typer.Typer(no_args_is_help=True, help="Record and report private standalone finances.")
schedule_app = typer.Typer(no_args_is_help=True, help="Manage and run local report schedules.")
app.add_typer(schedule_app, name="schedule")
Store = Annotated[Path, typer.Option("--store", help="Existing owner-private ledger directory.")]
RequestKey = Annotated[str, typer.Option("--idempotency-key", help="Stable local request key.")]
Revision = Annotated[int, typer.Option("--revision", min=0, help="Inspected schedule revision.")]


def _read_request[T: ConfigModel](path: Path, model: type[T]) -> T:
    try:
        text = _read_manifest(path).decode("utf-8-sig")
        record: object = json.loads(
            text, object_pairs_hook=_json_mapping, parse_constant=_reject_json_constant
        )
        _validate_text(record)
        return model.model_validate_json(text)
    except (OSError, ValueError, RecursionError):
        raise LedgerError(
            "The request must be a valid UTF-8 JSON file for this operation."
        ) from None


def _receipt_output(finance: StandaloneFinance, receipt: Receipt, json_output: bool) -> None:
    if not json_output:
        typer.echo("Local finance entry recorded")
    emit(
        {
            "agents": [finance.agent.model_dump(mode="json")],
            **_entry_receipt(receipt),
            "mode": "solo",
            "workflow": "direct",
        }
    )


def _entry_receipt(receipt: Receipt) -> dict[str, str | int]:
    return {
        "entry_id": receipt.entry_id,
        "sequence": receipt.sequence,
        "recorded_at": receipt.recorded_at.isoformat(),
    }


@app.command()
def record(
    request: Path,
    store: Store,
    idempotency_key: RequestKey,
    root: ProjectRoot = Path("."),
    json_output: JsonOutput = False,
) -> None:
    """Record an income or expense from a JSON file."""
    try:
        transaction = _read_request(request, TransactionRequest)
        finance = open_finance(root, store, operation="record", create=True)
        receipt = finance.ledger.record(transaction, idempotency_key)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    _receipt_output(finance, receipt, json_output)


@app.command()
def transfer(
    request: Path,
    store: Store,
    idempotency_key: RequestKey,
    root: ProjectRoot = Path("."),
    approve: Annotated[
        str | None, typer.Option("--approve", help="Digest of the exact reviewed ledger transfer.")
    ] = None,
    json_output: JsonOutput = False,
) -> None:
    """Preview or record a balanced transfer between local ledger accounts."""
    try:
        transaction = _read_request(request, TransferRequest)
        expected = TransferApproval.for_request(transaction)
        target = finance_target(root, store)
        digest = target.approval_digest("transfer", expected.request_digest)
        if approve is None:
            emit(
                {
                    "status": "preview",
                    "request": transaction.model_dump(mode="json"),
                    "digest": digest,
                }
            )
            return
        if approve != digest:
            raise LedgerError("Approval does not match the reviewed ledger transfer.")
        finance = target.open("transfer", create=True)
        receipt = finance.ledger.transfer(transaction, expected, idempotency_key)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    _receipt_output(finance, receipt, json_output)


@app.command()
def correct(
    request: Path,
    store: Store,
    idempotency_key: RequestKey,
    root: ProjectRoot = Path("."),
    json_output: JsonOutput = False,
) -> None:
    """Correct a ledger record while preserving its prior version."""
    try:
        transaction = _read_request(request, CorrectionRequest)
        finance = open_finance(root, store, operation="correct")
        receipt = finance.ledger.correct(transaction, idempotency_key)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    _receipt_output(finance, receipt, json_output)


@app.command()
def monthly(
    period: str,
    currency: str,
    store: Store,
    root: ProjectRoot = Path("."),
    forecast: Annotated[
        Path | None, typer.Option("--forecast", help="JSON file of explicit forecast entries.")
    ] = None,
    json_output: JsonOutput = False,
) -> None:
    """Report one month of local ledger activity in the requested currency."""
    try:
        finance = open_finance(root, store, operation="report")
        estimates = _read_request(forecast, ForecastBatch).forecasts if forecast is not None else ()
        report = monthly_report(finance.ledger, period, currency, forecasts=estimates)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    if not json_output:
        typer.echo("Monthly ledger report")
    emit(report.to_dict())


@app.command()
def reconcile(store: Store, root: ProjectRoot = Path("."), json_output: JsonOutput = False) -> None:
    """Report ledger balances separately for each account and currency."""
    try:
        finance = open_finance(root, store, operation="reconcile")
        entries = finance.ledger.reconcile()
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    if not json_output:
        typer.echo("Ledger reconciliation")
    emit({"balances": [asdict(entry) for entry in entries]})


@app.command("plan-execute")
def plan_execute(
    request: Path,
    store: Store,
    root: ProjectRoot = Path("."),
    approve: Annotated[
        str | None, typer.Option("--approve", help="Digest of the exact reviewed report plan.")
    ] = None,
    json_output: JsonOutput = False,
) -> None:
    """Preview or execute an approved, read-only batch of local finance reports."""
    try:
        specification = _read_request(request, FinancePlanRequest)
        plan = prepare_finance_plan(finance_target(root, store), specification)
        result = plan.to_dict() if approve is None else execute_finance_plan(plan, approve)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    if not json_output:
        typer.echo("Local finance report plan")
    emit(result)


@app.command("import-csv")
def csv_import(
    source: Path,
    store: Store,
    root: ProjectRoot = Path("."),
    approve: Annotated[
        str | None, typer.Option("--approve", help="Digest of the reviewed CSV import.")
    ] = None,
    json_output: JsonOutput = False,
) -> None:
    """Preview validated CSV rows or import an explicitly approved preview."""
    try:
        inspection = inspect_csv(_read_manifest(source))
        target = finance_target(root, store)
        digest = target.approval_digest("import-csv", inspection.digest)
        if approve is None:
            emit(
                {
                    "status": "invalid" if inspection.issues else "preview",
                    "digest": None if inspection.issues else digest,
                    "rows": [
                        {
                            "row": row.number,
                            "kind": (
                                "transfer"
                                if isinstance(row.request, TransferRequest)
                                else "transaction"
                            ),
                            **row.request.model_dump(mode="json"),
                        }
                        for row in inspection.rows
                    ],
                    "issues": [asdict(issue) for issue in inspection.issues],
                }
            )
            if inspection.issues:
                raise typer.Exit(2)
            return
        if inspection.issues or approve != digest:
            raise LedgerError("Approval does not match a valid reviewed CSV preview.")
        finance = target.open("import-csv", create=True)
        receipt = import_csv(
            finance.ledger, inspection, approval=CsvTransferApproval.for_inspection(inspection)
        )
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    if not json_output:
        typer.echo("Local CSV import receipt")
    emit(
        {
            "import_id": receipt.import_id,
            "entries": [_entry_receipt(entry) for entry in receipt.receipts],
            "conflicts": [asdict(issue) for issue in receipt.conflicts],
        }
    )


@app.command("export-csv")
def csv_export(store: Store, root: ProjectRoot = Path(".")) -> None:
    """Write a spreadsheet-safe CSV snapshot to stdout."""
    try:
        finance = open_finance(root, store, operation="export-csv")
        data = export_csv(finance.ledger.entries())
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    sys.stdout.buffer.write(data)


@schedule_app.command("set")
def schedule_set(
    request: Path,
    store: Store,
    revision: Revision,
    idempotency_key: RequestKey,
    root: ProjectRoot = Path("."),
) -> None:
    """Create a report schedule at revision zero or edit the inspected revision."""
    try:
        config = _read_request(request, ReportSchedule)
        service = FinanceSchedules(finance_target(root, store))
        state = service.configure(config, expected_revision=revision, request_id=idempotency_key)
        status = service.status(config.schedule.id)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit({"schedule": state.to_dict(), "scheduler_service": status})


@schedule_app.command("show")
def schedule_show(schedule_id: str, store: Store, root: ProjectRoot = Path(".")) -> None:
    """Inspect settings, revision and last processed date."""
    try:
        service = FinanceSchedules(finance_target(root, store))
        state = service.inspect(schedule_id)
        status = service.status(schedule_id)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit({"schedule": state.to_dict(), "scheduler_service": status})


@schedule_app.command("pause")
@schedule_app.command("resume")
def schedule_availability(
    ctx: typer.Context,
    schedule_id: str,
    store: Store,
    revision: Revision,
    idempotency_key: RequestKey,
    root: ProjectRoot = Path("."),
) -> None:
    """Change schedule availability at the inspected revision."""
    try:
        service = FinanceSchedules(finance_target(root, store))
        state = service.set_paused(
            schedule_id,
            paused=ctx.info_name == "pause",
            expected_revision=revision,
            request_id=idempotency_key,
        )
        status = service.status(schedule_id)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit({"schedule": state.to_dict(), "scheduler_service": status})


@schedule_app.command("tick")
def schedule_tick(
    schedule_id: str,
    store: Store,
    idempotency_key: RequestKey,
    root: ProjectRoot = Path("."),
) -> None:
    """Evaluate the schedule once and commit due reports in the local journal."""
    try:
        service = FinanceSchedules(finance_target(root, store))
        receipt = service.tick(schedule_id, request_id=idempotency_key)
        status = service.status(schedule_id)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit({"tick": receipt.to_dict(), "scheduler_service": status})


@schedule_app.command("power")
def schedule_power() -> None:
    """Inspect the packaged permissions requested by the local reporting Power."""
    try:
        power = load_finance_power()
    except (OSError, ValueError) as exc:
        fail(exc)
    emit({"power": power.model_dump(mode="json"), "activation": "review-required"})


@schedule_app.command("receipt")
def schedule_receipt(
    schedule_id: str, event_id: str, store: Store, root: ProjectRoot = Path(".")
) -> None:
    """Read a committed finance report receipt by its journal event ID."""
    try:
        service = FinanceSchedules(finance_target(root, store))
        receipt = service.receipt(schedule_id, event_id)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit({"tick": receipt.to_dict()})


class _SignalStop:
    def __init__(self) -> None:
        self.requested = False

    def handle(self, _signum: int, _frame: object) -> None:
        self.requested = True

    def is_set(self) -> bool:
        return self.requested

    def wait(self, timeout: float) -> None:
        deadline = monotonic() + timeout
        while not self.requested:
            remaining = deadline - monotonic()
            if remaining <= 0:
                return
            sleep(min(remaining, 0.25))


@schedule_app.command("run")
def schedule_run(
    schedule_id: str,
    store: Store,
    root: ProjectRoot = Path("."),
    poll_seconds: Annotated[int, typer.Option("--poll-seconds", min=1, max=60)] = 30,
    max_polls: Annotated[int, typer.Option("--max-polls", min=1, max=10_080)] = 2880,
    max_seconds: Annotated[int, typer.Option("--max-seconds", min=1, max=604_800)] = 86_400,
) -> None:
    """Poll a local schedule in the foreground until stopped or a bound is reached."""
    stop = _SignalStop()
    previous_int = signal.signal(signal.SIGINT, stop.handle)
    previous_term = signal.signal(signal.SIGTERM, stop.handle)
    try:
        service = FinanceSchedules(finance_target(root, store))
        limits = ForegroundLimits(
            poll_seconds=poll_seconds, max_polls=max_polls, max_seconds=max_seconds
        )
        result = service.run_foreground(
            schedule_id,
            limits,
            stop=stop,
            on_receipt=lambda receipt: typer.echo(
                json.dumps({"scheduler_service": "active", "tick": receipt.to_dict()})
            ),
        )
        status = service.status(schedule_id)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    finally:
        signal.signal(signal.SIGINT, previous_int)
        signal.signal(signal.SIGTERM, previous_term)
    typer.echo(json.dumps({"scheduler_service": status, "foreground": result.to_dict()}))
