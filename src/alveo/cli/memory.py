"""Inspect local project decisions and constraints without sending them to any host."""

import sys
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import JsonOutput, ProjectRoot, emit, fail


def memory(
    root: ProjectRoot = Path("."),
    feature: Annotated[str | None, typer.Option(help="Select one Spec Kit feature.")] = None,
    task: Annotated[
        str | None, typer.Option(help="Limit requirements to this task's FR IDs.")
    ] = None,
    check: Annotated[
        bool, typer.Option("--check", help="Compare stdin JSON with the current revision.")
    ] = False,
    json_output: JsonOutput = False,
) -> None:
    """Inspect explicit decisions, constraints and evidence in the registered project.

    Use a Markdown bullet like '- Decision [storage]: SQLite' in the plan or ADR.
    For --check, pass the revision from --json, observed key/value pairs and covered
    FR IDs. Set complete to true only for exhaustive requirement coverage reports.
    """
    from alveo.orchestration.memory import project_memory
    from alveo.orchestration.memory_health import CHECK_LIMIT, Observations, assess

    try:
        observations = Observations.parse(sys.stdin.buffer.read(CHECK_LIMIT + 1)) if check else None
        report = project_memory(root, feature, task=task)
    except (ValueError, OSError, RecursionError):
        fail(ValueError("Verify project access, feature, task and any supplied check JSON."))
    if observations is not None:
        health = assess(report, observations)
        if json_output:
            emit(health)
            return
        typer.echo(f"Context health · {health['state']}")
        for item in health["signals"]:
            source = item["sources"][0]
            typer.echo(f"{item['key']} · {item['signal']} ({source['path']}:{source['line']})")
        if health["unknown"]:
            typer.echo("Unknown · " + ", ".join(health["unknown"]))
        typer.echo(health["next_action"])
        return
    if json_output:
        emit(report)
        return
    typer.echo(f"Project memory · {report['state']}")
    for key, fact in report["facts"].items():
        source = fact["sources"][0]
        typer.echo(f"{key} · {fact['value']} ({source['path']}:{source['line']})")
    for key in report["conflicts"]:
        locations = ", ".join(
            f"{ref['path']}:{ref['line']}" for ref in report["conflict_sources"][key]
        )
        typer.echo(f"Conflict · {key} ({locations})")
    typer.echo(report["next_action"])
