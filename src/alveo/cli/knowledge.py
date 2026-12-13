"""Inspect canonical knowledge and reconcile owner-local derived work."""

import json
import sqlite3
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Literal

import typer

from alveo.config.loader import (
    _json_mapping,
    _read_manifest,
    _reject_json_constant,
    _validate_text,
)
from alveo.config.models import ConfigModel
from alveo.knowledge.generate import DraftGenerator, DraftRequest
from alveo.knowledge.index import KnowledgeIndex
from alveo.knowledge.journal import DraftInput, KnowledgeJournal, ProposalInput
from alveo.knowledge.provenance import ProvenanceError
from alveo.knowledge.queries import View, open_owner_context
from alveo.quality.drift import DriftJournal
from alveo.storage import LocalEventStore

from ._output import ProjectRoot, emit, fail

app = typer.Typer(no_args_is_help=True, help="Query canonical sources and reconcile derived work.")
Store = Annotated[Path, typer.Option("--store", help="Owner-private local journal directory.")]
IndexStore = Annotated[
    Path, typer.Option("--store", help="Owner-private knowledge index directory.")
]


@app.command()
def query(
    view: View,
    root: ProjectRoot = Path("."),
    feature: Annotated[
        str | None, typer.Option("--feature", help="Canonical feature directory.")
    ] = None,
    match: Annotated[
        str | None, typer.Option("--match", help="Filter returned references.")
    ] = None,
    limit: Annotated[int, typer.Option("--limit", min=1, max=100)] = 50,
) -> None:
    """Read an exact canonical view within the registered project."""
    try:
        result = open_owner_context(root, feature, view=view).query(view, match=match, limit=limit)
    except (OSError, ValueError) as exc:
        fail(exc)
    emit(result)


@app.command("index")
def rebuild_index(
    store: IndexStore,
    root: ProjectRoot = Path("."),
    feature: Annotated[str | None, typer.Option("--feature")] = None,
) -> None:
    """Rebuild the selected canonical context's private search index."""
    try:
        result = KnowledgeIndex(root, store).rebuild(feature=feature)
    except (OSError, ValueError) as exc:
        fail(exc)
    emit(result)


@app.command()
def search(
    terms: str,
    store: IndexStore,
    root: ProjectRoot = Path("."),
    feature: Annotated[str | None, typer.Option("--feature")] = None,
    limit: Annotated[int, typer.Option("--limit", min=1, max=100)] = 50,
) -> None:
    """Find current, authorized canonical references using literal search terms."""
    try:
        result = KnowledgeIndex(root, store).search(terms, feature=feature, limit=limit)
    except (OSError, ValueError) as exc:
        fail(exc)
    emit(result)


def _load[T: ConfigModel](path: Path, model: type[T]) -> T:
    try:
        text = _read_manifest(path).decode("utf-8-sig")
        data: object = json.loads(
            text, object_pairs_hook=_json_mapping, parse_constant=_reject_json_constant
        )
        _validate_text(data)
        return model.model_validate(data)
    except (OSError, ValueError, RecursionError):
        raise ProvenanceError("The knowledge request must be valid versioned UTF-8 JSON.") from None


@app.command()
def generate(
    request: Path,
    output_dir: Annotated[
        str,
        typer.Option(
            "--output-dir", help="Owner-assigned draft directory relative to the project root."
        ),
    ],
    root: ProjectRoot = Path("."),
    store: Annotated[
        Path | None, typer.Option("--store", help="Owner-private journal required for application.")
    ] = None,
    approve: Annotated[
        str | None, typer.Option("--approve", help="Exact reviewed preview digest.")
    ] = None,
) -> None:
    """Preview an authorized draft or record its approved local application."""
    try:
        proposal = _load(request, DraftRequest)
        generator = DraftGenerator(root, output_dir)
        if approve is None:
            preview = generator.preview(proposal)
            emit(preview.to_dict())
            if preview.state == "blocked":
                raise typer.Exit(1)
            return
        if store is None:
            raise ProvenanceError("Select the private provenance journal to apply a draft.")
        result = generator.apply(proposal, store, approve)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit(result)


@app.command()
def record(request: Path, store: Store, root: ProjectRoot = Path(".")) -> None:
    """Record digest-bound derived draft provenance in the owner-local journal."""
    try:
        draft = _load(request, DraftInput)
        result = KnowledgeJournal(root, store, create=True).record(draft)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit(result)


@app.command()
def reconcile(
    store: Store,
    root: ProjectRoot = Path("."),
    check: Annotated[
        bool, typer.Option("--check", help="Exit 1 on stale work without writing.")
    ] = False,
) -> None:
    """Mark affected derived outputs stale and queue regeneration and review."""
    try:
        journal = KnowledgeJournal(root, store)
        result = journal.check() if check else journal.reconcile()
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit({"stale": result})
    if check and result:
        raise typer.Exit(1)


@app.command()
def drift(
    requirement: str,
    revision: str,
    store: Store,
    root: ProjectRoot = Path("."),
    include_drafts: Annotated[
        bool, typer.Option("--include-drafts", help="Include linked drafts from the same journal.")
    ] = False,
) -> None:
    """Check canonical drift for an exact requirement and release revision."""
    try:
        journal = DriftJournal(root, LocalEventStore(store, create=False))
        issue = journal.inspect(requirement, revision)
        report: dict[str, object] = {"schema_version": 1, "review": asdict(issue)}
        if include_drafts:
            report["stale"] = KnowledgeJournal(root, store).check_drift(
                journal, requirement, revision
            )
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit(report)
    if issue.severity == "blocking":
        raise typer.Exit(1)


@app.command()
def queue(store: Store, root: ProjectRoot = Path(".")) -> None:
    """Inspect persisted stale work in the current project."""
    try:
        journal = KnowledgeJournal(root, store)
        result = journal.queue()
        proposals = journal.proposals()
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit({"stale": result, "proposals": proposals})


@app.command()
def propose(request: Path, store: Store, root: ProjectRoot = Path(".")) -> None:
    """Queue a scoped change proposal for owner review."""
    try:
        proposal = _load(request, ProposalInput)
        result = KnowledgeJournal(root, store, create=True).propose(proposal)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit(result)


@app.command("dashboard")
def dashboard_command(
    workspace: str,
    project: Annotated[str, typer.Option("--project")],
    vault: Annotated[str, typer.Option("--vault")],
    store: Annotated[Path, typer.Option("--store", help="Private Workspace store.")],
    audience: Literal["internal", "shared"] = "internal",
    repository: str | None = None,
    feature: str | None = None,
    blockers: str | None = None,
    decisions: str | None = None,
    previous: str | None = None,
    approve: str | None = None,
) -> None:
    """Preview or publish a versioned Markdown dashboard in a registered vault."""
    from alveo.knowledge.dashboard import dashboard

    try:
        result = dashboard(
            store,
            workspace,
            project,
            vault,
            audience=audience,
            repository=repository,
            feature=feature,
            blockers=blockers,
            decisions=decisions,
            previous=previous,
            approve=approve,
        )
    except (OSError, ValueError) as exc:
        fail(exc)
    emit(result)


@app.command("context")
def context_command(
    request: Path,
    store: Annotated[Path, typer.Option("--store", help="Private Workspace store.")],
    reviewed: Annotated[
        str | None, typer.Option(help="Preview digest for this exact source selection.")
    ] = None,
    include_text: Annotated[
        bool, typer.Option("--include-text", help="Return the selected private excerpts.")
    ] = False,
    source: Annotated[
        str | None, typer.Option(help="Return a single authorized source by ID.")
    ] = None,
    report: Annotated[
        Path | None, typer.Option(help="Owner-supplied usage for this exact context.")
    ] = None,
) -> None:
    """Preview a task context or inspect its local usage after owner review."""
    from alveo.knowledge.usage import owner_context

    try:
        result = owner_context(
            request,
            store,
            reviewed=reviewed,
            include_text=include_text,
            source=source,
            report=report,
        )
    except (ValueError, OSError, sqlite3.Error, RecursionError) as exc:
        fail(exc)
    emit(result)
