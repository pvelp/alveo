"""Owner-local learning experience collection commands."""

import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import ProjectRoot, emit, fail
from alveo.cli.evolution import app as evolution_app
from alveo.cli.learning_candidates import app as candidate_app
from alveo.learning.experience import ExperienceJournal

app = typer.Typer(no_args_is_help=True, help="Record and inspect private task experience.")
app.add_typer(candidate_app, name="candidate")
app.add_typer(evolution_app, name="evolution")
Store = Annotated[Path, typer.Option("--store", help="Private project journal directory.")]
RequestId = Annotated[str, typer.Option("--request-id", help="Stable receipt key for retries.")]
AsOf = Annotated[str | None, typer.Option("--as-of", help="Explicit timezone-aware ISO clock.")]


def _clock(as_of: str | None) -> datetime:
    return datetime.fromisoformat(as_of) if as_of is not None else datetime.now(UTC)


@app.command()
def capture(event_id: str, store: Store, root: ProjectRoot = Path(".")) -> None:
    """Capture a durable task outcome and record whether it was independently reviewed."""
    try:
        record = ExperienceJournal(root, store).capture(event_id)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit(record.model_dump(mode="json"))


@app.command()
def records(
    store: Store,
    root: ProjectRoot = Path("."),
    after_sequence: Annotated[int, typer.Option(min=0)] = 0,
    limit: Annotated[int, typer.Option(min=1, max=200)] = 100,
) -> None:
    """Read one bounded page of owner-private project experience."""
    try:
        page, cursor = ExperienceJournal(root, store).read_page(
            after_sequence=after_sequence, limit=limit
        )
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit({"records": [item.model_dump(mode="json") for item in page], "after_sequence": cursor})


@app.command()
def observe(
    event_id: str,
    store: Store,
    kind: Annotated[
        str, typer.Option(help="Select test-outcome, reviewer-feedback, or retrospective.")
    ],
    label: Annotated[
        str,
        typer.Option(
            help=(
                "Test: passed, failed, blocked, not-run. "
                "Review: clear, follow-up, uncertain. "
                "Retrospective: worked, needs-improvement, uncertain."
            )
        ),
    ],
    root: ProjectRoot = Path("."),
) -> None:
    """Record a private structured hypothesis linked to a durable task outcome."""
    try:
        record = ExperienceJournal(root, store).observe(event_id, kind=kind, label=label)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit(record.model_dump(mode="json"))


@app.command()
def observations(
    store: Store,
    root: ProjectRoot = Path("."),
    after_sequence: Annotated[int, typer.Option(min=0)] = 0,
    limit: Annotated[int, typer.Option(min=1, max=200)] = 100,
) -> None:
    """Read one bounded page of private structured observations."""
    try:
        page, cursor = ExperienceJournal(root, store).read_observations(
            after_sequence=after_sequence, limit=limit
        )
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit(
        {"observations": [item.model_dump(mode="json") for item in page], "after_sequence": cursor}
    )


@app.command()
def sources(
    store: Store,
    root: ProjectRoot = Path("."),
    after_sequence: Annotated[int, typer.Option(min=0)] = 0,
    limit: Annotated[int, typer.Option(min=1, max=200)] = 64,
) -> None:
    """Find durable task event IDs eligible for private experience capture."""
    try:
        page, cursor = ExperienceJournal(root, store).sources(
            after_sequence=after_sequence, limit=limit
        )
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit({"sources": [item.to_dict() for item in page], "after_sequence": cursor})


@app.command("schedule")
def schedule(
    store: Store,
    request_id: RequestId,
    time_zone: Annotated[str, typer.Option("--time-zone")],
    local_time: Annotated[str, typer.Option("--local-time", help="Wall time in HH:MM format.")],
    start_date: Annotated[str, typer.Option("--start-date", help="First eligible local date.")],
    root: ProjectRoot = Path("."),
    as_of: AsOf = None,
) -> None:
    """Register a daily capture policy for explicitly invoked local ticks."""
    try:
        day, now = date.fromisoformat(start_date), _clock(as_of)
        state = ExperienceJournal(root, store, create=True).register_schedule(
            time_zone=time_zone,
            local_time=local_time,
            start_date=day,
            request_id=request_id,
            now=now,
        )
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit(state.to_dict())


@app.command()
def tick(
    store: Store, request_id: RequestId, root: ProjectRoot = Path("."), as_of: AsOf = None
) -> None:
    """Capture a bounded page when the registered daily collection policy is due."""
    try:
        receipt = ExperienceJournal(root, store).tick(
            request_id=request_id, now=_clock(as_of) if as_of is not None else None
        )
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit(receipt.to_dict())
