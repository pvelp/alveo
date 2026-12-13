"""Private per-lease Git workspaces for approved text files and inert staged changes."""

import os
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path, PurePosixPath

from dulwich.config import StackedConfig
from dulwich.repo import Repo

from alveo.bootstrap.discovery import _directory, _read
from alveo.bootstrap.workspace import _ancestor_ids
from alveo.orchestration.scheduler import DurableScheduler, LeaseToken
from alveo.orchestration.scoped_sdd import select
from alveo.orchestration.workspace_scope import MAX_BYTES, RepositoryPin, digest, observe, screen
from alveo.security.policy import Principal
from alveo.storage import owner_storage_location


@dataclass(frozen=True)
class FileChange:
    repository: str
    path: str
    before_sha256: str | None
    after: bytes | None = field(repr=False)

    def apply_to(self, current: bytes | None) -> bytes | None:
        if digest(current) != self.before_sha256:
            raise ValueError("The target file differs from its reviewed preimage.")
        return self.after


@dataclass(frozen=True)
class Assignment:
    feature: str
    tasks: tuple[str, ...]
    tasks_sha256: str


@dataclass(frozen=True)
class StagedChanges:
    assignment: Assignment
    package_sha256: str
    generation: int
    bases: tuple[RepositoryPin, ...]
    changes: tuple[FileChange, ...]


def _identity(fd: int) -> tuple[int, int]:
    info = os.fstat(fd)
    return (info.st_dev, info.st_ino)


def _tree(fd: int, names: set[str]) -> dict[str, bytes]:
    remaining = MAX_BYTES
    allowed = {str(parent) for name in names for parent in PurePosixPath(name).parents}
    result = {}
    pending = [PurePosixPath(".")]
    while pending:
        parent = pending.pop()
        with _directory(fd, parent.parts) as current, os.scandir(current) as entries:
            for entry in entries:
                path = parent / entry.name
                if path.as_posix() == ".git" and entry.is_dir(follow_symlinks=False):
                    # Never import worker-controlled Git metadata into the integration result.
                    continue
                if entry.is_dir(follow_symlinks=False) and str(path) in allowed:
                    pending.append(path)
                elif str(path) in names and entry.is_file(follow_symlinks=False):
                    data = _read(fd, path, min(1024 * 1024, remaining))
                    screen(data)
                    result[str(path)] = data
                    remaining -= len(data)
                else:
                    raise ValueError("Workspace contains an undeclared or unsupported output.")
    return result


@dataclass(frozen=True)
class Workspace:
    directory: Path
    assignment: Assignment
    _scheduler: DurableScheduler
    _token: LeaseToken
    _identity: tuple[int, int]
    _repositories: tuple[tuple[int, int], ...]

    @property
    def environment(self) -> dict[str, str]:
        return {
            "SPECIFY_FEATURE_DIRECTORY": self.assignment.feature,
            "SPECIFY_FEATURE_NO_PERSIST": "1",
        }

    def stage(self, worker: Principal, *, clock: Callable[[], datetime]) -> StagedChanges:
        """Return a bounded private change set under the current authenticated lease."""
        inputs = self._scheduler._context_inputs(self._token, worker, clock)
        selection = inputs.request.workspace
        if not selection:
            raise ValueError("A workspace declaration is required.")
        changes = []
        size = 0
        with _directory(None, self.directory.parts[1:]) as root:
            if _identity(root) != self._identity:
                raise ValueError("The private workspace directory changed.")
            names = {r.id for r in selection.repositories}
            with os.scandir(root) as entries:
                for entry in entries:
                    if entry.name not in names:
                        raise ValueError("An unassigned repository was returned.")
            for repo, base, identity in zip(
                selection.repositories, inputs.repositories, self._repositories, strict=True
            ):
                with _directory(root, (repo.id,)) as fd:
                    if _identity(fd) != identity:
                        raise ValueError("A worker repository changed identity.")
                    files = _tree(fd, set(base.files))
                size += sum(len(value) for value in files.values())
                if size > MAX_BYTES:
                    raise ValueError("The staged output exceeds the workspace limit.")
                for path, prior in sorted(base.files.items()):
                    after = files.get(path)
                    if digest(after) == prior:
                        continue
                    if path not in repo.writes:
                        raise ValueError("A read-only input was changed.")
                    changes.append(FileChange(repo.id, path, prior, after))
        self._scheduler._context_inputs(self._token, worker, clock)
        return StagedChanges(
            self.assignment,
            self._token.package_digest,
            self._token.generation,
            inputs.repositories,
            tuple(changes),
        )


def allocate_workspace(
    scheduler: DurableScheduler,
    token: LeaseToken,
    worker: Principal,
    private: Path,
    *,
    clock: Callable[[], datetime],
) -> Workspace:
    """Materialize a fresh selection before handing it to a separately authorized runtime."""
    inputs = scheduler._context_inputs(token, worker, clock)
    selection = inputs.request.workspace
    if not selection:
        raise ValueError("A workspace declaration is required.")
    source = Path(inputs.root)
    store = scheduler._store.location[0]
    parent, expected = owner_storage_location(private)
    ancestry = _ancestor_ids(parent) | {expected}
    for location in (source, store):
        with _directory(None, location.parts[1:]) as directory:
            if _identity(directory) in ancestry or expected in _ancestor_ids(location):
                raise ValueError(
                    "Use a separate private workspace parent outside project and journal."
                )
    view = select(source, inputs.feature, inputs.task_id, selection.implementation)
    if inputs.grouped_tasks_sha256 and inputs.grouped_tasks_sha256 != view.tasks_sha256:
        raise ValueError("The grouped task selection changed.")
    pins, files = observe(
        source, selection, store, (inputs.feature, *(ref.path for ref in inputs.refs))
    )
    if pins != inputs.repositories:
        raise ValueError("Workspace preimages changed after approval.")
    branch = f"alveo-{token.package_digest[:20]}-{token.generation}"
    identities = []
    with _directory(None, parent.parts[1:]) as fd:
        if _identity(fd) != expected:
            raise ValueError("The workspace parent changed.")
        target = Path(tempfile.mkdtemp(prefix=branch + "-", dir=parent))
        with _directory(fd, (target.name,)) as job:
            identity = _identity(job)
            for repo in selection.repositories:
                folder = target / repo.id
                folder.mkdir(mode=0o700)
                with Repo.init(folder, default_branch=branch.encode(), config=StackedConfig([])):
                    pass
                with _directory(job, (repo.id,)) as current:
                    identities.append(_identity(current))
                for path in (*repo.reads, *repo.writes):
                    data = files.get((repo.id, path))
                    dest = folder / path
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    if data is not None:
                        with dest.open("xb") as stream:
                            stream.write(data)
                        dest.chmod(0o600 if path in repo.writes else 0o400)
    scheduler._context_inputs(token, worker, clock)
    return Workspace(
        target,
        Assignment(inputs.feature, view.selected, view.tasks_sha256),
        scheduler,
        token,
        identity,
        tuple(identities),
    )
