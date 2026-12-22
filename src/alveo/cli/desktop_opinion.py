"""Review one applied chat integration through an isolated Desktop agent."""

import sqlite3
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import ProjectRoot, emit, fail


def second_opinion(
    store: Annotated[Path, typer.Option(help="Original private chat journal.")],
    task: Annotated[str, typer.Option(help="One task in the applied integration.")],
    agent: Annotated[str, typer.Option(help="Exact isolated OpenBot Desktop agent ID.")],
    root: ProjectRoot = Path("."),
    feature: Annotated[str | None, typer.Option(help="Exact Spec Kit feature path.")] = None,
    approve_plan: Annotated[str | None, typer.Option(help="Authorize this one message.")] = None,
    check: Annotated[bool, typer.Option(help="Poll the recorded delivery only.")] = False,
) -> None:
    """Preview a separate read-only review of the entire applied patch."""
    from alveo.orchestration.desktop_opinion import second_opinion as review

    try:
        emit(review(root, store, task, feature, agent, approve_plan, check))
    except (OSError, sqlite3.Error, RecursionError, ValueError):
        fail(
            ValueError(
                "Verify the application, recipient and original review receipt. "
                "Never resend an uncertain request."
            )
        )
