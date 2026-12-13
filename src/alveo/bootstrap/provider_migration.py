"""Reviewed in-place Spec Kit to native handoff for an already staged reference map."""

import hashlib
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import Literal, cast
from uuid import uuid4

from alveo.bootstrap.apply import AdoptionLock
from alveo.bootstrap.discovery import DEFAULT_NATIVE_MANIFEST, _directory, _read
from alveo.bootstrap.project import (
    _MAX_MANAGED_SIZE,
    _PROJECT,
    BootstrapError,
    _decode_registration,
    _identity,
    _json_bytes,
    _lock_project,
    _open_managed,
    _publish_registration,
    _read_managed_file,
    _registration_content,
    _require_managed_owner,
    _resolve_root,
    _stored_lock,
)
from alveo.config import BootstrapManifest
from alveo.config.models import NATIVE_PROJECT_LINKS, ConfigModel
from alveo.context.feature import _digest
from alveo.context.project import project_references
from alveo.knowledge.queries import _REQUIREMENT
from alveo.providers.specs.alternate import read_alternate_context
from alveo.providers.specs.speckit import _task_lines, list_speckit_tasks, read_speckit_context


class FeatureMap(ConfigModel):
    source: str
    target: str
    requirements: tuple[str, ...]
    tasks: tuple[tuple[str, bool], ...]


class Migration(ConfigModel):
    schema_version: Literal[1] = 1
    root: Path
    directory: tuple[int, int]
    instance: tuple[int, int, int]
    before: str
    after: str
    features: tuple[FeatureMap, ...]
    artifacts: tuple[tuple[str, str], ...]

    @property
    def digest(self) -> str:
        return _digest(self.model_dump(mode="json"))

    @property
    def archive(self) -> str:
        return f"provider-{self.digest}.original.json"

    @property
    def approval(self) -> str:
        return _digest(["spec-kit-to-native", self.digest, self.archive])


@contextmanager
def _managed(root: Path) -> Iterator[int]:
    with _lock_project(root) as project:
        fd = _open_managed(project)
        if fd is None:
            raise BootstrapError("A registered project is required.")
        try:
            _require_managed_owner(fd)
            yield fd
        finally:
            os.close(fd)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _inventory(root: Path) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    target = read_alternate_context(root, "native")
    if (
        target.version_source != DEFAULT_NATIVE_MANIFEST
        or target.missing_artifacts
        or not 1 <= len(target.catalog) <= 64
    ):
        raise BootstrapError("A complete, bounded native map is required.")
    project = {ref.kind: ref.path for ref in target.artifacts if ref.kind != "canonical-manifest"}
    artifacts = {ref.path: ref.sha256 for ref in target.artifacts}
    mapping = {}
    for item in target.catalog:
        selected = read_alternate_context(root, "native", item.id)
        if selected.missing_artifacts:
            raise BootstrapError("Incomplete native map.")
        source = PurePosixPath(item.path).parent.as_posix()
        if source in mapping:
            raise BootstrapError("Ambiguous feature identity.")
        mapping[source] = item.id
        old = read_speckit_context(root, source)
        original = {ref.kind: (ref.path, ref.sha256) for ref in old.artifacts}
        new = {
            ref.kind: (ref.path, ref.sha256)
            for ref in selected.artifacts
            if ref.authority == "change" or ref.kind == "constitution"
        }
        if original != new:
            raise BootstrapError("Feature map would change authored paths or bytes.")
        for ref in selected.artifacts:
            if artifacts.setdefault(ref.path, ref.sha256) != ref.sha256:
                raise BootstrapError("Native map changed during inspection.")
    return project, mapping, artifacts


def _feature(root: Path, source: str, target: str, artifacts: dict[str, str]) -> FeatureMap:
    spec = PurePosixPath(source) / "spec.md"
    with _directory(None, root.parts[1:]) as fd:
        data = _read(fd, spec, 1024 * 1024)
    requirements = tuple(
        match[1]
        for line in _task_lines(data.decode("utf-8-sig"))
        if (match := _REQUIREMENT.fullmatch(line))
    )
    if _sha(data) != artifacts[str(spec)] or len(set(requirements)) != len(requirements):
        raise BootstrapError("Unstable or ambiguous requirement mapping.")
    tasks: tuple[tuple[str, bool], ...] = ()
    if (digest := artifacts.get(f"{source}/tasks.md")) is not None:
        snapshot = list_speckit_tasks(root, source)
        if snapshot.sha256 != digest:
            raise BootstrapError("Task mapping changed during inspection.")
        tasks = tuple((item.id, item.completed) for item in snapshot.tasks)
    return FeatureMap(source=source, target=target, requirements=requirements, tasks=tasks)


def _compile(root: Path, fd: int) -> tuple[Migration, bytes, bytes]:
    raw, instance = _read_managed_file(fd, private=True)
    if raw is None or instance is None:
        raise BootstrapError("An owner-managed registration is required.")
    manifest, source, details = _decode_registration(raw)
    lock = _stored_lock(raw)
    if source != "spec-kit" or raw != _registration_content(manifest, source, details, lock=lock):
        raise BootstrapError("Select an intact Spec Kit registration.")
    view = project_references(root)
    project, mapping, artifacts = _inventory(root)
    links = cast(dict[str, dict[str, str]], view["links"])
    required = {
        key: item["path"]
        for key, item in links.items()
        if key in NATIVE_PROJECT_LINKS and item["state"] == "current"
    }
    if (
        (set(manifest.specification.canonical_links or {}) & NATIVE_PROJECT_LINKS) - set(project)
        or project != required
        or set(mapping) != set(cast(list[str], view["features"]))
        or any(links[key]["sha256"] != artifacts[path] for key, path in project.items())
    ):
        raise BootstrapError("All canonical project and feature links must be preserved.")
    features = tuple(
        _feature(root, path, target, artifacts) for path, target in sorted(mapping.items())
    )
    config = manifest.model_dump(mode="json", exclude_none=True)
    spec = config["specification"]
    spec["provider"] = "native"
    if "canonical_links" in spec:
        spec["canonical_links"] = {
            k: v for k, v in spec["canonical_links"].items() if k not in NATIVE_PROJECT_LINKS
        }
    native = BootstrapManifest.model_validate(config)
    adoption = AdoptionLock(
        manifest_sha256=_sha(_json_bytes(config)),
        canonical_sha256=artifacts,
        packaged_team_sha256=lock.packaged_team_sha256 if lock else None,
    )
    observed = read_alternate_context(root, "native").to_dict()
    target_details = {
        k: observed[k] for k in ("provider_root", "version", "version_source", "capabilities")
    }
    target_details["manifest_sha256"] = artifacts[DEFAULT_NATIVE_MANIFEST]
    content = _registration_content(native, "native", target_details, lock=adoption)
    _decode_registration(content)
    plan = Migration(
        root=root,
        directory=_identity(fd),
        instance=instance,
        before=_sha(raw),
        after=_sha(content),
        features=features,
        artifacts=tuple(sorted(artifacts.items())),
    )
    if max(len(content), len(plan.model_dump_json().encode())) > _MAX_MANAGED_SIZE:
        raise BootstrapError("Provider migration exceeds the registration limit.")
    return plan, raw, content


def preview(root: Path) -> Migration:
    root = _resolve_root(root)
    with _managed(root) as fd:
        return _compile(root, fd)[0]


def _saved(fd: int, root: Path, digest: str) -> tuple[Migration, bytes]:
    if not re.fullmatch("[0-9a-f]{64}", digest):
        raise BootstrapError("A reviewed migration digest is required.")
    data, _ = _read_managed_file(fd, f"provider-{digest}.plan.json", private=True)
    if not data:
        raise BootstrapError("Missing reviewed migration.")
    plan = Migration.model_validate_json(data)
    if plan.digest != digest or plan.root != root or plan.directory != _identity(fd):
        raise BootstrapError("Migration scope changed.")
    raw, _ = _read_managed_file(fd, plan.archive, private=True)
    if not raw or _sha(raw) != plan.before or _decode_registration(raw)[1] != "spec-kit":
        raise BootstrapError("Registration backup failed verification.")
    return plan, raw


def load(root: Path, digest: str) -> Migration:
    root = _resolve_root(root)
    with _managed(root) as fd:
        return _saved(fd, root, digest)[0]


def backup(plan: Migration, reviewed_digest: str) -> None:
    with _managed(plan.root) as fd:
        current, raw, _ = _compile(plan.root, fd)
        if reviewed_digest != plan.digest or current != plan:
            raise BootstrapError("Reviewed migration is stale.")
        _publish_registration(fd, raw, name=plan.archive)
        _publish_registration(
            fd, plan.model_dump_json().encode(), name=f"provider-{plan.digest}.plan.json"
        )
        _saved(fd, plan.root, plan.digest)


def _swap(fd: int, expected: bytes, instance: tuple[int, int, int], replacement: bytes) -> None:
    # Only the private ALVEO registration follows the bootstrap writer lock.
    # Editor-owned sources stay in place, including the staged native manifest.
    staged = f".provider-{uuid4().hex}.tmp"
    _publish_registration(fd, replacement, name=staged)
    check, _ = _read_managed_file(fd, staged, private=True)
    if check != replacement or _read_managed_file(fd, private=True) != (expected, instance):
        raise BootstrapError("Registration changed before handoff.")
    os.replace(staged, _PROJECT, src_dir_fd=fd, dst_dir_fd=fd)
    os.fsync(fd)
    if _read_managed_file(fd, private=True)[0] != replacement:
        raise BootstrapError("Verify the interrupted registration handoff.")


def apply(plan: Migration, approval: str) -> bool:
    """Commit exactly one reviewed transfer. Retry inspects the existing postimage."""
    if approval != plan.approval:
        raise BootstrapError("Separate handoff approval is required.")
    with _managed(plan.root) as fd:
        _, backup_bytes = _saved(fd, plan.root, plan.digest)
        current, _ = _read_managed_file(fd, private=True)
        changed = current == backup_bytes
        if changed:
            reviewed, _, replacement = _compile(plan.root, fd)
            if reviewed != plan:
                raise BootstrapError("Migration inputs changed after review.")
            _swap(fd, backup_bytes, plan.instance, replacement)
        result, _ = _read_managed_file(fd, private=True)
        if (
            not result
            or _sha(result) != plan.after
            or _decode_registration(result)[1] != "native"
            or _inventory(plan.root)[2] != dict(plan.artifacts)
        ):
            raise BootstrapError("Provider integrity check failed. Review rollback.")
        return changed


def _rollback(fd: int, plan: Migration, approval: str | None) -> str:
    _, original = _saved(fd, plan.root, plan.digest)
    current, instance = _read_managed_file(fd, private=True)
    if not current or not instance or _sha(current) != plan.after:
        raise BootstrapError("Rollback requires the exact migrated registration.")
    digest = _digest(["rollback", plan.digest, instance])
    if approval is not None:
        if approval != digest:
            raise BootstrapError("Separate rollback approval is required.")
        _swap(fd, current, instance, original)
    return digest


def rollback_digest(plan: Migration) -> str:
    with _managed(plan.root) as fd:
        return _rollback(fd, plan, None)


def rollback(plan: Migration, approval: str) -> None:
    with _managed(plan.root) as fd:
        _rollback(fd, plan, approval)
