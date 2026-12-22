"""GitHub task references, reviewed draft PRs and CI observations."""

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
    url: Annotated[list[str], typer.Option(help="Exact GitHub repository, issue or PR URL.")],
    root: ProjectRoot = Path("."),
    revision: Annotated[
        str | None, typer.Option(help="Connector-observed UTC updated_at, required to reserve.")
    ] = None,
    approve_plan: Annotated[
        str | None,
        typer.Option(help="Approve this link reservation or one reviewed --connect operation."),
    ] = None,
    receipt: Annotated[
        bool, typer.Option("--receipt", help="Record a verified comment URL and body from stdin.")
    ] = False,
    ci: Annotated[
        bool,
        typer.Option("--ci", help="Inspect a private PR check snapshot from stdin, read-only."),
    ] = False,
    repair: Annotated[
        bool, typer.Option("--repair", help="Prepare one Balanced fix for recorded failed CI.")
    ] = False,
    draft: Annotated[
        bool, typer.Option("--draft", help="Preview a draft PR offline for the scope on stdin.")
    ] = False,
    follow: Annotated[
        bool, typer.Option("--follow", help="Review one read of a reserved draft or CI.")
    ] = False,
    connect: Annotated[
        bool, typer.Option("--connect", help="Plan a gh operation. Requires approval to run.")
    ] = False,
    branch: Annotated[
        list[str] | None, typer.Option(help="Expected PR head branch for --ci or --draft.")
    ] = None,
    head: Annotated[
        list[str] | None, typer.Option(help="Expected full PR head SHA for --ci or --draft.")
    ] = None,
    required_check: Annotated[
        list[str] | None,
        typer.Option(
            "--required-check", help="Expected APP_ID:NAME for --ci or --draft. Repeat per check."
        ),
    ] = None,
) -> None:
    """Review a GitHub link, draft PR or CI. Offline unless --connect is approved."""
    from alveo.providers.backlog.github import link

    observed = None
    try:
        if len(url) != 1:
            raise ValueError("Select exactly one GitHub URL.")
        if connect and not (draft or follow):
            raise ValueError("Use --connect with --draft or --follow.")
        if draft or follow or ci or repair:
            if (
                sum((draft, follow, ci, repair)) != 1
                or receipt
                or revision is not None
                or (approve_plan is not None and not (connect or repair))
            ):
                raise ValueError(
                    "Keep --draft, --follow, --repair and --ci separate from other GitHub modes."
                )
            if not branch or not head or not required_check or sys.stdin.isatty():
                raise ValueError("Supply --branch, --head, --required-check and stdin.")
            if len(branch) != 1 or len(head) != 1:
                raise ValueError("Select exactly one PR branch and one head SHA.")
            if ci:
                from alveo.providers.backlog.github_ci import inspect_ci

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
            else:
                from alveo.providers.backlog.github_draft import draft as review_draft

                snapshot = _observation(65536 if repair else 8192)
                draft_input = snapshot.pop("draft", None) if repair else snapshot
                emit(
                    review_draft(
                        root,
                        store,
                        feature,
                        task,
                        url[0],
                        branch[0],
                        head[0],
                        required_check,
                        draft_input,
                        repair=snapshot if repair else None,
                        connect=connect,
                        follow=follow,
                        approval=approve_plan,
                    )
                )
            return
        if branch or head or required_check:
            raise ValueError("Branch, head and required checks need --ci or --draft.")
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
