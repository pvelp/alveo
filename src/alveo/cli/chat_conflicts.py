"""One private merge and retest, with no change to the owner checkout."""

import sqlite3
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import ProjectRoot, emit, fail


def resolve(
    store: Annotated[Path, typer.Option(help="Private team journal on the checkout volume.")],
    task: Annotated[str, typer.Option(help="Task ID or request in a stale integration.")],
    root: ProjectRoot = Path("."),
    feature: Annotated[str | None, typer.Option(help="Exact Spec Kit feature path.")] = None,
    approve_plan: Annotated[
        str | None, typer.Option(help="Authorize this private merge and one offline retest.")
    ] = None,
) -> None:
    """Preview or retest an unambiguous merge. Independent review remains required."""
    from alveo.orchestration.chat_conflicts import resolve_conflict

    try:
        emit(resolve_conflict(root, store, task, approve_plan, feature=feature))
    except (OSError, sqlite3.Error):
        fail(ValueError("Check the registered project, private worktree and journal."))
    except ValueError as exc:
        fail(ValueError(str(exc) or "Check the selected inputs and original review evidence."))
