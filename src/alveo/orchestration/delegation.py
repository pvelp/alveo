"""One reviewed, text-only Codex host handoff. No subprocess or account access."""

import json
import os
from pathlib import Path
from typing import Literal

from pydantic import Field, JsonValue, TypeAdapter

from alveo.bootstrap.project import (
    _lock_project,
    _project_root,
    _publish_registration,
    _read_managed_file,
)
from alveo.bootstrap.workspace import _ancestor_ids
from alveo.config.loader import _json_mapping, _reject_json_constant
from alveo.config.models import ConfigModel, StableId
from alveo.orchestration.advisor import Digest, _paths_overlap
from alveo.orchestration.batch_selection import _policy, select
from alveo.orchestration.runs import _digest, _project, _receipt, plan_request_run
from alveo.orchestration.workspace_scope import _path
from alveo.security.secrets import validate_task_text
from alveo.storage import (
    _DATABASE_NAME,
    EventInput,
    LocalEventStore,
    ProjectScope,
    owner_storage_location,
)

_KIND = "codex.handoff"
MAX_INPUT = 32768


class _Part(ConfigModel):
    id: StableId
    scope: str = Field(min_length=1, max_length=256)
    brief: str = Field(min_length=1, max_length=2000)


class _Record(ConfigModel):
    digest: Digest
    parent: Digest
    role: StableId
    ids: list[StableId] = Field(min_length=2, max_length=64)
    state: Literal["reserved", "review", "blocked"]
    outcomes: dict[StableId, Literal["returned", "cancelled", "failed"]] | None = None


def _parts(data: object, slots: int) -> list[dict[str, str]]:
    if not isinstance(data, list) or not 2 <= len(data) <= slots:
        raise ValueError("Use independent parts within available capacity or work sequentially.")
    parts = TypeAdapter(list[_Part]).validate_python(data, strict=True)
    results: list[dict[str, str]] = []
    for part in parts:
        scope = _path(part.scope).as_posix()
        for value in (part.id, scope, part.brief):
            validate_task_text(value)
        if any(old["id"] == part.id or _paths_overlap(scope, old["scope"]) for old in results):
            raise ValueError("Use distinct subagent IDs and disjoint deliverables.")
        prompt = (
            "Return a text proposal and checks for the parent. Do not use tools, "
            "change files, send messages, delegate further or accept work. "
            f"Deliverable: {scope}. Task: {part.brief}"
        )
        results.append({"id": part.id, "scope": scope, "prompt": prompt})
    return results


def _decode(data: bytes) -> object:
    if len(data) > MAX_INPUT:
        raise ValueError("Group input is too large.")
    return json.loads(
        data.decode(), object_pairs_hook=_json_mapping, parse_constant=_reject_json_constant
    )


def _cancelled(journal: LocalEventStore | None, scope: ProjectScope, parent: str) -> bool:
    if journal is None:
        return False
    event = journal.get_event(scope, parent)
    return event is not None and _receipt(journal, event)["state"] == "cancelled"


def _continuity(directory: Path, stream: str, *, present: bool, publish: bool = False) -> None:
    # A missing database must not make a used journal appear unused after restart.
    name = f".handoff-{stream}"
    with _project_root(directory) as fd:
        if publish:
            _publish_registration(fd, stream.encode(), name=name)
            return
        marker, _ = _read_managed_file(fd, name, private=True)
        if marker is not None and (not present or marker != stream.encode()):
            raise ValueError("Missing handoff history. Reconcile the original host threads.")


def delegate(
    root: Path,
    store: Path,
    *,
    role: str | None = None,
    feature: str | None = None,
    task: str | None = None,
    request: str | None = None,
    data: bytes = b"",
    approval: str | None = None,
    finish: str | None = None,
    status: bool = False,
) -> dict[str, object]:
    """Serialize claims under the project lock. Only the chat host launches workers."""
    project = _project(root, provider=None)
    if project.kind != "software":
        raise ValueError("Delegation requires a software project.")
    location = owner_storage_location(store)
    directory, identity = location
    info = project.root.stat()
    if (info.st_dev, info.st_ino) in _ancestor_ids(directory) | {identity}:
        raise ValueError("Keep the private journal outside the project.")
    if (status or finish is not None) and (
        (status and finish is not None)
        or any(x is not None for x in (approval, role, task, feature, request))
    ):
        raise ValueError("Inspect or finish one handoff without assignment options.")
    stream = _digest([_KIND, project.scope.project_id])
    with _lock_project(project.root):
        journal = None
        previous = None
        head = 0
        if os.path.lexists(directory / _DATABASE_NAME):
            journal = LocalEventStore(directory, create=False, expected_location=location)
            head = journal.head_sequence(project.scope)
            previous = journal.latest_event(project.scope, kind=_KIND, correlation_id=stream)
        _continuity(directory, stream, present=previous is not None)
        prior = _Record.model_validate_json(previous.payload_json) if previous else None
        last = previous.event_id if previous else None
        if status:
            return prior.model_dump(mode="json") if prior else {"state": "idle"}
        active = prior is not None and prior.state == "reserved"
        result: dict[str, object]
        if finish is not None:
            if not active or not prior or finish != prior.digest:
                raise ValueError("No matching outstanding group.")
            outcomes = _decode(data)
            if not isinstance(outcomes, dict) or set(outcomes) != set(prior.ids):
                raise ValueError("Report all terminal outcomes. Resolve unknown workers first.")
            complete = all(value == "returned" for value in outcomes.values())
            cancelled = _cancelled(journal, project.scope, prior.parent)
            record = _Record.model_validate(
                {
                    **prior.model_dump(),
                    "outcomes": outcomes,
                    "state": "review" if complete and not cancelled else "blocked",
                }
            )
            result = {**record.model_dump(mode="json"), "accepted": False}
        else:
            if active:
                raise ValueError("Resolve the existing handoff first. Do not relaunch.")
            if not role or not (
                (request and feature is None and task is None)
                or (request is None and feature and task)
            ):
                raise ValueError("Choose one role and a single request or Spec Kit task.")
            policy = _policy(root, for_request=request is not None)
            if role not in policy.roles or project.registration_digest != policy.registration:
                raise ValueError("Select a role from the current registered team.")
            if policy.budget and policy.budget.model_dump(exclude_none=True):
                raise ValueError("The host cannot guarantee configured limits. Keep work local.")
            # Keep one slot for the coordinator and one for the accountable employee.
            parts = _parts(_decode(data), policy.parallel - 2)
            if request is not None:
                parent = plan_request_run(root, request, store).digest
            else:
                assert feature and task
                parent = select(root, feature, store, {task: role})[0].digest
            if _cancelled(journal, project.scope, parent):
                raise ValueError("The parent run was cancelled.")
            result = {
                "role": role,
                "parent": parent,
                "parts": parts,
                "host": "codex-ui",
                "granted_permissions": [],
                "launched": False,
            }
            digest = _digest([_KIND, last, result])
            if approval is None:
                return {**result, "digest": digest, "state": "preview"}
            if digest != approval:
                raise ValueError("The reviewed group changed. Preview again.")
            record = _Record(
                digest=digest,
                parent=parent,
                role=role,
                ids=[p["id"] for p in parts],
                state="reserved",
            )
            result.update(digest=digest, state="reserved")
        if _project(root, provider=None) != project or owner_storage_location(store) != location:
            raise ValueError("The project or journal changed.")
        payload: dict[str, JsonValue] = record.model_dump(mode="json")
        event = EventInput(
            event_id=_digest([stream, last, payload]),
            actor_id="local-cli",
            kind=_KIND,
            correlation_id=stream,
            causation_id=last,
            payload=payload,
        )
        LocalEventStore(directory, expected_location=location).append(
            project.scope, event, expected_sequence=head
        )
        _continuity(directory, stream, present=True, publish=True)
        return result
