"""Rebuild one scoped integration revision for independent, owner-selected local checks."""

import hashlib
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import Field, StringConstraints, TypeAdapter

from alveo.bootstrap.discovery import _directory
from alveo.bootstrap.project import _lock_project
from alveo.config.models import ConfigModel, StableId
from alveo.orchestration.scheduler import TaskPhase, TaskState
from alveo.orchestration.scoped_sdd import select
from alveo.orchestration.workspace_scope import MAX_BYTES, digest, observe, screen
from alveo.orchestration.workspaces import Assignment, StagedChanges, Workspace
from alveo.providers.specs._inspection import LocalInspection, local_path
from alveo.security.policy import Principal

if TYPE_CHECKING:
    from alveo.security.verification import AcceptanceProof

type Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
type Files = tuple[tuple[str, bytes], ...]
type Outcome = Literal["pass", "fail", "blocked"]


class CommandResult(ConfigModel):
    """Reference the reviewed command without exporting raw arguments or output."""

    id: StableId
    argv_sha256: Digest
    exit_code: Annotated[int, Field(ge=-255, le=255)]


class _Summary(ConfigModel):
    commands: Annotated[tuple[CommandResult, ...], Field(max_length=64)]
    blockers: Annotated[tuple[StableId, ...], Field(max_length=32)]
    next_steps: Annotated[tuple[StableId, ...], Field(max_length=32)]


def _encode(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


@dataclass(frozen=True)
class WorkerResult:
    staged: StagedChanges
    commands: tuple[CommandResult, ...] = ()
    blockers: tuple[str, ...] = ()
    next_steps: tuple[str, ...] = ()

    def manifest(self, checks_revision: str) -> bytes:
        """Return the exact worker result to pin in the owner's verification profile."""
        summary = _Summary(
            commands=self.commands, blockers=self.blockers, next_steps=self.next_steps
        )
        if len(self.staged.changes) > 128:
            raise ValueError("Too many staged changes.")
        return _encode(
            {
                "schema_version": 1,
                "package_sha256": self.staged.package_sha256,
                "generation": self.staged.generation,
                "assignment": asdict(self.staged.assignment),
                "checks_revision": TypeAdapter(Digest).validate_python(
                    checks_revision, strict=True
                ),
                "changes": [
                    [item.repository, item.path, item.before_sha256, digest(item.after)]
                    for item in self.staged.changes
                ],
                **summary.model_dump(mode="json"),
            }
        )


@dataclass(frozen=True)
class Repository:
    id: str
    files: Files = field(repr=False)


@dataclass(frozen=True)
class IntegrationChecks:
    """Trusted, deterministic host functions. Workers cannot supply executable checks."""

    revision: str
    contract: Callable[[Repository, Files], bool]
    security: Callable[[Repository], bool]
    end_to_end: Callable[[tuple[Repository, ...]], bool]


class RepositoryOutcome(ConfigModel):
    id: StableId
    revision: Digest
    contract: Outcome
    security: Outcome


class IntegrationReport(ConfigModel):
    checks_revision: Digest
    repositories: Annotated[tuple[RepositoryOutcome, ...], Field(min_length=1, max_length=8)]
    end_to_end: Outcome
    status: Literal["passed", "partial", "failed", "blocked"]
    remote_authorized: Literal[False] = False


def _run[*Args](check: Callable[[*Args], bool], *args: *Args) -> Outcome:
    try:
        value = check(*args)
    except Exception:
        return "blocked"
    return "pass" if value is True else "fail" if value is False else "blocked"


def assess_integration(
    task: TaskState, store: Path, result: WorkerResult, checks: IntegrationChecks
) -> IntegrationReport:
    """Called under the verifier's project lock after policy and cleanup checks."""
    frozen = task.package.frozen_inputs
    if frozen is None or (workspace := frozen.request.workspace) is None:
        raise ValueError("Integration requires a scoped workspace.")
    staged = result.staged
    root = Path(frozen.root)
    view = select(root, frozen.feature, frozen.task_id, workspace.implementation)
    if (
        staged.assignment != Assignment(view.feature, view.selected, view.tasks_sha256)
        or staged.package_sha256 != task.package.digest
        or staged.generation != task.generation
        or staged.bases != frozen.repositories
        or digest(result.manifest(checks.revision)) != task.result_digest
    ):
        raise ValueError("The integrated result differs from the submitted assignment.")
    pins, files = observe(
        root, workspace, store, (frozen.feature, *(ref.path for ref in frozen.refs))
    )
    if pins != frozen.repositories:
        raise ValueError("The integration checkout changed.")
    writable = {(repo.id, path) for repo in workspace.repositories for path in repo.writes}
    for change in staged.changes:
        key = change.repository, change.path
        if key not in writable:
            raise ValueError("Duplicate or out-of-scope integration change.")
        writable.remove(key)
        after = change.apply_to(files.get(key))
        if after is None:
            files.pop(key, None)
        else:
            if type(after) is not bytes or len(after) > 1024 * 1024:
                raise ValueError("Unsupported integration output.")
            screen(after)
            files[key] = after
    if sum(map(len, files.values())) > MAX_BYTES:
        raise ValueError("The merged workspace exceeds its approved limit.")
    contracts = []
    with _directory(None, root.parts[1:]) as fd:
        local = LocalInspection(fd)
        for ref in frozen.refs:
            if ref.role == "contract":
                data = local.data(local_path(ref.path, "contract"))
                if data is None or digest(data) != ref.sha256:
                    raise ValueError("The integration contract changed.")
                contracts.append((ref.path, data))
    merged = tuple(
        Repository(
            repo.id,
            tuple(sorted((name, data) for (rid, name), data in files.items() if rid == repo.id)),
        )
        for repo in workspace.repositories
    )
    outcomes = tuple(
        RepositoryOutcome(
            id=repo.id,
            revision=hashlib.sha256(
                _encode([repo.id, [(p, digest(d)) for p, d in repo.files]])
            ).hexdigest(),
            contract=_run(checks.contract, repo, tuple(contracts)),
            security=_run(checks.security, repo),
        )
        for repo in merged
    )
    passed = sum(item.contract == item.security == "pass" for item in outcomes)
    joint: Outcome = "blocked"
    status: Literal["passed", "partial", "failed", "blocked"]
    if result.blockers or any("blocked" in (r.security, r.contract) for r in outcomes):
        status = "blocked"
    elif passed != len(merged):
        status = "partial" if passed else "failed"
    elif any(c.exit_code for c in result.commands):
        status = "failed"
    else:
        joint = _run(checks.end_to_end, merged)
        status = "passed" if joint == "pass" else "failed" if joint == "fail" else "blocked"
    return IntegrationReport(
        checks_revision=checks.revision, repositories=outcomes, end_to_end=joint, status=status
    )


def collect_changes(
    job: Workspace,
    worker: Principal,
    contributions: tuple[tuple[WorkerResult, "AcceptanceProof"], ...],
    *,
    clock: Callable[[], datetime],
) -> StagedChanges:
    """Combine exact reviewed dependencies into a live integrator's private change set."""
    from alveo.security.verification import _read_receipt, require_current_acceptance

    scheduler = job._scheduler
    frozen = scheduler._context_inputs(job._token, worker, clock)
    selection = frozen.request.workspace
    if not selection or len(contributions) != len(frozen.request.dependency_ids):
        raise ValueError("Supply each reviewed integration dependency exactly once.")
    with _lock_project(Path(frozen.root)):
        head = scheduler._store.head_sequence(job._token.scope)
        target = job.stage(worker, clock=clock)
        writable = {
            (base.identity, path): (base.id, base.files[path])
            for repo, base in zip(selection.repositories, target.bases, strict=True)
            for path in repo.writes
        }
        merged = {(change.repository, change.path): change for change in target.changes}
        for package_id, (source, proof) in zip(
            frozen.request.dependency_ids, contributions, strict=True
        ):
            task = scheduler.inspect(package_id)
            if (
                task is None
                or task.phase != TaskPhase.ACCEPTED
                or task.review_ref != proof.event_id
                or task.package.frozen_inputs is None
                or task.package.frozen_inputs.root != frozen.root
                or task.package.digest != source.staged.package_sha256
                or task.package.frozen_inputs.repositories != source.staged.bases
            ):
                raise ValueError("An exact accepted dependency from this project is required.")
            scheduler._require_current_package(task.package, legacy_admission=False)
            receipt, _ = _read_receipt(
                scheduler, task, proof.event_id, proof.profile, proof.authority
            )
            require_current_acceptance(scheduler, task, receipt.reviewer, proof)
            if (
                receipt.integration is None
                or digest(source.manifest(receipt.integration.checks_revision))
                != task.result_digest
            ):
                raise ValueError("An integrated dependency changed after independent review.")
            identities = {
                base.id: base.identity for base in task.package.frozen_inputs.repositories
            }
            for change in source.staged.changes:
                destination = writable.get((identities[change.repository], change.path))
                if destination is None or destination[1] != change.before_sha256:
                    raise ValueError("The dependency exceeds its integration scope.")
                key = destination[0], change.path
                if key in merged:
                    raise ValueError("Integration changes overlap. Resolve in a fresh assignment.")
                merged[key] = replace(change, repository=destination[0])
        if sum(len(item.after or b"") for item in merged.values()) > MAX_BYTES:
            raise ValueError("Combined changes exceed the integration limit.")
        scheduler._context_inputs(job._token, worker, clock)
        if scheduler._store.head_sequence(job._token.scope) != head:
            raise ValueError("The journal changed while integrating. Recheck dependencies.")
        return replace(target, changes=tuple(merged.values()))
