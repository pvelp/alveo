"""Reversible in-place business source adoption. Only the private binding changes."""

import hashlib
import os
import re
import shutil
import stat
from pathlib import Path, PurePosixPath

from alveo.bootstrap import _workspace_store as storage
from alveo.bootstrap.discovery import (
    _GIT_READ_LIMIT,
    _directory,
    _discovery_root,
    _git_dirty,
    _head_revision,
    _inventory,
    _read,
)
from alveo.bootstrap.inventory import _scan, inspect_document, links, selected_root
from alveo.bootstrap.project import _json_bytes, _publish_registration
from alveo.bootstrap.workspace import _bind_roots, _Binding
from alveo.config.loader import decode_document
from alveo.config.workspace import BusinessArtifact, WorkspaceSource
from alveo.storage import owner_storage_location


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git(fd: int) -> dict[str, object]:
    marker = PurePosixPath(".git")
    try:
        info = os.stat(marker, dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        return {"status": "unversioned"}
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError("Linked checkout requires separate review.")
    files, warnings = _inventory(fd)
    dirty = _git_dirty(fd, marker, files, not warnings)
    if dirty is None or warnings:
        raise ValueError("Unknown Git status.")
    try:
        index = _digest(_read(fd, marker / "index", _GIT_READ_LIMIT))
    except FileNotFoundError:
        index = None
    return {
        "status": "dirty" if dirty else "clean",
        "revision": _head_revision(fd, marker),
        "head": _digest(_read(fd, marker / "HEAD", 4096)),
        "index": index,
    }


def _inputs(fd: int, binding: _Binding, source: WorkspaceSource) -> dict[str, object]:
    path = PurePosixPath(source.path)
    blocked = {(s.device, s.inode) for s in binding.bindings.values()}
    items, _, _, _ = _scan(fd, blocked)
    if source.path not in items or items[source.path]["state"] != "metadata":
        raise ValueError("Source unavailable.")
    for ancestor in path.parents:
        if not ancestor.parts:
            continue
        with _directory(fd, ancestor.parts) as directory:
            for marker in (".git", ".obsidian"):
                try:
                    os.stat(marker, dir_fd=directory, follow_symlinks=False)
                except FileNotFoundError:
                    continue
                raise ValueError("Nested checkout or Vault requires separate review.")
    data, text = inspect_document(fd, path)
    labels = re.findall(r"(?im)^[ \t]*classification[ \t]*:(.*)$", text)
    if len(labels) > 1 or any(
        label.strip().casefold() not in {"public", "private"} for label in labels
    ):
        raise ValueError("Unresolved classification.")
    names = {name for name, info in items.items() if info["state"] == "metadata"}
    if links(path, text, names) != (0, 0):
        raise ValueError("Resolve document links first.")
    return {
        "source": source.model_dump(mode="json"),
        "source_sha256": _digest(data),
        "git": _git(fd),
        "git_scope": "selected-root-only",
        "link_check": "no unresolved simple local links",
    }


def _attach(
    binding: _Binding, project: str, artifact: BusinessArtifact, source: WorkspaceSource
) -> bytes:
    declaration = binding.model_dump(mode="json")
    sources = declaration["manifest"]["projects"][project].setdefault("canonical_sources", {})
    if artifact in sources or source.model_dump(mode="json") in sources.values():
        raise ValueError("A canonical owner already exists.")
    sources[artifact] = source.model_dump(mode="json")
    declaration["previous_digest"] = _digest(binding.bytes())
    return _Binding.model_validate(declaration).bytes()


def migrate(
    store: Path,
    workspace: str,
    project: str,
    root: str,
    artifact: BusinessArtifact,
    path: str,
    *,
    backup: bool,
    rollback: bool,
    approval: str | None,
) -> dict[str, object]:
    if backup and rollback:
        raise ValueError("Select one operation.")
    source = WorkspaceSource(root=root, path=path)
    location = owner_storage_location(store)
    with selected_root(store, workspace, project, root) as (binding, fd):
        owners = [
            name
            for name, p in binding.manifest.projects.items()
            if root in (*p.sources, *p.repositories)
        ]
        selected = Path(binding.bindings[root].path)
        if any(
            other != root and selected.is_relative_to(Path(source_root.path))
            for other, source_root in binding.bindings.items()
        ):
            raise ValueError("Overlapping parent ownership requires review.")
        if owners != [project]:
            raise ValueError("Resolve source ownership.")
        inputs = _inputs(fd, binding, source)
        key = _digest(_json_bytes([workspace, project, artifact, inputs]))
        archive = f"migration-{key}.backup"
        with storage._store_dir(store) as directory:
            saved = storage._read(directory, archive, workspace)
        if saved is None and not backup:
            raise ValueError("Prepare a matching backup first.")
        before = saved if saved is not None else binding.bytes()
        restored = _Binding.model_validate(decode_document(before, as_json=True))
        if (
            restored.bytes() != before
            or restored.store != binding.store
            or project not in restored.manifest.projects
        ):
            raise ValueError("Cannot restore this backup.")
        after = _attach(restored, project, artifact, source)
        if binding.bytes() not in (before, after):
            raise ValueError("The binding changed after backup.")
        required = len(before) + len(after) + 65536
        if max(len(before), len(after)) > storage._MAX_BYTES:
            raise ValueError("Binding exceeds store limits.")

    def verify() -> None:
        if shutil.disk_usage(location[0]).free < required:
            raise ValueError("Insufficient space to restore.")
        roots = {k: Path(v.path) for k, v in binding.bindings.items()}
        if _bind_roots(binding.manifest, roots, location, binding.bindings) != binding.bindings:
            raise ValueError("Root changed.")
        with _discovery_root(roots[root]) as fresh:
            info = os.fstat(fresh)
            bound = binding.bindings[root]
            if (info.st_dev, info.st_ino) != (bound.device, bound.inode) or _inputs(
                fresh, binding, source
            ) != inputs:
                raise ValueError("Source changed during migration.")
        with storage._store_dir(store) as directory:
            if storage._read(directory, archive, workspace) != saved:
                raise ValueError("Backup changed.")

    verify()
    operation = "backup" if backup else "rollback" if rollback else "attach"
    expected, desired = (after, before) if rollback else (before, after)
    body = {
        "schema_version": 1,
        "workspace": workspace,
        "project": project,
        "operation": operation,
        "artifact": artifact,
        **inputs,
        "archive": archive,
        "archive_sha256": _digest(storage._encode(workspace, before)),
        "destination": archive if backup else storage._name(workspace),
        "reason": "Preserve source paths and change only the reviewed business locator.",
        "preimage_sha256": _digest(storage._encode(workspace, expected)),
        "result_sha256": _digest(storage._encode(workspace, before if backup else desired)),
        "reverse": "retain backup" if backup else "attach" if rollback else "rollback",
        "dependencies": [] if backup else [archive],
        "required_free_bytes": required,
    }
    digest = _digest(_json_bytes(body))
    report: dict[str, object] = {**body, "digest": digest, "restore_verified": saved is not None}
    if approval is None:
        return report
    if approval != digest:
        raise ValueError("Review this exact change first.")
    if backup:
        with storage._store_dir(store, location) as directory:
            verify()
            if storage._read(directory, storage._name(workspace), workspace) != binding.bytes():
                raise ValueError("Workspace changed.")
            changed = _publish_registration(
                directory, storage._encode(workspace, before), name=archive
            )
            if storage._read(directory, archive, workspace) != before:
                raise ValueError("Backup verification failed.")
            report["restore_verified"] = True
    else:
        storage.write_binding(
            store, workspace, expected, desired, expected_location=location, verify_current=verify
        )
        changed = binding.bytes() != desired
    return {**report, "changed": changed}
