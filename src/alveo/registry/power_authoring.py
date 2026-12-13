"""Local Power authoring with explicit reviewed assets and an independent trust boundary."""

import hashlib
import os
import re
import shutil
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import Annotated, Self, cast
from unicodedata import normalize
from uuid import uuid4

from pydantic import Field, model_validator

from alveo.bootstrap.discovery import _directory
from alveo.config.models import ConfigModel, StableId
from alveo.domain.roles import SchemaV1
from alveo.domain.skills import ComponentKind, PowerManifest
from alveo.learning.sanitize import _CREDENTIAL, _QUOTED_CREDENTIAL
from alveo.security.intake import (
    _MAX_ARCHIVE,
    _MAX_FILE,
    _MAX_MEMBERS,
    BundleFile,
    BundleLock,
    IntakeTrust,
    PackageProvenance,
    _destination,
    _publish,
    _relative,
    _unpack,
)
from alveo.storage._atomic import rename_no_replace

from ._local import (
    MANIFEST_LIMIT,
    RegistryError,
    decode_definition,
    open_registry_file,
    open_registry_root,
    read_bounded,
    resource_path,
)
from .lifecycle import (
    BundleInputs,
    LockedEntry,
    RegistryLifecycle,
    _digest,
    _encoded,
    _from_event,
    _Index,
    _resolve_entry,
)
from .portable import _archive
from .powers import ComponentKey, PowerResolution, resolve_power_graph
from .resolution import (
    CatalogSource,
    RegistryAudience,
    ResourcePin,
    RevisionPin,
    resolve_local_registry,
)

_AUTHORED = "power-authoring.json"
_INDEX = "catalog-index.json"
_ARCHIVE = "bundle.tar"
_LOCK = "bundle.lock.json"
_RESERVED = {_AUTHORED, _INDEX}
_AUDIENCE = RegistryAudience(tenant="local", project="authoring", user="owner")
_NOTICE = re.compile(r"(?i)^(?:licen[cs]e|copying|notice)(?:$|[._-])")
_SECRET_PATH = re.compile(
    r"(?i)(?:^|[/._-])(?:env|secret[s]?|credential[s]?|keychain|id_rsa)(?=$|[/._-])"
)
_APPROVAL = re.compile(r"[a-f0-9]{64}")
_PLAIN_DIGEST = re.compile(r"[a-f0-9]{32,}", re.IGNORECASE)
_TEXT_SUFFIXES = {
    ".cfg",
    ".conf",
    ".csv",
    ".html",
    ".ini",
    ".js",
    ".json",
    ".md",
    ".py",
    ".rst",
    ".sh",
    ".toml",
    ".ts",
    ".txt",
    ".xml",
    ".yaml",
    ".yml",
}


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


class LegalNotice(ResourcePin):
    package: StableId


class PowerPackageRequest(ConfigModel):
    schema_version: SchemaV1
    root: RevisionPin
    pins: Annotated[tuple[RevisionPin, ...], Field(min_length=1, max_length=128, strict=False)]
    provenance: PackageProvenance
    dependencies: Annotated[tuple[PackageProvenance, ...], Field(max_length=127, strict=False)] = ()
    notices: Annotated[tuple[LegalNotice, ...], Field(min_length=1, max_length=128, strict=False)]

    @model_validator(mode="after")
    def check_origin(self) -> Self:
        roots = {pin.identity.id: pin for pin in self.pins}
        origins = {item.package: item for item in (self.provenance, *self.dependencies)}
        if (
            self.root.kind != "power"
            or self.root not in self.pins
            or self.root.identity.namespace == "alveo"
            or self.provenance.package != self.root.identity.id
            or len(roots) != len(self.pins)
            or len(origins) != len(self.dependencies) + 1
            or roots.keys() != origins.keys()
        ):
            raise ValueError("Every custom Power package member requires unique, exact provenance.")
        for name, pin in roots.items():
            origin = origins[name]
            if (
                pin.source != self.root.source
                or pin.identity.namespace != self.root.identity.namespace
                or (origin.source, origin.version, origin.revision_sha256)
                != (pin.source, pin.identity.version, pin.sha256)
            ):
                raise ValueError("Source and provenance must match the pinned package closure.")
        notices = {(item.package, item.path) for item in self.notices}
        if (
            len(notices) != len(self.notices)
            or {item.package for item in self.notices} != roots.keys()
        ):
            raise ValueError("Every package member requires one or more exact legal notice pins.")
        for notice in self.notices:
            if not _NOTICE.match(resource_path(notice.path).name):
                raise ValueError("A legal notice path must name a license, copying or notice file.")
        return self

    def sources(self) -> dict[str, str]:
        known: dict[str, str] = {}
        entries = [(p.path, p.sha256) for p in self.pins]
        entries.extend((n.path, n.sha256) for n in self.notices)
        entries.extend(
            (
                (PurePosixPath(pin.path).parent / resource_path(resource.path)).as_posix(),
                resource.sha256,
            )
            for pin in self.pins
            for resource in pin.resources
        )
        for name, digest in entries:
            path = resource_path(name)
            if _relative(name) != path or name in _RESERVED or _SECRET_PATH.search(name):
                raise RegistryError(
                    "Select portable reviewable package paths outside private configuration."
                )
            if known.setdefault(path.as_posix(), digest) != digest:
                raise RegistryError("Conflicting immutable path pins in the Power package.")
        if len(known) + len(_RESERVED) > _MAX_MEMBERS:
            raise RegistryError("The proposed Power package exceeds the file limit.")
        return known

    def normalized(self) -> Self:
        return self.model_copy(
            update={
                "pins": tuple(sorted(self.pins, key=lambda pin: (pin.kind, pin.identity.key))),
                "dependencies": tuple(sorted(self.dependencies, key=lambda origin: origin.package)),
                "notices": tuple(
                    sorted(self.notices, key=lambda notice: (notice.package, notice.path))
                ),
            }
        )


def _read(root: Path, name: str, limit: int) -> bytes:
    with (
        open_registry_root(root) as folder,
        open_registry_file(folder, resource_path(name), limit) as stream,
    ):
        return read_bounded(stream, limit)


def load_power_request(root: Path, name: str) -> PowerPackageRequest:
    path = resource_path(name)
    if path.suffix not in {".json", ".yaml", ".yml"}:
        raise RegistryError("Select a JSON or YAML Power authoring request.")
    return decode_definition(
        _read(root, name, MANIFEST_LIMIT),
        PowerPackageRequest,
        label="Power authoring request, including exact notices",
        as_json=path.suffix == ".json",
    )


def _contents(root: Path, request: PowerPackageRequest) -> dict[str, bytes]:
    files = {}
    remaining = _MAX_ARCHIVE
    with open_registry_root(root) as folder:
        for name, digest in sorted(request.sources().items()):
            limit = min(_MAX_FILE, remaining)
            with open_registry_file(folder, resource_path(name), limit) as stream:
                raw = read_bounded(stream, limit)
            if _sha(raw) != digest:
                raise RegistryError("A reviewed Power file does not match its exact digest.")
            files[name] = raw
            remaining -= len(raw)
    _verify_notices(request, files)
    return files


def _verify_notices(request: PowerPackageRequest, files: dict[str, bytes]) -> None:
    for notice in request.notices:
        raw = files.get(notice.path)
        try:
            if raw is None or b"\x00" in raw or not raw.decode("utf-8-sig").strip():
                raise ValueError
        except (UnicodeError, ValueError):
            raise RegistryError("An exact legal notice requires nonempty UTF-8 text.") from None


def _screen_members(files: dict[str, bytes]) -> int:
    """Refuse known credential markers in bounded UTF-8 members and count opaque bytes."""
    binary = 0
    for path, body in files.items():
        try:
            text = normalize("NFKC", body.decode("utf-8-sig"))
        except UnicodeDecodeError:
            if PurePosixPath(path).suffix.lower() in _TEXT_SUFFIXES:
                raise RegistryError(
                    "Packaged text files require UTF-8 for credential screening."
                ) from None
            binary += 1
            continue
        if _QUOTED_CREDENTIAL.search(text) or any(
            _PLAIN_DIGEST.fullmatch(match.group()) is None for match in _CREDENTIAL.finditer(text)
        ):
            raise RegistryError("A Power package text member contains a credential-shaped value.")
    return binary


def _compiled(
    request: PowerPackageRequest,
    contents: dict[str, bytes],
    *,
    plugin_apis: tuple[int, ...],
    capabilities: tuple[str, ...] | None,
) -> PowerResolution:
    powers = tuple(
        decode_definition(
            contents[pin.path],
            PowerManifest,
            label="Power manifest",
            as_json=pin.path.endswith(".json"),
        )
        for pin in request.pins
        if pin.kind == "power"
    )
    available: set[ComponentKey] = {
        (cast(ComponentKind, pin.kind), pin.identity)
        for pin in request.pins
        if pin.kind not in ("role", "team", "power")
    }
    return resolve_power_graph(
        request.root.identity,
        powers,
        host_plugin_apis=plugin_apis,
        available_components=available,
        available_capabilities=capabilities,
    )


def _preview(resolution: PowerResolution) -> dict[str, object]:
    return {
        "plugin_api": resolution.plugin_api,
        "capability_inventory_checked": resolution.capability_inventory_checked,
        "requested_permissions": [
            item.model_dump(mode="json") for item in resolution.requested_permissions
        ],
        "omitted_optional": [item.model_dump(mode="json") for item in resolution.omitted_optional],
        "granted_permissions": [],
        "runtime_execution": "not-run",
    }


@dataclass(frozen=True, slots=True)
class PreparedPower:
    request: PowerPackageRequest
    lock: BundleLock
    archive: bytes
    resolution: PowerResolution
    binary_members_unchecked: int

    @property
    def lock_bytes(self) -> bytes:
        return _encoded(self.lock.model_dump(mode="json"))

    def describe(self) -> dict[str, object]:
        return {
            "schema_version": 1,
            "status": "validated",
            "root": self.request.root.model_dump(mode="json"),
            "provenance": self.lock.provenance.model_dump(mode="json"),
            "dependencies": [item.model_dump(mode="json") for item in self.lock.dependencies],
            "notices": [item.model_dump(mode="json") for item in self.request.notices],
            "lock_sha256": _sha(self.lock_bytes),
            "archive_sha256": self.lock.archive_sha256,
            "binary_members_unchecked": self.binary_members_unchecked,
            **_preview(self.resolution),
        }


def prepare_power(root: Path, request: PowerPackageRequest) -> PreparedPower:
    """Compile an exact local proposal without signing it or creating any files."""
    request = PowerPackageRequest.model_validate_json(request.model_dump_json()).normalized()
    contents = _contents(root, request)
    origin = CatalogSource(
        id=request.root.source,
        namespace=request.root.identity.namespace,
        visibility="project",
        root=root.absolute(),
        tenant=_AUDIENCE.tenant,
        project=_AUDIENCE.project,
    )
    closure = resolve_local_registry(_AUDIENCE, (origin,), request.pins, root=request.root)
    if set(closure.ordered) != set(request.pins):
        raise RegistryError("Only exact members of the selected Power closure may be packaged.")
    resolution = _compiled(request, contents, plugin_apis=(1,), capabilities=None)
    contents[_AUTHORED] = _encoded(request.model_dump(mode="json"))
    index = _Index(schema_version=1, root=request.root, pins=request.pins)
    contents[_INDEX] = _encoded(index.model_dump(mode="json"))
    binary = _screen_members(contents)
    archive = _archive(contents)
    lock = BundleLock(
        schema_version=1,
        archive_sha256=_sha(archive),
        provenance=request.provenance,
        dependencies=request.dependencies,
        files=tuple(
            BundleFile(path=name, size=len(raw), sha256=_sha(raw))
            for name, raw in sorted(contents.items())
        ),
    )
    _unpack(archive, lock)
    return PreparedPower(request, lock, archive, resolution, binary)


def _stage(parent: int, name: str, prepared: PreparedPower) -> None:
    scratch = f".power-package-{uuid4().hex}"
    os.mkdir(scratch, dir_fd=parent, mode=0o700)
    original = os.stat(scratch, dir_fd=parent, follow_symlinks=False)
    try:
        with _directory(parent, (scratch,)) as staging:
            for path, data in ((_ARCHIVE, prepared.archive), (_LOCK, prepared.lock_bytes)):
                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                fd = os.open(path, flags, 0o600, dir_fd=staging)
                with os.fdopen(fd, "wb") as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
            os.fsync(staging)
        if not os.path.samestat(original, os.stat(scratch, dir_fd=parent, follow_symlinks=False)):
            raise RegistryError("The staged Power package changed before publication.")
        try:
            rename_no_replace(parent, scratch, parent, name)
        except FileExistsError:
            raise RegistryError(
                "The package destination already exists. Its contents were preserved."
            ) from None
        os.fsync(parent)
    finally:
        with suppress(FileNotFoundError):
            if os.path.samestat(original, os.stat(scratch, dir_fd=parent, follow_symlinks=False)):
                shutil.rmtree(scratch, dir_fd=parent)


def package_power(
    prepared: PreparedPower, target: Path, *, approval: str | None = None
) -> dict[str, object]:
    """Review or apply a no-replace local stage of only the reviewed tar and lock bytes."""
    result = prepared.describe()
    with _destination(target) as (parent, name):
        info = os.fstat(parent)
        digest = _digest(
            [
                "power-package-v1",
                str(target.absolute()),
                info.st_dev,
                info.st_ino,
                result["lock_sha256"],
                result["archive_sha256"],
            ]
        )
        if approval is not None:
            if approval != digest:
                raise RegistryError(
                    "The Power package differs from the exact reviewed staging plan."
                )
            _stage(parent, name, prepared)
    return {
        **result,
        "status": "preview" if approval is None else "packaged",
        "digest": digest,
        "target": str(target.absolute()),
    }


@dataclass(frozen=True, slots=True)
class InspectedPower:
    entry: LockedEntry
    request: PowerPackageRequest
    compilation: PowerResolution
    lock_sha256: str
    binary_members_unchecked: int

    def describe(self, status: str) -> dict[str, object]:
        return {
            "schema_version": 1,
            "status": status,
            "root": self.entry.root.model_dump(mode="json"),
            "closure": [pin.model_dump(mode="json") for pin in self.entry.closure],
            "trust_mode": self.entry.trust_mode,
            "trust_sha256": self.entry.trust_sha256,
            "lock_sha256": self.lock_sha256,
            "archive_sha256": self.entry.bundle.archive_sha256,
            "binary_members_unchecked": self.binary_members_unchecked,
            "provenance": self.entry.bundle.provenance.model_dump(mode="json"),
            "dependencies": [
                item.model_dump(mode="json") for item in self.entry.bundle.dependencies
            ],
            "notices": [notice.model_dump(mode="json") for notice in self.request.notices],
            **_preview(self.compilation),
        }


def inspect_power(
    inputs: BundleInputs,
    *,
    audience: RegistryAudience = _AUDIENCE,
    plugin_apis: tuple[int, ...] = (1,),
    capabilities: tuple[str, ...] | None = None,
    require_signature: bool = False,
) -> InspectedPower:
    """Verify independent pins and test static resolution over inert, confined package bytes."""
    verified = inputs.verify()
    if require_signature and verified.trust_mode != "ed25519":
        raise RegistryError(
            "An external detached Ed25519 signature and owner-pinned trust are required."
        )
    contents = {path.as_posix(): data for path, data in verified.files}
    authored = contents.get(_AUTHORED)
    if authored is None:
        raise RegistryError("The reviewed Power bundle lacks its exact authoring record.")
    request = decode_definition(
        authored, PowerPackageRequest, label="reviewed Power authoring record", as_json=True
    )
    expected = request.sources()
    if (
        set(contents) - _RESERVED != expected.keys()
        or any(_sha(contents[name]) != digest for name, digest in expected.items())
        or request.provenance != verified.lock.provenance
        or request.dependencies != verified.lock.dependencies
    ):
        raise RegistryError(
            "The reviewed Power bundle differs from its authored files or provenance."
        )
    _verify_notices(request, contents)
    binary = _screen_members(contents)
    with TemporaryDirectory(prefix="alveo-power-") as temp:
        target = Path(temp).resolve() / "package"
        with _destination(target) as (parent, name):
            _publish(parent, name, verified)
        entry, _ = _resolve_entry(
            audience, target, verified.lock, verified.trust_sha256, verified.trust_mode
        )
    if entry.root != request.root or set(entry.closure) != set(request.pins):
        raise RegistryError("The reviewed Power graph differs from its authored closure.")
    resolution = _compiled(request, contents, plugin_apis=plugin_apis, capabilities=capabilities)
    # The independent trust passed by intake binds the exact on-disk lock bytes. Re-read
    # the exact trust document for its recorded content digest, not a reconstruction.
    trust = _read(inputs.trust.absolute().parent, inputs.trust.name, MANIFEST_LIMIT)
    if _sha(trust) != verified.trust_sha256:
        raise RegistryError("The Power trust document changed during inspection.")
    lock_bytes = _read(inputs.lock.absolute().parent, inputs.lock.name, MANIFEST_LIMIT)
    policy = decode_definition(
        trust,
        IntakeTrust,
        label="owner Power trust",
        as_json=inputs.trust.suffix.lower() == ".json",
    )
    if _sha(lock_bytes) != policy.lock_sha256:
        raise RegistryError("The exact Power lock changed during inspection.")
    return InspectedPower(entry, request, resolution, policy.lock_sha256, binary)


def register_power(
    registry: RegistryLifecycle,
    inputs: BundleInputs,
    *,
    approval: str | None = None,
) -> dict[str, object]:
    """Register reviewed inert metadata through the approved, scoped lock lifecycle."""
    checked = inspect_power(inputs, audience=registry.audience)
    if approval is not None:
        if _APPROVAL.fullmatch(approval) is None:
            raise RegistryError("The exact reviewed registry digest is required.")
        journal = registry._journal()
        if journal is not None:
            prior = journal.get_event(registry.scope, f"registry-{approval}")
            if prior is not None:
                plan = _from_event(prior)
                if (
                    plan.operation not in ("install", "update")
                    or plan.selection != checked.entry.bundle.archive_sha256
                    or checked.entry not in plan.locks.entries
                ):
                    raise RegistryError("The approved receipt belongs to a different Power change.")
                return registry.apply(plan, approval, inputs=inputs)
    plan = registry.plan_install(inputs)
    if (
        plan.selection != checked.entry.bundle.archive_sha256
        or checked.entry not in plan.locks.entries
    ):
        raise RegistryError("The reviewed Power inputs changed before planning registry changes.")
    if approval is None:
        return plan.to_dict()
    return registry.apply(plan, approval, inputs=inputs)
