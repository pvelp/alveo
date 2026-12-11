"""Compile and apply a creation-only registration plan for the local owner."""

from __future__ import annotations

import fcntl
import hashlib
import hmac
import json
import os
import stat
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING
from uuid import uuid4

from alveo.bootstrap.discovery import DiscoveryReport, Evidence, discover_project
from alveo.config import BootstrapManifest
from alveo.config.loader import _json_mapping, _reject_json_constant
from alveo.storage._atomic import rename_no_replace

if TYPE_CHECKING:
    from collections.abc import Iterator


_DIRECTORY = ".alveo"
_OWNER = "alveo"
_LEGACY_DIRECTORY = ".agentfactory"
_LEGACY_OWNER = "agentfactory"
_PROJECT = "project.json"
_MAX_MANAGED_SIZE = 2 * 1024 * 1024
_DIR_FLAGS = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
type _FileVersion = tuple[int, int, int]


class BootstrapError(ValueError):
    """The bootstrap plan cannot be compiled or safely applied."""


@dataclass(frozen=True)
class RestoreSource:
    name: str
    version: _FileVersion


@dataclass(frozen=True)
class LegacyRegistration:
    version: _FileVersion
    sha256: str


@dataclass(frozen=True)
class BootstrapPlan:
    root: Path
    root_identity: tuple[int, int]
    provider: str
    observed_providers: tuple[str, ...]
    provider_inventory_complete: bool
    provider_evidence: tuple[Evidence, ...]
    provider_selection: str
    provider_details: bytes
    proposed_artifacts: tuple[str, ...]
    lifecycle: str
    content: bytes
    needs_create: bool
    managed_version: _FileVersion | None
    restore_source: RestoreSource | None = None
    legacy_source: LegacyRegistration | None = None

    def to_dict(self) -> dict[str, object]:
        result: dict[str, object] = {
            "root": str(self.root),
            "provider": self.provider,
            "observed_providers": self.observed_providers,
            "provider_inventory_complete": self.provider_inventory_complete,
            "canonical_adoption": {
                "selection": self.provider_selection,
                "provider_evidence": [item.to_dict() for item in self.provider_evidence],
                "provider_details": json.loads(self.provider_details),
                "review_proposals": [
                    {"kind": kind, "status": "requires-owner-review"}
                    for kind in self.proposed_artifacts
                ],
            },
            "lifecycle": self.lifecycle,
            "changes": [
                {
                    "operation": "create",
                    "path": f"{_DIRECTORY}/{_PROJECT}",
                    "content": self.content.decode("utf-8"),
                }
            ]
            if self.needs_create
            else [],
        }
        if self.legacy_source is not None:
            result["migration_source"] = {
                "path": f"{_LEGACY_DIRECTORY}/{_PROJECT}",
                "sha256": self.legacy_source.sha256,
            }
        digest_input = _json_bytes(
            {
                "root_identity": self.root_identity,
                "managed_version": self.managed_version,
                "restore_source": (self.restore_source.name, self.restore_source.version)
                if self.restore_source
                else None,
                **(
                    {"legacy_version": self.legacy_source.version}
                    if self.legacy_source is not None
                    else {}
                ),
                "plan": result,
            }
        )
        return {**result, "digest": hashlib.sha256(digest_input).hexdigest()}


def _json_bytes(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


@contextmanager
def _project_root(root: Path) -> Iterator[int]:
    try:
        fd = os.open(root, _DIR_FLAGS)
    except OSError as exc:
        raise BootstrapError("Project root must be an accessible directory.") from exc
    try:
        yield fd
    finally:
        os.close(fd)


def _identity(fd: int) -> tuple[int, int]:
    info = os.fstat(fd)
    return (info.st_dev, info.st_ino)


@contextmanager
def _lock_project(root: Path) -> Iterator[int]:
    with _project_root(root) as fd:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield fd


def _directory_version(fd: int | None) -> _FileVersion | None:
    if fd is None:
        return None
    info = os.fstat(fd)
    return (info.st_dev, info.st_ino, info.st_ctime_ns)


def _require_managed_owner(fd: int) -> None:
    info = os.fstat(fd)
    if info.st_uid != os.geteuid() or info.st_mode & 0o022:
        raise BootstrapError("The managed directory must be writable only by its owner.")


def _open_managed(root_fd: int, name: str = _DIRECTORY) -> int | None:
    try:
        return os.open(name, _DIR_FLAGS, dir_fd=root_fd)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise BootstrapError("Managed directory is unavailable or is a symbolic link.") from exc


def _read_managed_file(
    managed_fd: int, name: str = _PROJECT, *, private: bool = False
) -> tuple[bytes | None, _FileVersion | None]:
    if not name or Path(name).name != name or name == "..":
        raise BootstrapError("Expected the name of a managed project file.")
    try:
        fd = os.open(
            name,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
            dir_fd=managed_fd,
        )
    except FileNotFoundError:
        return None, None
    except OSError as exc:
        raise BootstrapError("Conflict at the managed project file.") from exc
    try:
        before = os.fstat(fd)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != os.geteuid()
            or before.st_mode & (0o077 if private else 0o022)
            or before.st_nlink != 1
            or before.st_size > _MAX_MANAGED_SIZE
        ):
            raise BootstrapError("Conflict at the managed project file.")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            data = stream.read(_MAX_MANAGED_SIZE + 1)
        after = os.fstat(fd)
    finally:
        os.close(fd)
    if len(data) > _MAX_MANAGED_SIZE or before.st_ctime_ns != after.st_ctime_ns:
        raise BootstrapError("Conflict at the managed project file.")
    return data, (after.st_dev, after.st_ino, after.st_ctime_ns)


def _select_provider(configured: str, providers: tuple[str, ...], software: bool) -> str:
    if len(providers) > 1 and configured == "auto":
        raise BootstrapError(
            "More than one specification provider was found. Select one in the manifest."
        )
    if configured != "auto":
        if providers and configured not in providers:
            raise BootstrapError("Requested provider conflicts with existing project artifacts.")
        return configured
    return providers[0] if providers else ("spec-kit" if software else "none")


def _provider_evidence(report: DiscoveryReport, provider: str) -> tuple[Evidence, ...]:
    return tuple(
        item
        for item in report.evidence
        if item.workspace == "." and item.kind == f"{provider}-artifact"
    )


def _provider_details(root: Path, provider: str, evidence: tuple[Evidence, ...]) -> bytes:
    from alveo.providers.specs import read_alternate_context, read_speckit_capabilities

    if evidence or provider == "none":
        try:
            if provider == "spec-kit":
                return _json_bytes(read_speckit_capabilities(root).to_dict())
            observed = read_alternate_context(root, provider)
            context = observed.to_dict()
            details = {
                key: context[key]
                for key in ("provider_root", "version", "version_source", "capabilities")
            }
            for artifact in observed.artifacts:
                if artifact.kind == "canonical-manifest":
                    details["manifest_sha256"] = artifact.sha256
                    break
            return _json_bytes(details)
        except (OSError, ValueError):
            reason = "unavailable"
    else:
        reason = "not-observed"
    return _json_bytes({"version": None, "execution": "unverified", "metadata": reason})


def _review_proposals(
    provider: str, evidence: tuple[Evidence, ...], complete: bool
) -> tuple[str, ...]:
    if provider == "none":
        return ()
    if not complete:
        return ("provider-inventory",)
    paths = {PurePosixPath(item.path) for item in evidence}
    proposals = []
    if provider == "spec-kit" and PurePosixPath(".specify/memory/constitution.md") not in paths:
        proposals.append("constitution")
    if provider == "spec-kit" and not any(path.name == "spec.md" for path in paths):
        proposals.append("specification")
    if provider != "spec-kit" and not evidence:
        proposals.append("provider-configuration")
    return tuple(proposals)


def _resolve_root(root: Path) -> Path:
    root = root.absolute()
    if root.is_symlink():
        raise BootstrapError("Project root must not be a symbolic link.")
    return root.resolve(strict=True)


def _read_registration(
    root_fd: int, *, legacy: bool = False
) -> tuple[bytes | None, _FileVersion | None]:
    managed_fd = _open_managed(root_fd, _LEGACY_DIRECTORY if legacy else _DIRECTORY)
    if managed_fd is None:
        return None, None
    try:
        _require_managed_owner(managed_fd)
        return _read_managed_file(managed_fd, private=legacy)
    finally:
        os.close(managed_fd)


def registration_status(root: Path) -> dict[str, object]:
    root = _resolve_root(root)
    with _project_root(root) as root_fd:
        current, version = _read_registration(root_fd)
    report: dict[str, object] = {"root": str(root), "status": "unregistered"}
    if current is None:
        return report
    manifest, provider, provider_at_adoption = _decode_registration(current)
    return {
        **report,
        "status": "registered",
        "project_id": manifest.project.id,
        "project_kind": manifest.project.kind,
        "team_mode": manifest.team.mode,
        "requires_independent_review": manifest.quality is not None,
        "provider": provider,
        "provider_at_adoption": provider_at_adoption,
        "lifecycle": manifest.workflow.default,
        "registration_sha256": hashlib.sha256(current).hexdigest(),
        "registration_instance": hashlib.sha256(_json_bytes(version)).hexdigest(),
    }


def registered_manifest(root: Path) -> tuple[BootstrapManifest, str, str]:
    """Return the owner-selected manifest, provider and exact registration digest."""
    with _project_root(_resolve_root(root)) as root_fd:
        current, _ = _read_registration(root_fd)
    if current is None:
        raise BootstrapError("Project references require an owner-approved registration.")
    manifest, provider, _ = _decode_registration(current)
    return manifest, provider, hashlib.sha256(current).hexdigest()


def _decode_registration(
    current: bytes, *, owner: str = _OWNER
) -> tuple[BootstrapManifest, str, dict[str, object] | None]:
    try:
        data = json.loads(
            current, object_pairs_hook=_json_mapping, parse_constant=_reject_json_constant
        )
        if (
            type(data.get("schema_version")) is not int
            or data["schema_version"] != 1
            or data.get("owner") != owner
        ):
            raise ValueError
        manifest = BootstrapManifest.model_validate(data["manifest"])
        provider = _select_provider(
            manifest.specification.provider,
            (data["provider"],),
            manifest.project.kind == "software",
        )
        if provider not in {"spec-kit", "openspec", "cc-sdd", "native", "none"}:
            raise ValueError
        if provider == "none" and manifest.specification.required:
            raise ValueError
        manifest.specification.check_canonical_owner(provider)
        if data["lifecycle"] != manifest.workflow.default:
            raise ValueError
        provider_at_adoption = data.get("provider_at_adoption")
        if provider_at_adoption is not None and not isinstance(provider_at_adoption, dict):
            raise ValueError
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError) as exc:
        raise BootstrapError("The managed registration is invalid.") from exc
    return manifest, provider, provider_at_adoption


def _registration_content(
    manifest: BootstrapManifest,
    provider: str,
    provider_at_adoption: dict[str, object] | None,
    *,
    owner: str = _OWNER,
) -> bytes:
    data: dict[str, object] = {
        "schema_version": 1,
        "owner": owner,
        "manifest": manifest.model_dump(mode="json", exclude_none=True),
        "provider": provider,
        "lifecycle": manifest.workflow.default,
    }
    if provider_at_adoption is not None:
        data["provider_at_adoption"] = provider_at_adoption
    return _json_bytes(data)


def compile_plan(manifest: BootstrapManifest, root: Path) -> BootstrapPlan:
    from alveo.providers.specs._inspection import local_path

    for path in (manifest.specification.canonical_links or {}).values():
        local_path(path, "project link")
    if len(manifest.project.roots) != 1 or Path(manifest.project.roots[0]) != Path("."):
        raise BootstrapError("Setup currently requires project.roots to contain only '.'.")
    root = _resolve_root(root)
    discovery = discover_project(root)
    providers = discovery.root_providers
    complete = discovery.provider_inventory_complete
    with _project_root(root) as root_fd:
        identity = _identity(root_fd)
        managed_fd = _open_managed(root_fd)
        managed_version = _directory_version(managed_fd)
        if managed_fd is None:
            current = None
        else:
            try:
                _require_managed_owner(managed_fd)
                current, _ = _read_managed_file(managed_fd)
            finally:
                os.close(managed_fd)
    if current is not None:
        try:
            existing, provider, provider_at_adoption = _decode_registration(current)
        except BootstrapError:
            raise BootstrapError(
                "Conflict at .alveo/project.json. The file was preserved."
            ) from None
        if existing != manifest:
            raise BootstrapError("Conflict at .alveo/project.json. The file was preserved.")
        selection = "registration"
    else:
        provider_at_adoption = None
        configured = manifest.specification.provider
        if not complete and configured == "auto":
            raise BootstrapError(
                "Provider discovery was incomplete. Select a provider in the manifest."
            )
        provider = _select_provider(configured, providers, manifest.project.kind == "software")
        if configured != "auto":
            selection = "manifest"
        else:
            selection = "discovered" if providers else "default"
    if provider == "none" and manifest.specification.required:
        raise BootstrapError("This manifest requires a specification provider.")
    manifest.specification.check_canonical_owner(provider)
    evidence = _provider_evidence(discovery, provider)
    details = _provider_details(root, provider, evidence)
    if current is None and evidence:
        provider_at_adoption = json.loads(details)
    data = _registration_content(manifest, provider, provider_at_adoption)
    if len(data) > _MAX_MANAGED_SIZE:
        raise BootstrapError("Managed registration exceeds the size limit.")
    if current is not None and current != data:
        raise BootstrapError("Conflict at .alveo/project.json. The file was preserved.")
    return BootstrapPlan(
        root=root,
        root_identity=identity,
        provider=provider,
        observed_providers=providers,
        provider_inventory_complete=complete,
        provider_evidence=evidence,
        provider_selection=selection,
        provider_details=details,
        proposed_artifacts=_review_proposals(provider, evidence, complete),
        lifecycle=manifest.workflow.default,
        content=data,
        needs_create=current is None,
        managed_version=managed_version,
    )


def _publish_registration(managed_fd: int, content: bytes) -> bool:
    pending = f".project-{uuid4().hex}.tmp"
    fd = os.open(
        pending,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
        0o600,
        dir_fd=managed_fd,
    )
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            rename_no_replace(managed_fd, pending, managed_fd, _PROJECT)
        except FileExistsError as exc:
            if _read_managed_file(managed_fd)[0] == content:
                return False
            raise BootstrapError(
                "Conflict at .alveo/project.json. The file was preserved."
            ) from exc
    finally:
        with suppress(FileNotFoundError):
            os.unlink(pending, dir_fd=managed_fd)
    os.fsync(managed_fd)
    return True


def apply_plan(plan: BootstrapPlan, approved_digest: str) -> bool:
    if plan.needs_create and (
        not approved_digest.isascii()
        or not hmac.compare_digest(str(plan.to_dict()["digest"]), approved_digest)
    ):
        raise BootstrapError("Approval does not match the current setup plan.")
    with _lock_project(plan.root) as root_fd:
        if _identity(root_fd) != plan.root_identity:
            raise BootstrapError("Project root changed after preview.")
        legacy = plan.legacy_source
        if legacy is not None:
            source, version = _read_registration(root_fd, legacy=True)
            if (
                source is None
                or version != legacy.version
                or hashlib.sha256(source).hexdigest() != legacy.sha256
            ):
                raise BootstrapError("The legacy registration changed after preview.")
        discovery = discover_project(plan.root)
        evidence = _provider_evidence(discovery, plan.provider)
        if (
            discovery.root_providers != plan.observed_providers
            or discovery.provider_inventory_complete != plan.provider_inventory_complete
            or evidence != plan.provider_evidence
            or _provider_details(plan.root, plan.provider, evidence) != plan.provider_details
        ):
            raise BootstrapError("Specification provider discovery changed after preview.")
        managed_fd = _open_managed(root_fd)
        if managed_fd is None and plan.needs_create:
            if plan.managed_version is not None:
                raise BootstrapError("Registration changed after preview.")
            try:
                os.mkdir(_DIRECTORY, mode=0o700, dir_fd=root_fd)
            except FileExistsError as exc:
                raise BootstrapError("Managed directory changed after preview.") from exc
            os.fsync(root_fd)
            managed_fd = _open_managed(root_fd)
            created = True
        else:
            created = False
        if managed_fd is None:
            raise BootstrapError("Registration changed after preview.")
        try:
            _require_managed_owner(managed_fd)
            if plan.restore_source is not None:
                archive, version = _read_managed_file(
                    managed_fd, plan.restore_source.name, private=True
                )
                if version != plan.restore_source.version or archive != plan.content:
                    raise BootstrapError("The detached registration archive changed after preview.")
            current, _ = _read_managed_file(managed_fd)
            if current == plan.content:
                return False
            if (
                current is not None
                or not plan.needs_create
                or (not created and _directory_version(managed_fd) != plan.managed_version)
            ):
                raise BootstrapError("Registration changed after preview.")
            return _publish_registration(managed_fd, plan.content)
        finally:
            os.close(managed_fd)
