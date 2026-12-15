"""Owner-reviewed task references prepared for a trusted chat connector."""

import json
import sqlite3
import sys
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import ProjectRoot, emit, fail
from alveo.config.loader import _json_mapping, _reject_json_constant


def github(
    store: Annotated[Path, typer.Option(help="Original private project journal.")],
    feature: Annotated[str, typer.Option(help="Relative Spec Kit feature directory.")],
    task: Annotated[str, typer.Option(help="Canonical task ID, e.g. T001.")],
    url: Annotated[str, typer.Option(help="Exact GitHub issue or pull request URL.")],
    root: ProjectRoot = Path("."),
    revision: Annotated[
        str | None, typer.Option(help="Connector-observed UTC updated_at, required to reserve.")
    ] = None,
    approve_plan: Annotated[
        str | None, typer.Option(help="Reserve this exact link comment once for the host.")
    ] = None,
    receipt: Annotated[
        bool, typer.Option("--receipt", help="Record a verified comment URL and body from stdin.")
    ] = False,
) -> None:
    """Preview a GitHub task link or inspect a prior claim. No network access."""
    from alveo.providers.backlog.github import link

    observed = None
    try:
        if receipt:
            if approve_plan or sys.stdin.isatty():
                raise ValueError("Supply verified receipt JSON separately from approval.")
            raw = sys.stdin.buffer.read(8193)
            if len(raw) > 8192:
                raise ValueError("The GitHub observation exceeds the input limit.")
            observed = json.loads(
                raw.decode(), object_pairs_hook=_json_mapping, parse_constant=_reject_json_constant
            )
            if not isinstance(observed, dict):
                raise ValueError("Expected a comment URL and body on stdin.")
        emit(link(root, store, feature, task, url, revision, approve_plan, observed))
    except (RecursionError, UnicodeError, json.JSONDecodeError):
        fail(ValueError("Check the verified GitHub comment JSON."))
    except (OSError, sqlite3.Error):
        fail(ValueError("Check the project and its original private journal."))
    except ValueError as exc:
        fail(exc)
