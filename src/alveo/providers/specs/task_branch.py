"""Conditional task publication to an owner-selected local bare Git branch.

The trusted host authenticates the principals and supplies a stable, private
repository outside worker control. Only Git writers respecting the branch lock
are supported. No project hooks, filters, transports or worktree writes run.
"""

import io
import json
import os
import re
import stat
import zlib
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath

from dulwich.config import ConfigFile
from dulwich.errors import ChecksumMismatch, NotTreeError, ObjectFormatException
from dulwich.file import FileLocked, GitFile
from dulwich.object_store import DiskObjectStore, tree_lookup_path
from dulwich.objects import Blob, Commit, ObjectID, ShaFile, Tree

from alveo.bootstrap.discovery import _directory, _read
from alveo.bootstrap.project import _lock_project
from alveo.context.feature import _digest
from alveo.orchestration.runs import _project, show_run
from alveo.orchestration.scheduler import DurableScheduler
from alveo.security.authority import AuthorityRole
from alveo.security.policy import Principal
from alveo.security.verification import AcceptanceProof
from alveo.storage import EventInput, owner_storage_location

from .speckit import _ARTIFACT_LIMIT
from .task_updates import TaskCompletionHandoff, TaskHandoffError, _hash, _inspect_current, _record


@dataclass(frozen=True)
class BranchReview:
    repository: Path
    identity: tuple[int, int]
    branch: str
    revision: str
    commit: str
    handoff: TaskCompletionHandoff

    @property
    def digest(self) -> str:
        return _digest(
            [
                "spec-kit.branch.v1",
                str(self.repository),
                self.identity,
                self.branch,
                self.revision,
                self.commit,
                self.handoff.model_dump(mode="json"),
            ]
        )


def _head(repository: Path, branch: str) -> str:
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,62}", branch):
        raise TaskHandoffError("Select an existing simple branch name.")
    with _directory(None, repository.parts[1:]) as fd:
        config = ConfigFile.from_file(
            io.BytesIO(_read(fd, PurePosixPath("config"), 65536)), expand_includes=False
        )
        if (
            not config.get_boolean((b"core",), b"bare", False)
            or config.get((b"core",), b"repositoryformatversion") != b"0"
            or any(
                (repository / p).is_symlink() or (repository / p).exists()
                for p in (
                    "commondir",
                    "objects/info/alternates",
                    "worktrees",
                    ".git",
                )
            )
            or (repository / "objects").is_symlink()
            or any(entry.is_symlink() for entry in (repository / "objects").iterdir())
        ):
            raise TaskHandoffError("Select a standalone private bare Git repository.")
        oid = _read(fd, PurePosixPath("refs/heads", branch), 64).strip()
        if not re.fullmatch(rb"[0-9a-f]{40}", oid):
            raise TaskHandoffError("A direct, loose Git branch is required.")
        return oid.decode()


def _changes(
    objects: DiskObjectStore,
    handoff: TaskCompletionHandoff,
    revision: str,
    timestamp: int,
    refs: object,
) -> list[ShaFile]:
    parent = objects[ObjectID(revision.encode())]
    if not isinstance(parent, Commit) or not isinstance(refs, list):
        raise TaskHandoffError("Missing canonical commit or artifact references.")
    for ref in refs:
        mode, key = tree_lookup_path(objects.__getitem__, parent.tree, ref["path"].encode())
        blob = objects[key]
        if (
            mode not in (0o100644, 0o100755)
            or not isinstance(blob, Blob)
            or _hash(blob.data) != ref["sha256"]
        ):
            raise TaskHandoffError("A reviewed canonical artifact differs from Git.")
    # Rebuild only the path from the replaced blob to the root, retaining sibling entries.
    ancestors = []
    key = parent.tree
    for part in PurePosixPath(handoff.path).parts:
        tree = objects[key]
        if not isinstance(tree, Tree):
            raise TaskHandoffError("The canonical path is not a regular Git tree.")
        mode, key = tree[part.encode()]
        ancestors.append((tree, part.encode(), mode))
    source = objects[key]
    if not isinstance(source, Blob) or mode not in (0o100644, 0o100755):
        raise TaskHandoffError("The canonical task document is not a regular file.")
    changes: list[ShaFile] = [Blob.from_string(handoff.apply_to(source.data))]
    for tree, name, mode in reversed(ancestors):
        tree.add(name, mode, changes[-1].id)
        changes.append(tree)
    commit = Commit()
    commit.parents = [parent.id]
    commit.tree = changes[-1].id
    commit.author = commit.committer = b"ALVEO coordinator <coordinator@alveo.invalid>"
    commit.author_time = commit.commit_time = timestamp
    commit.author_timezone = commit.commit_timezone = 0
    commit.message = f"Apply verified checkbox {handoff.handoff_id}\n".encode()
    changes.append(commit)
    return changes


def _prepare(
    scheduler: DurableScheduler,
    root: Path,
    repository: Path,
    branch: str,
    handoff_id: str,
    authenticated: Principal,
    verification: AcceptanceProof | None,
) -> tuple[BranchReview, list[ShaFile]]:
    project = _project(root)
    store = scheduler._store
    event = store.get_event(project.scope, handoff_id)
    if (
        authenticated != scheduler._coordinator
        or project.scope != scheduler._scope
        or not scheduler._roster.has_role(authenticated, AuthorityRole.COORDINATOR)
        or event is None
        or event.actor_id != authenticated.actor_id
    ):
        raise TaskHandoffError("Only the current coordinator can publish a reviewed handoff.")
    handoff = _record(event)
    if (
        _inspect_current(
            project, store.location[0], handoff_id, scheduler=scheduler, verification=verification
        )["state"]
        != "ready"
    ):
        raise TaskHandoffError("Current accepted evidence and an unchanged checkout are required.")
    path, identity = owner_storage_location(repository)
    if any(
        path.is_relative_to(p) or p.is_relative_to(path) for p in (project.root, store.location[0])
    ):
        raise TaskHandoffError("Keep the bare repository separate from the checkout and journal.")
    revision = _head(path, branch)
    run = show_run(project.root, store.location[0], handoff.run_id, location=store.location)
    binding = run["feature_binding"]
    with _directory(None, project.root.parts[1:]) as fd:
        head = _read(fd, PurePosixPath(".git/HEAD"), 4096).strip()
    if (
        not isinstance(binding, dict)
        or binding.get("base_revision") != revision
        or head != f"ref: refs/heads/{branch}".encode()
    ):
        raise TaskHandoffError("The selected branch differs from the accepted checkout revision.")
    timestamp = int(datetime.fromisoformat(event.created_at).timestamp())
    with closing(
        DiskObjectStore(path / "objects", loose_object_size_limit=_ARTIFACT_LIMIT * 2)
    ) as objects:
        changes = _changes(objects, handoff, revision, timestamp, run["artifacts"])
    return BranchReview(path, identity, branch, revision, changes[-1].id.decode(), handoff), changes


def preview_task_branch(
    scheduler: DurableScheduler,
    *,
    root: Path,
    repository: Path,
    branch: str,
    handoff_id: str,
    authenticated: Principal,
    verification: AcceptanceProof | None = None,
) -> BranchReview:
    """Preview a single immutable child revision without writing any Git objects."""
    with _lock_project(root):
        return _prepare(
            scheduler, root, repository, branch, handoff_id, authenticated, verification
        )[0]


def _stage(objects: DiskObjectStore, directory: Path, changes: list[ShaFile]) -> None:
    """Reject redirected targets before Dulwich can refresh an existing loose object."""
    for change in changes:
        oid = change.id.decode()
        bucket = directory / oid[:2]
        target = bucket / oid[2:]
        if bucket.is_symlink():
            raise TaskHandoffError("The Git object directory is redirected.")
        try:
            details = target.lstat()
        except FileNotFoundError:
            objects.add_object(change)
        else:
            if not stat.S_ISREG(details.st_mode) or details.st_nlink != 1:
                raise TaskHandoffError("The Git object target is unsafe.")
    for change in changes:
        try:
            observed = objects[change.id]
            observed.check()
            if (
                type(observed) is not type(change)
                or observed.as_raw_string() != change.as_raw_string()
            ):
                raise TaskHandoffError("Git object content changed before publication.")
        except (KeyError, ChecksumMismatch, ObjectFormatException, zlib.error) as exc:
            raise TaskHandoffError("Cannot verify staged Git objects.") from exc


def _confirm_postimage(review: BranchReview) -> None:
    with closing(
        DiskObjectStore(review.repository / "objects", loose_object_size_limit=_ARTIFACT_LIMIT * 2)
    ) as objects:
        try:
            commit = objects[ObjectID(review.commit.encode())]
            if not isinstance(commit, Commit) or commit.parents != [review.revision.encode()]:
                raise TaskHandoffError("The published commit has an unexpected parent.")
            commit.check()
            mode, key = tree_lookup_path(
                objects.__getitem__, commit.tree, review.handoff.path.encode()
            )
            blob = objects[key]
            if (
                mode not in (0o100644, 0o100755)
                or not isinstance(blob, Blob)
                or _hash(blob.data) != review.handoff.postimage_sha256
                or _head(review.repository, review.branch) != review.commit
            ):
                raise TaskHandoffError("The published branch requires reconciliation.")
        except (KeyError, NotTreeError, ChecksumMismatch, ObjectFormatException, zlib.error) as exc:
            raise TaskHandoffError("The published objects need recovery.") from exc


def apply_task_branch(
    scheduler: DurableScheduler,
    *,
    root: Path,
    review: BranchReview,
    authenticated: Principal,
    approver: Principal,
    approval: str,
    verification: AcceptanceProof | None = None,
) -> str:
    """Apply once under the Git ref lock or reconcile an interrupted exact postimage."""
    if (
        approval != review.digest
        or authenticated != scheduler._coordinator
        or not scheduler._roster.has_role(authenticated, AuthorityRole.COORDINATOR)
        or not scheduler._roster.has_role(approver, AuthorityRole.HUMAN_APPROVER)
    ):
        raise TaskHandoffError("Coordinator and exact owner approval are required.")
    store, scope = scheduler._store, scheduler._scope
    handoff = review.handoff
    intent_id = _digest(["branch-intent", handoff.handoff_id])
    receipt_id = _digest(["branch-applied", intent_id])
    intent = EventInput(
        kind="spec-kit.branch-intent",
        event_id=intent_id,
        actor_id=authenticated.actor_id,
        correlation_id=handoff.run_id,
        causation_id=handoff.handoff_id,
        payload={
            "approval": approval,
            "approver": approver.actor_id,
            "before": review.revision,
            "after": review.commit,
            "branch": review.branch,
        },
    )
    with _lock_project(root):
        project = _project(root)
        if (
            project.scope != scope
            or project.registration_instance != handoff.registration_instance
            or owner_storage_location(review.repository) != (review.repository, review.identity)
        ):
            raise TaskHandoffError("The registration or publishing repository changed.")
        pending = store.get_event(scope, intent_id)
        if pending:
            if (
                pending.kind != intent.kind
                or pending.actor_id != authenticated.actor_id
                or pending.causation_id != handoff.handoff_id
                or json.loads(pending.payload_json) != intent.payload
                or _head(review.repository, review.branch) != review.commit
            ):
                raise TaskHandoffError(
                    "Branch outcome requires reconciliation. No retry performed."
                )
        else:
            head = store.head_sequence(scope)
            current, changes = _prepare(
                scheduler,
                root,
                review.repository,
                review.branch,
                handoff.handoff_id,
                authenticated,
                verification,
            )
            if current != review:
                raise TaskHandoffError("The reviewed branch update changed.")
            target = review.repository / "refs/heads" / review.branch
            try:
                # The standard Git .lock protocol serializes this ref even with other Git clients.
                with GitFile(target, "wb") as stream:
                    if _head(review.repository, review.branch) != review.revision:
                        raise TaskHandoffError("The canonical Git branch changed.")
                    claim = store.append(scope, intent, expected_sequence=head)
                    with closing(
                        DiskObjectStore(review.repository / "objects", fsync_object_files=True)
                    ) as objects:
                        _stage(objects, review.repository / "objects", changes)
                    if (
                        _prepare(
                            scheduler,
                            root,
                            review.repository,
                            review.branch,
                            handoff.handoff_id,
                            authenticated,
                            verification,
                        )[0]
                        != review
                        or store.head_sequence(scope) != claim.sequence
                    ):
                        raise TaskHandoffError("The reviewed branch update is stale.")
                    stream.write(review.commit.encode() + b"\n")
            except FileLocked:
                raise TaskHandoffError("The canonical Git branch is busy.") from None
            with _directory(None, target.parent.parts[1:]) as folder:
                os.fsync(folder)
        _confirm_postimage(review)
        store.append(
            scope,
            EventInput(
                kind="spec-kit.branch-applied",
                event_id=receipt_id,
                actor_id=authenticated.actor_id,
                correlation_id=handoff.run_id,
                causation_id=intent_id,
                payload={"commit": review.commit, "sha256": handoff.postimage_sha256},
            ),
        )
        return review.commit
