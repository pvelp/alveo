"""Shared output and project-path options for CLI commands."""

import json
from pathlib import Path
from typing import Annotated, NoReturn

import typer

JsonOutput = Annotated[bool, typer.Option("--json", help="Write structured JSON to stdout.")]
ProjectRoot = Annotated[Path, typer.Option("--root", help="Path to the project root.")]


def emit(data: object) -> None:
    typer.echo(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2))


def fail(exc: Exception) -> NoReturn:
    typer.echo(str(exc), err=True)
    raise typer.Exit(2) from exc
