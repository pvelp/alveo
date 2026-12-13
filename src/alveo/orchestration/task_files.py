"""Issue and retire private owner snapshots without starting an employee session."""

import json
import re
from pathlib import Path, PurePosixPath

from alveo.bootstrap._workspace_store import lock_workspace_snapshot
from alveo.bootstrap.discovery import _read
from alveo.bootstrap.project import _lock_project
from alveo.bootstrap.workspace import (
    EmployeeBinding,
    _ancestor_ids,
    _bind_roots,
    _employee_role,
    _packaged_roles,
    _selected,
)
from alveo.context.request import _REQUEST_LIMIT
from alveo.orchestration.runs import _digest, _existing_plan, _project, _receipt, check_run
from alveo.providers.runtimes._packet_store import publish_packet, read_packet, remove_packet
from alveo.providers.runtimes.task_packet import TaskPacket, check_time, render_packet
from alveo.storage import (
    EventInput,
    JsonValue,
    LocalEventStore,
    StoredEvent,
    owner_storage_location,
)

_ACTOR = "local-cli"
_AUTHORIZED = "task.file-authorized"
_RETIRED = "task.file-retired"


def _event(run_id: str, digest: str, issued: int, kind: str) -> EventInput:
    return EventInput(
        kind=kind,
        actor_id=_ACTOR,
        event_id=_digest([kind, run_id, digest]),
        correlation_id=digest,
        causation_id=run_id,
        payload={"run_id": run_id, "sha256": digest, "issued": issued},
    )


def _authorization(store: LocalEventStore, plan: StoredEvent, digest: str, *, removal: bool) -> int:
    if not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError("Choose a task SHA-256 from the preparation receipt.")
    run_id = plan.event_id
    event = store.get_event(plan.scope, _digest([_AUTHORIZED, run_id, digest]))
    if event is None:
        raise ValueError("No matching task authorization exists for this run.")
    payload = json.loads(event.payload_json)
    issued = payload.get("issued") if isinstance(payload, dict) else None
    if (
        type(issued) is not int
        or event.actor_id != _ACTOR
        or event.kind != _AUTHORIZED
        or event.schema_version != 1
        or event.sequence <= plan.sequence
        or event.correlation_id != digest
        or event.causation_id != run_id
        or _event(run_id, digest, issued, _AUTHORIZED).payload != payload
    ):
        raise ValueError("The task authorization cannot be verified.")
    retirement = _event(run_id, digest, issued, _RETIRED)
    if removal:
        store.append(plan.scope, retirement)
    elif store.get_event(plan.scope, retirement.event_id) is not None:
        raise ValueError("This task file has been retired.")
    return issued


def _require_current(root: Path, journal: Path, run_id: str, workspace: Path) -> None:
    result = check_run(root, journal, run_id, provider="none", workspace_store=workspace)
    if result["freshness"] != "current":
        raise ValueError("The assigned request is no longer current. Review the run inputs.")


def _render(
    fd: int,
    workspace: Path,
    store: LocalEventStore,
    run_id: str,
    receipt: dict[str, JsonValue],
    issued: int | None,
    exchange: dict[str, object] | None = None,
) -> TaskPacket:
    assignment = EmployeeBinding.model_validate_json(json.dumps(receipt["assignment"]))
    location, binding = _selected(workspace, assignment.workspace)
    if (
        location[1] == store.location[1]
        or location[1] in _ancestor_ids(store.location[0])
        or store.location[1] in _ancestor_ids(location[0])
    ):
        raise ValueError("Keep the Workspace and journal in separate directories.")
    roots = {key: Path(item.path) for key, item in binding.bindings.items()}
    # Also require the journal to be outside all reviewed source trees.
    if _bind_roots(binding.manifest, roots, store.location) != binding.bindings:
        raise ValueError("Workspace sources changed. Review the current binding.")
    role = _employee_role(binding.manifest.employees[assignment.employee], _packaged_roles())
    source = receipt["request"]
    checkout = receipt["request_binding"]
    lifecycle = receipt["lifecycle_binding"]
    if (
        not isinstance(source, dict)
        or not isinstance(checkout, dict)
        or not isinstance(lifecycle, dict)
        or not isinstance(source["path"], str)
        or not isinstance(source["sha256"], str)
    ):
        raise ValueError("The task lacks a verified request binding.")
    data = _read(fd, PurePosixPath(source["path"]), _REQUEST_LIMIT)
    return render_packet(
        run_id,
        assignment,
        role,
        data,
        source["sha256"],
        binding.manifest.policy_revision,
        checkout,
        lifecycle,
        issued=issued,
        exchange=exchange,
    )


def prepare_task(
    root: Path,
    directory: Path,
    run_id: str,
    workspace: Path | None,
    *,
    approve: str | None = None,
    check: str | None = None,
    remove: str | None = None,
) -> dict[str, object]:
    """Serialize publication with cancellation, reattachment and Workspace replacement."""
    if sum(value is not None for value in (approve, check, remove)) > 1:
        raise ValueError("Choose one of --approve, --check or --remove.")
    project = _project(root, provider="none")
    with _lock_project(project.root) as fd:
        store, plan = _existing_plan(project.root, directory, run_id, provider="none")
        receipt = _receipt(store, plan)
        if "assignment" not in receipt:
            raise ValueError("Prepare a run planned with --workspace and --employee.")
        journal = store.location[0]
        if remove is not None:
            _authorization(store, plan, remove, removal=True)
            remove_packet(journal, remove, expected_location=store.location)
            return {"status": "removed", "run_id": run_id, "sha256": remove}
        if workspace is None:
            raise ValueError("Select the approved Workspace store.")
        issued = None
        if check is not None:
            issued = _authorization(store, plan, check, removal=False)
        if approve is not None:
            stamp, _, digest = approve.partition(".")
            if not re.fullmatch("[1-9][0-9]{0,10}", stamp) or not re.fullmatch(
                "[a-f0-9]{64}", digest
            ):
                raise ValueError("Use the exact task preview approval token.")
            issued = int(stamp)
        with lock_workspace_snapshot(workspace) as locked:
            _require_current(project.root, journal, run_id, workspace)
            packet = _render(fd, workspace, store, run_id, receipt, issued)
            if approve is not None and approve != packet.report("preview")["approval"]:
                raise ValueError("Approval does not match the current task preview.")
            if check is not None:
                if (
                    packet.digest != check
                    or read_packet(journal, check, expected_location=store.location) != packet.data
                ):
                    raise ValueError("The current task differs from the prepared file.")
            if approve is not None:
                store.append(plan.scope, _event(run_id, packet.digest, packet.issued, _AUTHORIZED))
                _authorization(store, plan, packet.digest, removal=False)

            def verify_current() -> None:
                _require_current(project.root, journal, run_id, workspace)
                if locked != owner_storage_location(
                    workspace
                ) or store.location != owner_storage_location(directory):
                    raise ValueError("A private store changed during preparation.")
                check_time(packet.issued)

            verify_current()
            if approve is not None:
                publish_packet(
                    journal,
                    packet.digest,
                    packet.data,
                    expected_location=store.location,
                    verify_current=verify_current,
                )
                return packet.report("prepared")
            return packet.report("current" if check is not None else "preview")
