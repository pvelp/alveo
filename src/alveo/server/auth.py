"""Owner-provisioned project bindings and bounded sidecar authentication."""

import hashlib
import hmac
import json
import os
import re
import stat
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, Field, StringConstraints, model_validator

from alveo.bootstrap.discovery import _directory
from alveo.bootstrap.project import registration_status
from alveo.config.loader import _json_mapping, _reject_json_constant
from alveo.config.models import ConfigModel, StableId
from alveo.domain.roles import SchemaV1
from alveo.providers.runtimes.openbot import Registration
from alveo.storage import StorageLocation, owner_storage_location

type Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
_BEARER = re.compile(r"Bearer ([A-Za-z0-9_-]{43,128})", re.IGNORECASE | re.ASCII)


class ServiceError(ValueError):
    """Public, bounded service error without private details."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


class ProjectConfig(ConfigModel):
    tenant: StableId
    project: StableId
    root: Path
    store: Path


class Confirmation(ConfigModel):
    approval_id: Digest
    confirm_plan: Digest
    decision: Literal["approve", "reject"]


class TokenConfig(ConfigModel):
    id: StableId
    token_sha256: Digest = Field(repr=False)
    tenant: StableId
    projects: Annotated[tuple[StableId, ...], Field(min_length=1, max_length=32)]
    role: Literal["reader", "operator"]
    expires_at: AwareDatetime
    mcp_confirmation: Confirmation | None = None
    openbot: Registration | None = None

    @model_validator(mode="after")
    def bot_scope(self) -> Self:
        if self.openbot and (self.role != "reader" or len(self.projects) != 1):
            raise ValueError("An OpenBot key may observe only one project.")
        return self


class SidecarConfig(ConfigModel):
    schema_version: SchemaV1
    cursor_key_file: Path
    projects: Annotated[tuple[ProjectConfig, ...], Field(min_length=1, max_length=32)]
    tokens: Annotated[tuple[TokenConfig, ...], Field(min_length=1, max_length=128)]
    requests_per_minute: Annotated[int, Field(ge=1, le=600)] = 120

    @model_validator(mode="after")
    def unique_grants(self) -> Self:
        projects = {(entry.tenant, entry.project) for entry in self.projects}
        if len(projects) != len(self.projects):
            raise ValueError("Duplicate project route.")
        if len({entry.id for entry in self.tokens}) != len(self.tokens):
            raise ValueError("Duplicate token ID.")
        if len({entry.token_sha256 for entry in self.tokens}) != len(self.tokens):
            raise ValueError("Duplicate token fingerprint.")
        if any(
            (entry.tenant, key) not in projects for entry in self.tokens for key in entry.projects
        ):
            raise ValueError("Unknown project in token grant.")
        if any(t.mcp_confirmation and t.role != "operator" for t in self.tokens):
            raise ValueError("Only a scoped operator can confirm a run plan.")
        return self


def _read_private(path: Path, limit: int) -> bytes:
    if not path.is_absolute() or ".." in path.parts or path == path.parent:
        raise ValueError("Select an absolute path for the owner-private sidecar file.")
    with _directory(None, path.parent.parts[1:]) as dir_fd:
        descriptor = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
        try:
            info = os.fstat(descriptor)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.geteuid()
                or info.st_mode & 0o077
                or info.st_nlink != 1
                or info.st_size > limit
            ):
                raise ValueError("Sidecar configuration and keys must be owner-private files.")
            with os.fdopen(descriptor, "rb", closefd=False) as stream:
                data = stream.read(limit + 1)
            if len(data) > limit:
                raise ValueError("The sidecar file exceeds its configured limit.")
            return data
        finally:
            os.close(descriptor)


def load_sidecar_config(path: Path) -> SidecarConfig:
    try:
        text = _read_private(path.absolute(), 128 * 1024).decode("utf-8")
        json.loads(text, object_pairs_hook=_json_mapping, parse_constant=_reject_json_constant)
        return SidecarConfig.model_validate_json(text)
    except (OSError, ValueError, RecursionError):
        raise ValueError("Cannot load a valid owner-private sidecar configuration.") from None


def load_cursor_key(path: Path) -> bytes:
    try:
        encoded = _read_private(path, 65).decode("ascii").removesuffix("\n")
        if re.fullmatch(r"[a-f0-9]{64}", encoded) is None:
            raise ValueError("Invalid cursor key.")
        return bytes.fromhex(encoded)
    except (OSError, ValueError):
        message = "The owner-private cursor key must contain 32 random hex-encoded bytes."
        raise ValueError(message) from None


@dataclass(frozen=True, slots=True)
class BoundProject:
    tenant: str
    project: str
    root: Path
    root_identity: tuple[int, int]
    registration_instance: str
    journal: StorageLocation

    def recheck(self) -> None:
        try:
            if (
                _root_identity(self.root) != self.root_identity
                or owner_storage_location(self.journal[0]) != self.journal
            ):
                raise ValueError("Workspace or journal changed.")
            if _validate_registration(self.root, self.project) != self.registration_instance:
                raise ValueError("The active registration changed.")
        except (OSError, ValueError):
            message = "The project binding changed. Restart after owner review."
            raise ServiceError(409, message) from None


def _root_identity(root: Path) -> tuple[int, int]:
    with _directory(None, root.parts[1:]) as fd:
        info = os.fstat(fd)
    return info.st_dev, info.st_ino


def _validate_registration(root: Path, project_id: str) -> str:
    registration = registration_status(root)
    instance = registration.get("registration_instance")
    if (
        registration.get("status") != "registered"
        or registration.get("project_id") != project_id
        or registration.get("provider") != "spec-kit"
        or not isinstance(instance, str)
    ):
        raise ValueError("A sidecar project needs a matching registered Spec Kit project.")
    return instance


def bind_projects(config: SidecarConfig) -> dict[tuple[str, str], BoundProject]:
    result: dict[tuple[str, str], BoundProject] = {}
    for entry in config.projects:
        if (
            not entry.root.is_absolute()
            or not entry.store.is_absolute()
            or ".." in entry.root.parts
        ):
            raise ValueError("Sidecar bindings require absolute workspace and journal directories.")
        registration_instance = _validate_registration(entry.root, entry.project)
        root = entry.root.resolve(strict=True)
        project = BoundProject(
            entry.tenant,
            entry.project,
            root,
            _root_identity(root),
            registration_instance,
            owner_storage_location(entry.store),
        )
        for existing in result.values():
            if (
                existing.root_identity == project.root_identity
                or root.is_relative_to(existing.root)
                or existing.root.is_relative_to(root)
                or existing.journal[1] == project.journal[1]
                or existing.journal[0].is_relative_to(root)
                or project.journal[0].is_relative_to(existing.root)
            ):
                raise ValueError("Sidecar project and journal bindings must be disjoint.")
        if project.journal[0].is_relative_to(root):
            raise ValueError("Place the sidecar journal outside the project workspace.")
        result[entry.tenant, entry.project] = project
    return result


class Authenticator:
    def __init__(
        self,
        config: SidecarConfig,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        timer: Callable[[], float] = monotonic,
    ) -> None:
        self._tokens = tuple((bytes.fromhex(entry.token_sha256), entry) for entry in config.tokens)
        self._max_requests = config.requests_per_minute
        self._clock = clock
        self._timer = timer
        self._rates: dict[str, tuple[int, int]] = {}
        self._lock = Lock()

    def authenticate(self, headers: Sequence[str], *, ag_ui: bool = False) -> TokenConfig:
        match = _BEARER.fullmatch(headers[0]) if len(headers) == 1 else None
        if match is None:
            raise ServiceError(401, "A valid bearer token is required.")
        digest = hashlib.sha256(match[1].encode("ascii")).digest()
        found = None
        for expected, token in self._tokens:
            if hmac.compare_digest(digest, expected):
                found = token
        if found is None or self._clock() >= found.expires_at:
            raise ServiceError(401, "A valid bearer token is required.")
        if found.openbot and not ag_ui:
            raise ServiceError(403, "This key is restricted to OpenBot observation.")
        minute = int(self._timer() // 60)
        with self._lock:
            epoch, hits = self._rates.get(found.id, (minute, 0))
            if epoch != minute:
                hits = 0
            if hits >= self._max_requests:
                raise ServiceError(429, "Request limit exceeded.")
            self._rates[found.id] = (minute, hits + 1)
        return found
