"""Offline task references and read-only GitHub CI observations."""

import json
import sqlite3
import sys
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from alveo.cli._output import ProjectRoot, emit, fail
from alveo.config.loader import _json_mapping, _reject_json_constant


def _observation(limit: int) -> dict[str, object]:
    raw = sys.stdin.buffer.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("The GitHub observation exceeds the input limit.")
    observed = json.loads(
        raw.decode(), object_pairs_hook=_json_mapping, parse_constant=_reject_json_constant
    )
    if not isinstance(observed, dict):
        raise ValueError("Supply one GitHub observation object on stdin.")
    return observed


def github(
    store: Annotated[Path, typer.Option(help="Original private project journal.")],
    feature: Annotated[str, typer.Option(help="Relative Spec Kit feature directory.")],
    task: Annotated[str, typer.Option(help="Canonical task ID, e.g. T001.")],
    url: Annotated[list[str], typer.Option(help="Exact GitHub issue or pull request URL.")],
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
    ci: Annotated[
        bool,
        typer.Option("--ci", help="Inspect a private PR check snapshot from stdin, read-only."),
    ] = False,
    branch: Annotated[
        list[str] | None, typer.Option(help="Expected PR head branch for --ci.")
    ] = None,
    head: Annotated[
        list[str] | None, typer.Option(help="Expected full PR head SHA for --ci.")
    ] = None,
    required_check: Annotated[
        list[str] | None,
        typer.Option("--required-check", help="Expected APP_ID:NAME for --ci. Repeat per check."),
    ] = None,
) -> None:
    """Review a GitHub link or inspect CI for a task. No network access."""
    from alveo.providers.backlog.github import link

    observed = None
    try:
        if len(url) != 1:
            raise ValueError("Select exactly one GitHub URL.")
        if ci:
            from alveo.providers.backlog.github_ci import inspect_ci

            if receipt or approve_plan is not None or revision is not None:
                raise ValueError("Keep --ci separate from link approval, revision and receipt.")
            if not branch or not head or not required_check or sys.stdin.isatty():
                raise ValueError("Use --ci with --branch, --head, --required-check and stdin.")
            if len(branch) != 1 or len(head) != 1:
                raise ValueError("Select exactly one PR branch and one head SHA.")
            emit(
                inspect_ci(
                    root,
                    store,
                    feature,
                    task,
                    url[0],
                    branch[0],
                    head[0],
                    required_check,
                    _observation(65536),
                )
            )
            return
        if branch or head or required_check:
            raise ValueError("Branch, head and required checks need --ci.")
        if receipt:
            if approve_plan is not None or sys.stdin.isatty():
                raise ValueError("Supply verified receipt JSON separately from approval.")
            observed = _observation(8192)
        emit(link(root, store, feature, task, url[0], revision, approve_plan, observed))
    except (RecursionError, UnicodeError, json.JSONDecodeError, ValidationError):
        fail(ValueError("Check the GitHub observation JSON."))
    except (OSError, sqlite3.Error):
        fail(ValueError("Check the project and its original private journal."))
    except ValueError as exc:
        fail(exc)
