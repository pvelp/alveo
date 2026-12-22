"""Owner-local learning experience collection commands."""

import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import ProjectRoot, emit, fail
from alveo.cli.evolution import app as evolution_app
from alveo.cli.learning_candidates import _binding, _Decisions
from alveo.cli.learning_candidates import app as candidate_app
from alveo.learning.chat_lessons import ChatLesson, discover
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


def _chat_setup(feed: ExperienceJournal, lesson: ChatLesson) -> dict[str, object]:
    """Deliberately incomplete. Never derive owner trust from project contents."""
    binding = _binding(feed).model_dump(mode="json")
    signer = {"actor": None, "key": None}
    return {
        "state": "needs-owner-configuration",
        "authorized": False,
        "templates": {
            "candidate-authority.json": {
                "schema_version": 1,
                "binding": binding,
                "prepare": dict.fromkeys(_Decisions.model_fields, "deny"),
                "source_rights": [
                    {
                        "source_sha256": lesson.source.source_sha256,
                        "license": None,
                        "attribution": None,
                    }
                ],
            },
            "promotion-authority.json": {
                "schema_version": 1,
                **binding,
                "kind": "skill",
                "review_mode": "operator",
                "artifact_id": lesson.skill_id,
                "version": "1.0.0",
                "baseline_sha256": None,
                **dict.fromkeys(("reviewer", "grader", "human", "release"), signer),
            },
            "adoption-owner.json": signer,
        },
    }


@app.command("chat-lessons")
def chat_lessons(
    store: Store,
    root: ProjectRoot = Path("."),
    after_sequence: Annotated[int, typer.Option(min=0)] = 0,
    limit: Annotated[int, typer.Option(min=1, max=100)] = 50,
    setup: Annotated[
        str | None, typer.Option(help="Print incomplete authority templates for a source SHA-256.")
    ] = None,
    draft: Annotated[str | None, typer.Option(help="Source SHA-256 from this page.")] = None,
    license: Annotated[str | None, typer.Option(help="Reviewed source license.")] = None,
    attribution: Annotated[str | None, typer.Option(help="Reviewed source attribution.")] = None,
) -> None:
    """Replay verified patch receipts or print one private draft. Never read host conversations."""
    try:
        feed = ExperienceJournal(root, store)
        lessons, cursor = discover(feed, after_sequence, limit)
        if setup is not None:
            selected = [item for item in lessons if item.source.source_sha256 == setup]
            if len(selected) != 1 or any(v is not None for v in (draft, license, attribution)):
                raise ValueError
            emit(_chat_setup(feed, selected[0]))
            return
        if draft is None and license is None and attribution is None:
            emit({"lessons": [item.summary() for item in lessons], "after_sequence": cursor})
            return
        selected = [item for item in lessons if item.source.source_sha256 == draft]
        if len(selected) != 1 or not license or not attribution:
            raise ValueError
        emit(selected[0].draft(license, attribution).model_dump(mode="json"))
    except (OSError, ValueError, TypeError, sqlite3.Error, RecursionError):
        fail(ValueError("Check learning consent, chat receipts, selected page and source rights."))


@app.command("practices")
def practices(
    profile: Annotated[str, typer.Option(help="Test profile of the planned assignment.")],
    store: Annotated[
        Path | None, typer.Option(help="Private journal. Defaults to the one from start.")
    ] = None,
    tasks: Annotated[int, typer.Option(min=1, max=32, help="Tasks in the planned group.")] = 1,
    root: ProjectRoot = Path("."),
    draft: Annotated[str | None, typer.Option(help="Source SHA-256 from this practice.")] = None,
    license: Annotated[str | None, typer.Option(help="Reviewed source license.")] = None,
    attribution: Annotated[str | None, typer.Option(help="Reviewed source attribution.")] = None,
) -> None:
    """Inspect recurring practices or print a private draft from one matching source."""
    from pydantic import TypeAdapter

    from alveo.bootstrap.discovery import _root_path
    from alveo.bootstrap.project import _lock_project
    from alveo.bootstrap.start_environment import default_store
    from alveo.learning.candidate import SourceRights
    from alveo.learning.chat_lessons import _history
    from alveo.learning.practice import practices as report
    from alveo.providers.runtimes.code_contract import ChatProfile

    try:
        rights = None
        if any(value is not None for value in (draft, license, attribution)):
            if not draft or not license or not attribution:
                raise ValueError
            rights = SourceRights(source_sha256=draft, license=license, attribution=attribution)
        selected = TypeAdapter(ChatProfile).validate_python(profile)
        feed = ExperienceJournal(root, store or default_store(_root_path(root)))
        with _lock_project(feed.root):
            log, board = _history(feed)
            result = report(log, board, selected, tasks, draft_rights=rights)
            feed._require_consent()
    except (OSError, ValueError, TypeError, sqlite3.Error, RecursionError):
        fail(ValueError("Check learning consent, profile, source rights and application evidence."))
    emit(result)
