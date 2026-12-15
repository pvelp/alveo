"""One interactive approval for an exact, bounded set of Spec Kit messages."""

import sqlite3
import sys
import termios
from pathlib import Path
from typing import Annotated

import typer

from alveo.orchestration.batch_journal import BatchJournal
from alveo.orchestration.batch_selection import team
from alveo.orchestration.openbot_batch import Wave, task_key, terminal
from alveo.providers.runtimes.desktop import Desktop
from alveo.providers.specs.speckit import list_speckit_tasks
from alveo.security.secrets import validate_task_text


def _interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def _approve(prompt: str) -> None:
    if sys.stdin.isatty():
        termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)
    if not typer.confirm(prompt, default=False):
        typer.echo("Cancelled.")
        raise typer.Exit()


def _pairs(values: list[str]) -> dict[str, str]:
    pairs: dict[str, str] = {}
    for value in values:
        key, _, target = value.strip().partition("=")
        if not key or not target or key in pairs:
            raise ValueError
        pairs[key] = target
    return pairs


def _agents(
    journal: BatchJournal,
    assignments: dict[str, str],
    changes: dict[str, str],
) -> dict[str, tuple[str, str]]:
    bindings = journal.bindings()
    if not changes.keys() <= set(assignments.values()):
        raise ValueError
    needed = [role for role in assignments.values() if role not in bindings or role in changes]
    if needed:
        agents = Desktop().agents()
        if not agents:
            raise ValueError
        for number, agent in enumerate(agents, 1):
            typer.echo(f"{number}. {agent['name']} ({agent['id']})")
        for role in needed:
            if role in changes:
                chosen = next((a for a in agents if a["id"] == changes[role]), None)
                if chosen is None:
                    raise ValueError
            else:
                index = typer.prompt(f"Agent number for {role}", type=int)
                if not 1 <= index <= len(agents):
                    raise ValueError
                chosen = agents[index - 1]
            bindings[role] = (chosen["id"], chosen["name"])
    return bindings


def batch(
    feature: Annotated[str, typer.Option(help="Spec Kit feature directory, e.g. specs/001-site.")],
    store: Annotated[Path, typer.Option(help="Private journal outside the project.")],
    assign: Annotated[
        list[str] | None, typer.Option(help="Repeat TASK=role, or select interactively.")
    ] = None,
    bind: Annotated[
        list[str] | None, typer.Option(help="Repeat role=agent_id to update bindings.")
    ] = None,
    parallel: Annotated[
        int | None, typer.Option(min=1, help="Reduce the team's concurrency.")
    ] = None,
    max_calls: Annotated[
        int | None, typer.Option(min=1, help="Total initial and correction calls.")
    ] = None,
    max_tokens: Annotated[int | None, typer.Option(hidden=True)] = None,
    max_cost_micros: Annotated[int | None, typer.Option(hidden=True)] = None,
    check: bool = False,
    rework: bool = False,
    reconcile: bool = False,
) -> None:
    """Preview and send one wave to OpenBot, check proposals or request a correction."""
    if not _interactive():
        typer.echo("Run this command in an interactive terminal.", err=True)
        raise typer.Exit(2)
    if max_tokens is not None or max_cost_micros is not None:
        typer.echo("Desktop cannot enforce a token or price ceiling. No calls made.", err=True)
        raise typer.Exit(2)
    root = Path.cwd()
    try:
        if sum((check, rework, reconcile)) > 1 or (
            (check or rework or reconcile) and (bind or parallel or max_calls)
        ):
            raise ValueError
        roles, _ = team(root)
        if not assign:
            listing = list_speckit_tasks(root, feature)
            typer.echo("Available roles: " + ", ".join(roles))
            for task in [item for item in listing.tasks if not item.completed][:15]:
                validate_task_text(task.summary)
                typer.echo(f"{task.id} {'[P]' if task.parallel else ''} {task.summary}")
            assign = typer.prompt("Assignments (e.g. T001=backend,T002=qa)").split(",")
        assignments = _pairs(assign)
        if not set(assignments.values()) <= set(roles) or len(set(assignments.values())) != len(
            assignments
        ):
            raise ValueError
        journal = BatchJournal(root, store)
        original = journal.bindings()
        bindings = (
            original
            if check or rework or reconcile
            else _agents(journal, assignments, _pairs(bind or []))
        )
        if reconcile:
            if len(assignments) != 1:
                raise ValueError
            task_id, role = next(iter(assignments.items()))
            agent, name = bindings[role]
            key = task_key(feature, task_id)
            reservation = journal.record(key)
            if (
                reservation is not None
                and reservation.status == "pending"
                and not reservation.started
                and not reservation.delivery_id
            ):
                _approve(f"Withdraw unsent reservation for {task_id}")
                journal.withdraw(key, reservation.request)
                typer.echo("Unsent reservation withdrawn.")
                return
            entry = terminal(journal, key, agent)
            typer.echo(f"{task_id} ended for {name} ({agent}), delivery {entry.delivery_id}.")
            _approve("Discard this verified terminal result without using its contents")
            journal.finish(key, entry.request, None)
            typer.echo("Recorded as invalid. No automatic retry.")
            return
        wave = Wave(root, store, feature, assignments, bindings, max_calls, parallel)
        if not check:
            feedback = typer.prompt("Correction to send") if rework else None
            messages = wave.prepare(feedback)
            if rework:
                typer.echo("One correction against the original call limit.")
            else:
                typer.echo(
                    f"Up to {wave.parallel} agents. {wave.limit} calls including corrections."
                )
            for message in messages:
                job = message.job
                typer.echo(f"\n{job.task.task_id} — {job.task.role} → {job.name} ({job.agent})")
                typer.echo(message.text)
            typer.echo("\nUse isolated agents. Desktop controls their tools, accounts and charges.")
            _approve("Confirm these role bindings and send only the displayed messages")
            if journal.bindings() != original:
                raise ValueError
            wave.current()
            for role in assignments.values():
                if original.get(role) != bindings[role]:
                    journal.bind(role, *bindings[role])
            wave.execute(messages)
        success = True
        for job in wave.jobs:
            if wave.journal.record(job.key) is None:
                typer.echo(f"{job.task.task_id} — not sent")
                success = False
                continue
            status, text = wave.check(job, refresh=check)
            typer.echo(f"{job.task.task_id} → {job.name} ({job.agent}) — {status}")
            if text:
                typer.echo(text)
            else:
                success = False
        typer.echo("Proposals require human review. No files or task checkboxes changed.")
        if not success:
            typer.echo("Use --check for pending results or --rework for a reviewed correction.")
            raise typer.Exit(2)
    except (typer.Exit, typer.Abort):
        raise
    except (OSError, ValueError, KeyError, RuntimeError, sqlite3.Error, termios.error):
        typer.echo(
            "Batch stopped. Check task readiness, bindings, session and remaining calls. "
            "Use --check to inspect a previous dispatch before retrying.",
            err=True,
        )
        raise typer.Exit(2) from None
