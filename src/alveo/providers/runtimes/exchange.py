"""Private, separately approved file exchange for an assigned local request."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from alveo.bootstrap._workspace_store import lock_workspace_snapshot
from alveo.bootstrap.discovery import _read
from alveo.bootstrap.project import _lock_project
from alveo.bootstrap.workspace import EmployeeBinding, _ancestor_ids, _bind_roots, _selected
from alveo.config.loader import decode_document
from alveo.config.models import ConfigModel, StableId
from alveo.config.workspace import _WINDOWS_DEVICE
from alveo.context.request import _REQUEST_LIMIT
from alveo.domain.roles import SchemaV1
from alveo.learning.promotion import Signer
from alveo.orchestration.runs import _digest, _existing_plan, _journal_id, _project, _receipt
from alveo.orchestration.task_files import _authorization, _render, _require_current
from alveo.providers.runtimes._packet_store import publish_packet, read_packet, remove_packet
from alveo.providers.runtimes.delivery import Delivery, transfer
from alveo.providers.runtimes.task_packet import TaskPacket, check_time
from alveo.security.authority import (
    AuthorityAssignment,
    AuthorityRole,
    AuthorityRoster,
    IdentityKind,
    authorize_action,
)
from alveo.security.intake import _read_file
from alveo.security.policy import (
    Action,
    Disposition,
    PolicyContext,
    PolicyLayer,
    PolicyRule,
    PolicyScope,
    Principal,
    Resource,
)
from alveo.security.secrets import validate_task_text
from alveo.storage import (
    EventInput,
    LocalEventStore,
    ProjectScope,
    StorageLocation,
    StoredEvent,
    owner_storage_location,
)

type Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
type Filename = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9-]{0,62}\.(md|txt)$")]
type Operation = Literal[
    "read", "export", "return", "review", "deliver", "code-change", "code-test", "code-review"
]
type AgentId = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,128}$")]


class CodeScope(ConfigModel):
    editable: tuple[str, ...]
    context: tuple[str, ...]
    create: tuple[str, ...]
    profile: Literal["unittest"]
    review_agent: AgentId | None = None

    @property
    def targets(self) -> tuple[str, ...]:
        return self.editable + self.create


class ExchangePolicy(ConfigModel):
    schema_version: SchemaV1
    run_id: Digest
    owner_packet: Digest
    destination: StableId
    desktop_agent: AgentId | None = None
    code: CodeScope | None = None
    audience: Literal["desktop-local", "portable"]
    worker: Signer
    reviewer: Signer
    outputs: Annotated[tuple[Filename, ...], Field(min_length=1, max_length=8)]
    layers: dict[str, tuple[Operation, ...]]
    parent: Digest | None = None

    @model_validator(mode="after")
    def scope(self) -> Self:
        if self.code is not None and (
            self.audience != "portable"
            or self.destination not in ("codex", "openbot-desktop")
            or (self.destination == "codex") != (self.code.review_agent is not None)
            or (self.destination == "openbot-desktop") != (self.desktop_agent is not None)
            or not self.code.targets
        ):
            raise ValueError(
                "Select one assigned client, the opposite reviewer and editable files."
            )
        if self.worker.actor == self.reviewer.actor or self.worker.key == self.reviewer.key:
            raise ValueError("An independent reviewer is required.")
        if set(self.layers) != {layer.value for layer in PolicyLayer}:
            raise ValueError("A complete layered exchange policy is required.")
        if any(_WINDOWS_DEVICE.fullmatch(name.partition(".")[0].upper()) for name in self.outputs):
            raise ValueError("Choose portable filenames outside reserved device names.")
        if len(set(self.outputs)) != len(self.outputs) or self.parent == self.run_id:
            raise ValueError("Choose distinct outputs and a distinct parent.")
        for value in (self.destination, *self.outputs, self.worker.actor, self.reviewer.actor):
            validate_task_text(value)
        return self

    @property
    def review_destination(self) -> str:
        return "openbot-desktop" if self.destination == "codex" else "codex"

    def require(self, scope: ProjectScope, operation: Operation, pin: str) -> None:
        def identity(signer: Signer) -> Principal:
            return Principal(
                actor_id=signer.actor, tenant_id=scope.tenant_id, project_id=scope.project_id
            )

        role = AuthorityRole.REVIEWER if operation == "review" else AuthorityRole.EXECUTOR
        actor = identity(self.reviewer if operation == "review" else self.worker)
        assignments = [
            AuthorityAssignment(
                identity(self.worker), AuthorityRole.EXECUTOR, IdentityKind.SERVICE
            ),
            AuthorityAssignment(
                identity(self.reviewer), AuthorityRole.REVIEWER, IdentityKind.HUMAN
            ),
        ]
        destination = self.destination
        if operation == "code-review":
            if self.code is None:
                raise ValueError("Select the authorized code reviewer.")
            destination = self.review_destination
            role = AuthorityRole.REVIEWER
            actor = Principal(
                actor_id="advisory-"
                + hashlib.sha256(
                    f"{destination}:{self.code.review_agent or ''}".encode()
                ).hexdigest()[:32],
                tenant_id=scope.tenant_id,
                project_id=scope.project_id,
            )
            assignments.append(AuthorityAssignment(actor, role, IdentityKind.SERVICE))
        elif operation == "code-test":
            destination = "local-unittest"
        roster = AuthorityRoster(
            tenant_id=scope.tenant_id, project_id=scope.project_id, assignments=tuple(assignments)
        )
        resource = Resource(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            object_id=self.run_id,
            version=self.owner_packet,
            audience=f"{self.audience}:{destination}",
        )
        action = Action(capability="task-exchange", operation=operation)
        requested = PolicyScope(actor, resource, action)

        def rules(layer: str) -> tuple[PolicyRule, ...]:
            return (
                PolicyRule(
                    layer,
                    requested,
                    Disposition.ALLOW if operation in self.layers[layer] else Disposition.DENY,
                ),
            )

        policy = PolicyContext(
            revision=pin,
            platform=rules("platform"),
            user_org=rules("user_org"),
            project=rules("project"),
            role=rules("role"),
            skills_powers=rules("skills_powers"),
            task=rules("task"),
        )
        if (
            authorize_action(actor, requested, resource, action, role, roster, policy).disposition
            != Disposition.ALLOW
        ):
            raise ValueError("The current policy does not allow this exchange operation.")


def _policy(store: LocalEventStore, pin: str) -> ExchangePolicy:
    raw = _read_file(store.location[0] / "exchange-authority.json", 16384, trusted=True)
    if hashlib.sha256(raw).hexdigest() != pin:
        raise ValueError("The current owner policy differs from the trusted pin.")
    return ExchangePolicy.model_validate_json(json.dumps(decode_document(raw, as_json=True)))


def _separate(first: StorageLocation, second: StorageLocation) -> None:
    if first[1] in (_ancestor_ids(second[0]) | {second[1]}) or second[1] in _ancestor_ids(first[0]):
        raise ValueError("Exchange requires separate private directories.")


def _isolated(outbox: StorageLocation, name: str) -> None:
    if owner_storage_location(outbox[0]) != outbox or any(
        p.name != name for p in outbox[0].iterdir()
    ):
        raise ValueError("Select an isolated empty private directory for this exchange.")


@dataclass(frozen=True)
class Exchange:
    policy: ExchangePolicy
    pin: str
    packet: TaskPacket
    outbox: StorageLocation
    store: LocalEventStore
    plan: StoredEvent
    base_revision: str | None
    criteria: tuple[str, ...]

    def event(self, kind: str) -> EventInput:
        return _event(self.plan.event_id, self.packet.digest, self.outbox, kind)


def _event(run: str, sha: str, outbox: StorageLocation, kind: str) -> EventInput:
    location = _journal_id(outbox)
    return EventInput(
        event_id=_digest([kind, run, sha, location]),
        kind=kind,
        actor_id="local-cli",
        correlation_id=run,
        causation_id=run,
        payload={"sha256": sha, "outbox": location},
    )


def _issued(
    store: LocalEventStore, plan: StoredEvent, sha: str, outbox: StorageLocation
) -> StoredEvent:
    proposed = _event(plan.event_id, sha, outbox, "exchange.ready")
    row = store.get_event(plan.scope, proposed.event_id)
    if (
        row is None
        or row.kind != proposed.kind
        or row.actor_id != proposed.actor_id
        or row.correlation_id != plan.event_id
        or row.causation_id != plan.event_id
        or row.schema_version != 1
        or json.loads(row.payload_json) != proposed.payload
        or row.sequence <= plan.sequence
    ):
        raise ValueError("No matching exchange authorization.")
    return row


def exchange(
    root: Path,
    directory: Path,
    run_id: str,
    workspace: Path | None,
    outbox: Path,
    *,
    pin: str | None = None,
    approve: str | None = None,
    destination: str | None = None,
    check: str | None = None,
    remove: str | None = None,
    inbox: Path | None = None,
    delivery: Delivery | None = None,
) -> dict[str, object]:
    if (
        sum(x is not None for x in (approve, check, remove)) > 1
        or (approve is None) != (destination is None)
        or (inbox is not None and check is None)
        or (delivery is not None and (check is None or inbox is not None))
    ):
        raise ValueError("Choose one operation and both review tokens for publication.")
    project = _project(root, provider="none")
    with _lock_project(project.root) as fd:
        store, plan = _existing_plan(project.root, directory, run_id, provider="none")
        output = owner_storage_location(outbox)
        _separate(output, store.location)
        if remove is not None:
            _issued(store, plan, remove, output)
            store.append(plan.scope, _event(run_id, remove, output, "exchange.cancelled"))
            remove_packet(output[0], remove, expected_location=output)
            return {"state": "cancelled", "sha256": remove}
        if workspace is None or pin is None:
            raise ValueError("Select the approved Workspace store and owner policy pin.")
        with lock_workspace_snapshot(workspace) as locked:
            _separate(output, locked)
            policy = _policy(store, pin)
            receipt = _receipt(store, plan)
            assignment = EmployeeBinding.model_validate_json(json.dumps(receipt.get("assignment")))
            if policy.run_id != run_id or policy.worker.actor != assignment.employee:
                raise ValueError("The exchange authority differs from the assignment.")
            policy.require(plan.scope, "read", pin)
            policy.require(plan.scope, "export", pin)
            _, binding = _selected(workspace, assignment.workspace)
            roots = {key: Path(item.path) for key, item in binding.bindings.items()}
            if _bind_roots(binding.manifest, roots, output) != binding.bindings:
                raise ValueError("The exchange Workspace changed.")
            if policy.parent:
                _require_current(project.root, directory, policy.parent, workspace)
            issued = _authorization(store, plan, policy.owner_packet, removal=False)
            _require_current(project.root, directory, run_id, workspace)
            original = _render(fd, workspace, store, run_id, receipt, issued)
            owner = read_packet(directory, policy.owner_packet, expected_location=store.location)
            if original.data != owner:
                raise ValueError("Recheck the owner snapshot before preparing an exchange.")
            from alveo.bootstrap.workspace import _employee_role, _packaged_roles

            role = _employee_role(
                binding.manifest.employees[assignment.employee], _packaged_roles()
            )
            criteria = tuple(f"criterion-{i + 1}" for i in range(len(role.quality_criteria)))
            extras: dict[str, object] = {
                "schema_version": 2,
                "audience": policy.audience,
                "destination": policy.destination,
                "parent": policy.parent,
                "outputs": list(policy.outputs),
                "authority_sha256": pin,
                "criteria_in_order": list(criteria),
                "outbox_sha256": _journal_id(output),
                "owner_packet_bytes": len(owner),
                "delivery_confirmed": False,
            }
            source = receipt["request"]
            checkout = receipt["request_binding"]
            assert isinstance(source, dict) and isinstance(checkout, dict)
            if policy.audience == "desktop-local":
                reference = source["path"]
                if not isinstance(reference, str):
                    raise ValueError("Invalid local request reference.")
                validate_task_text(reference)
                extras["request_reference"] = reference
            packet = _render(fd, workspace, store, run_id, receipt, issued, extras)
            base = checkout["base_revision"]
            assert base is None or isinstance(base, str)
            task = Exchange(policy, pin, packet, output, store, plan, base, criteria)
            name = f"task-{packet.digest}.md"
            _isolated(output, name)
            if store.get_event(plan.scope, task.event("exchange.cancelled").event_id):
                raise ValueError("The exchange has been retired.")

            def current() -> None:
                if (
                    _policy(store, pin) != policy
                    or owner_storage_location(workspace) != locked
                    or owner_storage_location(directory) != store.location
                ):
                    raise ValueError("The exchange authority changed.")
                _authorization(store, plan, policy.owner_packet, removal=False)
                _require_current(project.root, directory, run_id, workspace)
                if policy.parent:
                    _require_current(project.root, directory, policy.parent, workspace)
                if (
                    read_packet(directory, policy.owner_packet, expected_location=store.location)
                    != owner
                ):
                    raise ValueError("The reviewed owner snapshot changed.")
                check_time(issued)

            report = packet.report("preview")
            report.update(
                audience=policy.audience,
                destination=policy.destination,
                outputs=policy.outputs,
                state="proposed",
                delivery_confirmed=False,
                parent=policy.parent,
                criteria=criteria,
                estimated_input_bytes=len(packet.data),
                base_revision=base,
            )
            consent = _digest(
                ["exchange-destination-v1", policy.destination, policy.audience, packet.digest, pin]
            )
            if approve is None and check is None:
                current()
                return {**report, "destination_approval": consent}
            if approve is not None:
                if approve != report["approval"] or consent != destination:
                    raise ValueError("Both approvals must match the current packet.")
                current()
                store.append(plan.scope, task.event("exchange.ready"))
                publish_packet(
                    output[0],
                    packet.digest,
                    packet.data,
                    expected_location=output,
                    verify_current=current,
                    exclusive=True,
                )
            elif check != packet.digest:
                raise ValueError("The checked exchange differs from the issued package.")
            ready = _issued(store, plan, packet.digest, output)
            if read_packet(output[0], packet.digest, expected_location=output) != packet.data:
                raise ValueError("The package changed.")
            current()
            _isolated(output, name)
            del report["approval"]
            report.update(status="current", state="ready", event_id=ready.event_id)
            from alveo.providers.runtimes.exchange_returns import receive

            incoming = None
            if inbox is not None:
                incoming = owner_storage_location(inbox)
                for other in (locked, store.location, output):
                    _separate(incoming, other)
                if _bind_roots(binding.manifest, roots, incoming) != binding.bindings:
                    raise ValueError("The return Workspace changed.")

            def still_ready() -> None:
                current()
                _isolated(output, name)
                if read_packet(output[0], packet.digest, expected_location=output) != packet.data:
                    raise ValueError("The package changed.")

            report = receive(task, ready, report, incoming, still_ready)
            if delivery is None:
                return report
            if report["state"] != "ready":
                raise ValueError("A signed return already exists for this task.")
            request_path = source["path"]
            if not isinstance(request_path, str):
                raise ValueError("Expected the approved request.")
            objective = _read(fd, PurePosixPath(request_path), _REQUEST_LIMIT)

            def check_delivery() -> None:
                still_ready()
                if store.get_event(plan.scope, task.event("exchange.cancelled").event_id):
                    raise ValueError("The exchange was withdrawn.")
                if delivery.home is not None:
                    home = owner_storage_location(delivery.home)
                    for other in (locked, store.location, output):
                        _separate(home, other)
                    if _bind_roots(binding.manifest, roots, home) != binding.bindings:
                        raise ValueError("The delivery workspace changed.")

            check_delivery()
            return transfer(task, ready, objective, delivery, check_delivery, fd)
