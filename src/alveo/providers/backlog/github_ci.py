"""Read-only coordinator advice from one untrusted PR and check snapshot."""

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from alveo.orchestration.chat_events import chat_history
from alveo.providers.backlog.github import _TARGET
from alveo.providers.specs.speckit import read_speckit_task_snapshot

_CHECK_LIMIT = 64


class _Check(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    repository: str
    head: str
    app_id: int = Field(gt=0)
    name: str
    status: Literal["queued", "in_progress", "pending", "waiting", "requested", "completed"]
    conclusion: (
        Literal[
            "success", "failure", "timed_out", "cancelled", "skipped", "neutral", "action_required"
        ]
        | None
    )


class _Observation(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    version: int = Field(ge=1, le=1)
    url: str
    state: Literal["open"]
    repository: str
    branch: str
    head: str
    observed_at: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")
    checks: list[_Check] = Field(max_length=_CHECK_LIMIT)


def _validate_required(required: list[str]) -> None:
    if not 1 <= len(required) <= _CHECK_LIMIT or len(set(required)) != len(required):
        raise ValueError("Select 1 to 64 distinct required checks.")
    for key in required:
        app, _, name = key.partition(":")
        if (
            not re.fullmatch(r"[1-9][0-9]{0,18}", app)
            or not 1 <= len(name) <= 128
            or name.strip() != name
            or not name.isprintable()
        ):
            raise ValueError("Specify each required check as APP_ID:NAME.")


def _outcomes(snapshot: _Observation, required: list[str]) -> list[str]:
    _validate_required(required)
    results = {}
    for check in snapshot.checks:
        if check.repository != snapshot.repository or check.head != snapshot.head:
            raise ValueError("Refresh checks for the selected repository and exact PR head.")
        key = f"{check.app_id}:{check.name}"
        if key in results or key not in required:
            raise ValueError("Supply exactly one observation per required app and check name.")
        if (check.status == "completed") != (check.conclusion is not None):
            raise ValueError("Refresh the conflicting check status and conclusion.")
        results[key] = check.conclusion or "pending"
    if len(results) != len(required):
        raise ValueError("Refresh the snapshot to include all required checks.")
    return [results[key] for key in required]


def _validate_ref(branch: str, head: str) -> None:
    if (
        not re.fullmatch(r"[a-f0-9]{40}", head)
        or head == "0" * 40
        or not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_./-]{0,254}", branch)
        or ".." in branch
        or any(
            not part or part.startswith(".") or part.endswith((".", ".lock"))
            for part in branch.split("/")
        )
    ):
        raise ValueError("Select a simple head branch and full lowercase PR commit SHA.")


def inspect_ci(
    root: Path,
    store: Path,
    feature: str,
    task: str,
    url: str,
    branch: str,
    head: str,
    required: list[str],
    payload: object,
) -> dict[str, object]:
    """Compare observations against operator-selected pins, never against a log or PR body."""
    target = _TARGET.fullmatch(url)
    if not target or target["kind"] != "pull":
        raise ValueError("Select an exact GitHub pull request URL.")
    _validate_ref(branch, head)
    snapshot = _Observation.model_validate(payload)
    if (
        snapshot.url != url
        or snapshot.repository != target["repo"]
        or snapshot.branch != branch
        or snapshot.head != head
    ):
        raise ValueError("Recheck the PR, head repository, branch and expected commit.")
    outcomes = _outcomes(snapshot, required)
    with chat_history(root, store) as log:
        if log.project.provider != "spec-kit":
            raise ValueError("Select a registered Spec Kit project.")
        source = read_speckit_task_snapshot(log.project.root, feature, task)
        if source.context.feature != feature or source.task.completed:
            raise ValueError("Select an open task in its canonical feature directory.")
    try:
        observed_at = datetime.fromisoformat(snapshot.observed_at)
    except ValueError:
        raise ValueError("Check the UTC observation time.") from None
    if not timedelta() <= datetime.now(UTC) - observed_at <= timedelta(minutes=5):
        raise ValueError("Refresh the PR and checks together. Use a current UTC observation time.")

    return _advice(outcomes)


def _advice(outcomes: list[str]) -> dict[str, object]:
    if {"failure", "timed_out"}.intersection(outcomes):
        state = "investigate"
        action = "Verify failures on this head independently before proposing a scoped repair."
    elif set(outcomes) - {"success", "pending"}:
        state = "blocked"
        action = "Resolve inconclusive checks with the owner and refresh this head."
    elif "pending" in outcomes:
        state = "wait"
        action = "Wait for the remaining checks and refresh the full snapshot."
    else:
        state = "review"
        action = "Recheck the head and request independent verification before acceptance."
    return {"advisory": True, "state": state, "checks": outcomes, "next": action}
