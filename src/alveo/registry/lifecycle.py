"""Owner-local registry transactions for verified inert packages and immutable lock generations."""

import hashlib
import json
import os
import re
import struct
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import Annotated, Literal

from dulwich.errors import NotTreeError
from dulwich.index import Stage, UnsupportedIndexFormat, commit_tree
from dulwich.object_store import MemoryObjectStore
from dulwich.objects import Blob, SubmoduleEncountered, Tree
from pydantic import Field, StringConstraints, model_validator

from alveo.bootstrap.discovery import _GIT_READ_LIMIT, _directory, _git_index, _read
from alveo.bootstrap.project import _lock_project, registration_status
from alveo.config.models import ConfigModel
from alveo.domain.roles import DefinitionRef, Items, PermissionRequest, SchemaV1
from alveo.security.intake import (
    _MAX_ARCHIVE,
    BundleLock,
    PackageProvenance,
    _destination,
    _publish,
    _read_file,
    _relative,
    _verified,
    _VerifiedBundle,
)
from alveo.storage import (
    _DATABASE_NAME,
    ConcurrentWrite,
    EventInput,
    IdempotencyConflict,
    LocalEventStore,
    ProjectScope,
    StoredEvent,
    owner_storage_location,
)
from alveo.storage._atomic import rename_no_replace

from ._local import MANIFEST_LIMIT, RegistryError, decode_definition, resource_path
from .powers import PowerResolution
from .resolution import (
    CatalogScope,
    CatalogSource,
    RegistryAudience,
    RevisionPin,
    resolve_local_registry,
)

type Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
type LockKind = Literal["skill", "power"]
type Operation = Literal["install", "update", "remove", "rollback", "revoke"]
type RevisionKey = tuple[str, str, str, str]
type RevisionBinding = tuple[RevisionPin, PackageProvenance | None]
_STREAM = "registry-lock-generations"
_EVENT = "registry.locks-committed"
_INDEX = PurePosixPath("catalog-index.json")
_MAX_LOCK = 8 * 1024 * 1024
_MAX_HISTORY = 1024


class RegistryLifecycleError(RegistryError):
    """The local package or active registry revision cannot be trusted for this operation."""


@dataclass(frozen=True, slots=True)
class BundleInputs:
    archive: Path
    lock: Path
    trust: Path
    signature: Path | None = None

    def verify(self) -> _VerifiedBundle:
        return _verified(self.archive, self.lock, self.trust, self.signature)


class CatalogPackage(ConfigModel):
    kind: LockKind
    identity: DefinitionRef
    archive: str
    archive_sha256: Digest
    lock: str
    signature: str

    @model_validator(mode="after")
    def check_paths(self) -> "CatalogPackage":
        for path in (self.archive, self.lock, self.signature):
            resource_path(path)
        return self


class PackageCatalog(CatalogScope):
    schema_version: SchemaV1
    packages: Annotated[tuple[CatalogPackage, ...], Field(max_length=1024, strict=False)]

    @model_validator(mode="after")
    def check_packages(self) -> "PackageCatalog":
        keys = {(item.kind, item.identity) for item in self.packages}
        if len(keys) != len(self.packages) or any(
            item.identity.namespace != self.namespace for item in self.packages
        ):
            raise ValueError(
                "Catalog packages require distinct revisions in their source namespace."
            )
        return self

    def search(self, query: str = "") -> list[dict[str, object]]:
        ordered = sorted(self.packages, key=lambda item: (item.kind, item.identity.key))
        return [
            {"kind": item.kind, "identity": item.identity.model_dump(mode="json")}
            for item in ordered
            if query.casefold() in "/".join((item.kind, *item.identity.key)).casefold()
        ]

    def select(self, kind: LockKind, identity: DefinitionRef) -> CatalogPackage:
        for item in self.packages:
            if (item.kind, item.identity) == (kind, identity):
                return item
        raise RegistryLifecycleError("The reviewed catalog has no matching exact package revision.")


def read_package_catalog(path: Path, sha256: str, audience: RegistryAudience) -> PackageCatalog:
    raw = _read_file(path, MANIFEST_LIMIT)
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise RegistryLifecycleError("The catalog differs from its reviewed SHA-256.")
    catalog = decode_definition(raw, PackageCatalog, label="package catalog", as_json=True)
    if not catalog.visible(audience):
        raise RegistryLifecycleError("This registry audience cannot access the selected catalog.")
    return catalog


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogBundleInputs(BundleInputs):
    catalog_path: Path
    catalog_sha256: str
    kind: LockKind
    identity: DefinitionRef
    git_tree: str | None = None

    @classmethod
    def select(
        cls,
        catalog_path: Path,
        catalog_sha256: str,
        kind: LockKind,
        identity: DefinitionRef,
        trust: Path,
        audience: RegistryAudience,
        git_tree: str | None = None,
    ) -> "CatalogBundleInputs":
        catalog = read_package_catalog(catalog_path, catalog_sha256, audience)
        package = catalog.select(kind, identity)
        return cls(
            catalog_path.parent / package.archive,
            catalog_path.parent / package.lock,
            trust,
            catalog_path.parent / package.signature,
            catalog_path=catalog_path,
            catalog_sha256=catalog_sha256,
            git_tree=git_tree,
            kind=kind,
            identity=identity,
        )

    def verify(self) -> _VerifiedBundle:
        if self.git_tree is None:
            return BundleInputs.verify(self)
        if not re.fullmatch(r"[a-f0-9]{40}", self.git_tree) or self.signature is None:
            raise RegistryLifecycleError(
                "Select an exact SHA-1 Git tree and a signed catalog entry."
            )
        root = self.catalog_path.parent
        try:
            index = _git_index(_read_file(root / ".git/index", _GIT_READ_LIMIT))
            if any(item.stage() is not Stage.NORMAL for item in index):
                raise RegistryLifecycleError("The Git catalog checkout contains unmerged entries.")
            trees = MemoryObjectStore()
            observed = commit_tree(trees, ((item.name, item.sha, item.mode) for item in index))
            if observed.decode("ascii") != self.git_tree:
                raise RegistryLifecycleError(
                    "The Git catalog index differs from its reviewed tree."
                )
            tree = trees[observed]
            if not isinstance(tree, Tree):
                raise RegistryLifecycleError("The reviewed Git tree is unavailable.")
        except (
            AssertionError,
            EOFError,
            KeyError,
            TypeError,
            struct.error,
            UnsupportedIndexFormat,
        ) as exc:
            raise RegistryLifecycleError("Unsupported Git catalog index.") from exc
        with TemporaryDirectory(prefix="alveo-git-catalog-") as directory:
            staging = Path(directory).resolve()
            inputs = BundleInputs(
                staging / "archive.tar",
                staging / ("lock" + self.lock.suffix),
                self.trust,
                staging / "signature",
            )
            for path, target, limit in (
                (self.catalog_path, None, MANIFEST_LIMIT),
                (self.archive, inputs.archive, _MAX_ARCHIVE),
                (self.lock, inputs.lock, MANIFEST_LIMIT),
                (self.signature, inputs.signature, 64),
            ):
                try:
                    mode, blob = tree.lookup_path(
                        trees.__getitem__, os.fsencode(path.relative_to(root).as_posix())
                    )
                except (KeyError, NotTreeError, SubmoduleEncountered):
                    raise RegistryLifecycleError(
                        "The package file is missing from the reviewed Git tree."
                    ) from None
                if mode not in (0o100644, 0o100755):
                    raise RegistryLifecycleError(
                        "The Git catalog requires tracked regular package files."
                    )
                raw = _read_file(path, limit)
                if Blob.from_string(raw).id != blob:
                    raise RegistryLifecycleError(
                        "The Git catalog file differs from its reviewed tree."
                    )
                if target is not None:
                    target.write_bytes(raw)
                elif hashlib.sha256(raw).hexdigest() != self.catalog_sha256:
                    raise RegistryLifecycleError(
                        "The Git catalog differs from its reviewed SHA-256."
                    )
            return inputs.verify()

    def check_entry(self, entry: "LockedEntry", audience: RegistryAudience) -> None:
        catalog = read_package_catalog(self.catalog_path, self.catalog_sha256, audience)
        package = catalog.select(self.kind, self.identity)
        if (
            entry.root.source,
            entry.root.kind,
            entry.root.identity,
            entry.trust_mode,
            entry.bundle.archive_sha256,
            self.archive,
            self.lock,
            self.signature,
        ) != (
            catalog.id,
            package.kind,
            package.identity,
            "ed25519",
            package.archive_sha256,
            self.catalog_path.parent / package.archive,
            self.catalog_path.parent / package.lock,
            self.catalog_path.parent / package.signature,
        ):
            raise RegistryLifecycleError(
                "The signed bundle differs from its selected catalog entry."
            )


class _Index(ConfigModel):
    schema_version: SchemaV1
    root: RevisionPin
    pins: Annotated[tuple[RevisionPin, ...], Field(min_length=1, max_length=128, strict=False)]


class LockedEntry(ConfigModel):
    root: RevisionPin
    bundle: BundleLock
    trust_sha256: Digest
    trust_mode: Literal["ed25519", "owner-pinned-local"]
    resolution_sha256: Digest
    closure: Annotated[tuple[RevisionPin, ...], Field(min_length=1, max_length=128, strict=False)]

    @property
    def slot(self) -> tuple[str, str, str]:
        return self.root.kind, self.root.identity.namespace, self.root.identity.id

    @property
    def content_digests(self) -> set[str]:
        return {
            self.bundle.archive_sha256,
            *(pin.sha256 for pin in self.closure),
            *(resource.sha256 for pin in self.closure for resource in pin.resources),
        }

    def revision_bindings(self) -> dict[RevisionKey, RevisionBinding]:
        provenance = {
            (item.package, item.version, item.source): item
            for item in (self.bundle.provenance, *self.bundle.dependencies)
        }
        return {
            (pin.kind, *pin.identity.key): (
                pin,
                provenance.get((pin.identity.id, pin.identity.version, pin.source)),
            )
            for pin in self.closure
        }


class RegistryLocks(ConfigModel):
    entries: Annotated[tuple[LockedEntry, ...], Field(max_length=32, strict=False)] = ()
    revoked: Items[Digest] = ()

    @model_validator(mode="after")
    def check_slots(self) -> "RegistryLocks":
        if len({entry.slot for entry in self.entries}) != len(self.entries):
            raise ValueError("An active registry root needs one source and revision.")
        revisions: dict[tuple[str, str, str], RevisionPin] = {}
        for entry in self.entries:
            for pin in entry.closure:
                key = (pin.kind, pin.identity.namespace, pin.identity.id)
                if revisions.setdefault(key, pin) != pin:
                    raise ValueError(
                        "Active registry roots require conflicting dependency revisions."
                    )
        return self

    @property
    def digest(self) -> str:
        return _digest(self.model_dump(mode="json"))


class PermissionDelta(ConfigModel):
    before: Annotated[tuple[PermissionRequest, ...], Field(max_length=1024, strict=False)]
    after: Annotated[tuple[PermissionRequest, ...], Field(max_length=1024, strict=False)]


class LockPlan(ConfigModel):
    schema_version: SchemaV1 = 1
    scope_id: Digest
    preimage: str | None
    operation: Operation
    selection: str
    catalog_sha256: Digest | None = Field(default=None, exclude_if=lambda value: value is None)
    git_tree: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{40}$")] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    locks: RegistryLocks
    permission_delta: PermissionDelta | None = Field(default=None, exclude_if=lambda v: v is None)

    @property
    def digest(self) -> str:
        return _digest(self.model_dump(mode="json"))

    def to_dict(self) -> dict[str, object]:
        return {
            **self.model_dump(mode="json"),
            "status": "preview",
            "digest": self.digest,
            "granted_permissions": [],
        }


class RegistryGenerationRef(ConfigModel):
    schema_version: SchemaV1 = 1
    scope_id: Digest
    revision: Annotated[str, StringConstraints(pattern=r"^registry-[a-f0-9]{64}$")]
    state_sha256: Digest
    skills_sha256: Digest
    powers_sha256: Digest


class RegistryDefinitionRef(ConfigModel):
    identity: DefinitionRef
    sha256: Digest


class RegistryRunBinding(ConfigModel):
    """Verified lock revision and the available definition references in its closure."""

    generation: RegistryGenerationRef
    skills: tuple[RegistryDefinitionRef, ...]
    powers: tuple[RegistryDefinitionRef, ...]


def _encoded(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()


def _digest(value: object) -> str:
    return hashlib.sha256(_encoded(value)).hexdigest()


def _from_event(event: StoredEvent) -> LockPlan:
    plan = decode_definition(
        event.payload_json.encode(), LockPlan, label="registry journal", as_json=True
    )
    if (
        event.event_id != f"registry-{plan.digest}"
        or event.kind != _EVENT
        or event.correlation_id != _STREAM
        or event.causation_id != plan.preimage
    ):
        raise RegistryLifecycleError("The committed registry revision has an invalid binding.")
    return plan


def _content_path(directory: Path, entry: LockedEntry, scope_id: str) -> Path:
    return directory / f"registry-content-{scope_id}-{entry.bundle.archive_sha256}"


def _read_index(path: Path, bundle: BundleLock) -> _Index:
    with _directory(None, path.parts[1:]) as fd:
        declared = {file.path: file for file in bundle.files}
        if _INDEX.as_posix() not in declared:
            raise RegistryLifecycleError(
                "A reviewed bundle requires its exact catalog-index.json pin."
            )
        for pin in bundle.files:
            data = _read(fd, _relative(pin.path), pin.size)
            if len(data) != pin.size or hashlib.sha256(data).hexdigest() != pin.sha256:
                raise RegistryLifecycleError(
                    "The retained package differs from its immutable file pins."
                )
        return decode_definition(
            _read(fd, _INDEX, declared[str(_INDEX)].size),
            _Index,
            label="reviewed registry index",
            as_json=True,
        )


def _resolve_entry(
    audience: RegistryAudience,
    path: Path,
    bundle: BundleLock,
    trust_sha256: str,
    trust_mode: Literal["ed25519", "owner-pinned-local"],
) -> tuple[LockedEntry, PowerResolution | None]:
    index = _read_index(path, bundle)
    root = index.root
    provenance = bundle.provenance
    if root.kind not in ("skill", "power") or (
        root.source,
        root.identity.id,
        root.identity.version,
    ) != (provenance.source, provenance.package, provenance.version):
        raise RegistryLifecycleError(
            "The root Skill or Power differs from approved package provenance."
        )
    files = {item.path: item.sha256 for item in bundle.files}
    for pin in index.pins:
        if pin.source != root.source or files.get(pin.path) != pin.sha256:
            raise RegistryLifecycleError(
                "A selected definition requires an exact reviewed pin in the bundle."
            )
        parent = PurePosixPath(pin.path).parent
        if any(
            files.get((parent / member.path).as_posix()) != member.sha256
            for member in pin.resources
        ):
            raise RegistryLifecycleError(
                "A selected resource requires an exact reviewed pin in the bundle."
            )
    source = CatalogSource(
        id=root.source,
        namespace=root.identity.namespace,
        visibility="project",
        root=path,
        tenant=audience.tenant,
        project=audience.project,
    )
    resolution = resolve_local_registry(audience, (source,), index.pins, root=root)
    return LockedEntry(
        root=root,
        bundle=bundle,
        trust_sha256=trust_sha256,
        trust_mode=trust_mode,
        resolution_sha256=resolution.digest,
        closure=resolution.ordered,
    ), resolution.power


def _lock_bytes(locks: RegistryLocks, kind: LockKind) -> bytes:
    pins = {pin for item in locks.entries for pin in item.closure if pin.kind == kind}
    return (
        _encoded(
            {
                "schema_version": 1,
                "entries": [
                    item.model_dump(mode="json") for item in locks.entries if item.root.kind == kind
                ],
                "required_pins": [
                    pin.model_dump(mode="json")
                    for pin in sorted(pins, key=lambda member: member.identity.key)
                ],
                "revoked": locks.revoked,
            }
        )
        + b"\n"
    )


class RegistryLifecycle:
    """One registered project with owner-private package storage and a single lock authority."""

    def __init__(self, root: Path, directory: Path) -> None:
        registration = registration_status(root)
        if registration.get("status") != "registered":
            raise RegistryLifecycleError(
                "Registry lock operations require an approved project registration."
            )
        self.root = Path(str(registration["root"]))
        self.instance = str(registration["registration_instance"])
        self.location = owner_storage_location(directory)
        self.audience = RegistryAudience(
            tenant="local", project=str(registration["project_id"]), user="owner"
        )
        self.scope_id = _digest(
            [str(self.root), self.instance, str(self.location[0]), self.location[1]]
        )
        self.scope = ProjectScope(tenant_id="local-registry", project_id=self.scope_id)

    def _journal(self, *, create: bool = False) -> LocalEventStore | None:
        if registration_status(self.root).get("registration_instance") != self.instance:
            raise RegistryLifecycleError("The reviewed registry project registration changed.")
        if owner_storage_location(self.location[0]) != self.location:
            raise RegistryLifecycleError("The reviewed private registry directory changed.")
        if not create:
            with _directory(None, self.location[0].parts[1:]) as fd:
                try:
                    os.stat(_DATABASE_NAME, dir_fd=fd, follow_symlinks=False)
                except FileNotFoundError:
                    return None
        return LocalEventStore(self.location[0], create=create, expected_location=self.location)

    def _history(self, journal: LocalEventStore | None) -> tuple[tuple[str, RegistryLocks], ...]:
        if journal is None:
            return ()
        history: list[tuple[str, RegistryLocks]] = []
        head = journal.head_sequence(self.scope)
        if head > _MAX_HISTORY:
            raise RegistryLifecycleError("Registry lock history exceeds its supported bound.")
        while len(history) < head:
            events = journal.read_events(
                self.scope,
                after_sequence=len(history),
                limit=min(100, head - len(history)),
            )
            if not events:
                raise RegistryLifecycleError("The registry journal history is incomplete.")
            for event in events:
                if event.sequence != len(history) + 1:
                    raise RegistryLifecycleError("The registry journal history is incomplete.")
                plan = _from_event(event)
                if plan.scope_id != self.scope_id or plan.preimage != (
                    history[-1][0] if history else None
                ):
                    raise RegistryLifecycleError(
                        "The registry journal failed its expected-revision chain."
                    )
                history.append((event.event_id, plan.locks))
        return tuple(history)

    def _candidate(self, inputs: BundleInputs) -> tuple[LockedEntry, PowerResolution | None]:
        verified = inputs.verify()
        with TemporaryDirectory(prefix="alveo-registry-") as temp:
            target = Path(temp).resolve() / "package"
            with _destination(target) as (parent, name):
                _publish(parent, name, verified)
            entry, power = _resolve_entry(
                self.audience, target, verified.lock, verified.trust_sha256, verified.trust_mode
            )
            if isinstance(inputs, CatalogBundleInputs):
                inputs.check_entry(entry, self.audience)
            return entry, power

    def plan_install(self, inputs: BundleInputs) -> LockPlan:
        history = self._history(self._journal())
        revision, locks = history[-1] if history else (None, RegistryLocks())
        entry, power = self._candidate(inputs)
        self._check_revocation((entry,), locks.revoked)
        self._check_revision_history(entry, history)
        entries = {item.slot: item for item in locks.entries}
        operation: Operation = "update" if entry.slot in entries else "install"
        delta = None
        if power is not None:
            previous = entries.get(entry.slot)
            before = self._retained_power(previous).requested_permissions if previous else ()
            delta = PermissionDelta(before=before, after=power.requested_permissions)
        entries[entry.slot] = entry
        return self._plan(
            revision,
            operation,
            entry.bundle.archive_sha256,
            RegistryLocks(
                entries=tuple(entries[key] for key in sorted(entries)), revoked=locks.revoked
            ),
            permission_delta=delta,
            git_tree=inputs.git_tree if isinstance(inputs, CatalogBundleInputs) else None,
            catalog_sha256=inputs.catalog_sha256
            if isinstance(inputs, CatalogBundleInputs)
            else None,
        )

    def plan_remove(self, kind: LockKind, identity: DefinitionRef) -> LockPlan:
        history = self._history(self._journal())
        revision, locks = history[-1] if history else (None, RegistryLocks())
        entries = tuple(
            entry
            for entry in locks.entries
            if (entry.root.kind, entry.root.identity) != (kind, identity)
        )
        if entries == locks.entries:
            raise RegistryLifecycleError(
                "The exact requested version is not active in this registry."
            )
        return self._plan(
            revision,
            "remove",
            "/".join(identity.key),
            RegistryLocks(entries=entries, revoked=locks.revoked),
        )

    def plan_rollback(self, target: str) -> LockPlan:
        history = self._history(self._journal())
        selected = dict(history).get(target)
        if selected is None:
            raise RegistryLifecycleError(
                "The requested historical registry revision was not found."
            )
        revision, current = history[-1]
        self._check_revocation(selected.entries, current.revoked)
        for entry in selected.entries:
            self._check_revision_history(entry, history)
        return self._plan(
            revision,
            "rollback",
            target,
            RegistryLocks(entries=selected.entries, revoked=current.revoked),
        )

    def plan_revoke(self, digest: Digest) -> LockPlan:
        history = self._history(self._journal())
        revision, current = history[-1] if history else (None, RegistryLocks())
        revoked = {digest, *current.revoked}
        for _, snapshot in history:
            for entry in snapshot.entries:
                if entry.bundle.archive_sha256 == digest:
                    revoked.add(entry.root.sha256)
        entries = tuple(entry for entry in current.entries if not entry.content_digests & revoked)
        return self._plan(
            revision,
            "revoke",
            digest,
            RegistryLocks(entries=entries, revoked=tuple(sorted(revoked))),
        )

    def preview(self, plan: LockPlan) -> dict[str, object]:
        """Compare a proposal to its exact committed preimage before displaying it."""
        history = self._history(self._journal())
        revision, previous = history[-1] if history else (None, RegistryLocks())
        if plan.scope_id != self.scope_id or plan.preimage != revision:
            raise RegistryLifecycleError("The lock plan is stale. Review the current generation.")
        before = {entry.slot: entry for entry in previous.entries}
        after = {entry.slot: entry for entry in plan.locks.entries}

        def summary(entry: LockedEntry) -> dict[str, object]:
            return {
                "kind": entry.root.kind,
                "identity": entry.root.identity.model_dump(mode="json"),
                "source": entry.root.source,
                "archive_sha256": entry.bundle.archive_sha256,
                "resolution_sha256": entry.resolution_sha256,
                "trust_sha256": entry.trust_sha256,
            }

        diff = {
            "added": [summary(after[key]) for key in sorted(after.keys() - before.keys())],
            "removed": [summary(before[key]) for key in sorted(before.keys() - after.keys())],
            "updated": [
                {"before": summary(before[key]), "after": summary(after[key])}
                for key in sorted(before.keys() & after.keys())
                if before[key] != after[key]
            ],
            "revoked": sorted(set(plan.locks.revoked) - set(previous.revoked)),
        }
        return {**plan.to_dict(), "diff": diff}

    def _plan(
        self,
        preimage: str | None,
        operation: Operation,
        selection: str,
        locks: RegistryLocks,
        *,
        catalog_sha256: str | None = None,
        git_tree: str | None = None,
        permission_delta: PermissionDelta | None = None,
    ) -> LockPlan:
        return LockPlan(
            scope_id=self.scope_id,
            preimage=preimage,
            operation=operation,
            selection=selection,
            catalog_sha256=catalog_sha256,
            git_tree=git_tree,
            locks=locks,
            permission_delta=permission_delta,
        )

    @staticmethod
    def _check_revocation(entries: tuple[LockedEntry, ...], revoked: tuple[str, ...]) -> None:
        if any(entry.content_digests.intersection(revoked) for entry in entries):
            raise RegistryLifecycleError(
                "The requested registry revision contains revoked content."
            )

    @staticmethod
    def _check_revision_history(
        entry: LockedEntry, history: tuple[tuple[str, RegistryLocks], ...]
    ) -> None:
        candidate = entry.revision_bindings()
        for _, observed in history:
            for prior in observed.entries:
                if (
                    prior.root.kind == entry.root.kind
                    and prior.root.identity == entry.root.identity
                ):
                    if prior != entry:
                        raise RegistryLifecycleError(
                            "The reviewed immutable revision has different provenance or bytes."
                        )
                for key, binding in prior.revision_bindings().items():
                    if key in candidate and candidate[key] != binding:
                        raise RegistryLifecycleError(
                            "A transitive immutable revision has different pins or provenance."
                        )

    def apply(
        self, plan: LockPlan, approved_digest: str, *, inputs: BundleInputs | None = None
    ) -> dict[str, object]:
        if plan.scope_id != self.scope_id or approved_digest != plan.digest:
            raise RegistryLifecycleError(
                "Approval does not match the reviewed local registry plan."
            )
        identifier = f"registry-{plan.digest}"
        previous = self.replay(approved_digest)
        if previous is not None:
            return previous
        existing_journal = self._journal()
        history = self._history(existing_journal)
        preimage = history[-1][0] if history else None
        if plan.preimage != preimage:
            raise RegistryLifecycleError(
                "The registry lock revision changed after the reviewed preview."
            )
        self._require_plan(plan, inputs)
        self._check_revocation(plan.locks.entries, plan.locks.revoked)
        if inputs is not None:
            self._retain_content(plan, inputs)
        self._verify_entries(plan.locks)
        if history and history[-1][1] == plan.locks:
            return self._view(*history[-1])
        self._publish_locks(plan.locks)
        with _lock_project(self.root):
            return self._commit(plan, identifier)

    def _commit(self, plan: LockPlan, identifier: str) -> dict[str, object]:
        journal = self._journal(create=True)
        assert journal is not None
        for _ in range(4):
            head = journal.head_sequence(self.scope)
            if (existing := journal.get_event(self.scope, identifier)) is not None:
                return self._view(existing.event_id, _from_event(existing).locks)
            history = self._history(journal)
            if (history[-1][0] if history else None) != plan.preimage or len(
                history
            ) >= _MAX_HISTORY:
                raise RegistryLifecycleError(
                    "The registry lock revision changed or history reached its limit."
                )
            try:
                event = journal.append(
                    self.scope,
                    EventInput(
                        event_id=identifier,
                        actor_id=self.audience.user,
                        kind=_EVENT,
                        correlation_id=_STREAM,
                        causation_id=plan.preimage,
                        payload=plan.model_dump(mode="json"),
                    ),
                    expected_sequence=head,
                )
                return self._view(event.event_id, _from_event(event).locks)
            except (ConcurrentWrite, IdempotencyConflict):
                continue
        raise RegistryLifecycleError(
            "The registry journal changed during activation. Retry the same reviewed plan."
        )

    def _require_plan(self, plan: LockPlan, inputs: BundleInputs | None) -> None:
        if plan.operation in ("install", "update"):
            if inputs is None:
                raise RegistryLifecycleError(
                    "An install needs its exact reviewed local bundle inputs."
                )
            current = self.plan_install(inputs)
        elif inputs is not None:
            raise RegistryLifecycleError("Bundle inputs apply only to an install or update.")
        elif plan.operation == "rollback":
            current = self.plan_rollback(plan.selection)
        elif plan.operation == "revoke":
            current = self.plan_revoke(plan.selection)
        else:
            history = self._history(self._journal())
            removed = (
                tuple(entry for entry in history[-1][1].entries if entry not in plan.locks.entries)
                if history
                else ()
            )
            if len(removed) != 1 or removed[0].root.kind not in ("skill", "power"):
                raise RegistryLifecycleError("Removal must select one exact active Skill or Power.")
            current = self.plan_remove(removed[0].root.kind, removed[0].root.identity)
        if current != plan:
            raise RegistryLifecycleError(
                "The approved registry plan no longer matches current inputs."
            )

    def _retain_content(self, plan: LockPlan, inputs: BundleInputs) -> None:
        verified = inputs.verify()
        entry = next(
            (
                entry
                for entry in plan.locks.entries
                if entry.bundle.archive_sha256 == plan.selection
            ),
            None,
        )
        if entry is None or (entry.bundle, entry.trust_sha256, entry.trust_mode) != (
            verified.lock,
            verified.trust_sha256,
            verified.trust_mode,
        ):
            raise RegistryLifecycleError(
                "The package or trust record differs from the reviewed inputs."
            )
        target = _content_path(self.location[0], entry, self.scope_id)
        with _destination(target) as (parent, name):
            directory = os.fstat(parent)
            if (directory.st_dev, directory.st_ino) != self.location[1]:
                raise RegistryLifecycleError("The reviewed private registry directory changed.")
            if not os.path.lexists(target):
                try:
                    _publish(parent, name, verified)
                except ValueError:
                    if not os.path.lexists(target):
                        raise

    def _publish_locks(self, locks: RegistryLocks) -> None:
        target = self.location[0] / f"registry-locks-{self.scope_id}-{locks.digest}"
        if not os.path.lexists(target):
            with TemporaryDirectory(prefix=".registry-locks-", dir=self.location[0]) as temp:
                staged = Path(temp)
                for kind in ("skill", "power"):
                    with (staged / f"{kind}s.lock").open("xb") as stream:
                        os.fchmod(stream.fileno(), 0o600)
                        stream.write(_lock_bytes(locks, kind))
                        stream.flush()
                        os.fsync(stream.fileno())
                with _directory(None, staged.parts[1:]) as fd:
                    os.fsync(fd)
                with _directory(None, self.location[0].parts[1:]) as parent:
                    directory = os.fstat(parent)
                    if (directory.st_dev, directory.st_ino) != self.location[1]:
                        raise RegistryLifecycleError(
                            "The reviewed private registry directory changed."
                        )
                    try:
                        rename_no_replace(parent, staged.name, parent, target.name)
                    except FileExistsError:
                        pass
                    os.fsync(parent)
        self._checked_locks(locks)

    def _checked_locks(self, locks: RegistryLocks) -> dict[str, str]:
        target = self.location[0] / f"registry-locks-{self.scope_id}-{locks.digest}"
        with _directory(None, target.parts[1:]) as fd:
            for kind in ("skill", "power"):
                if _read(fd, PurePosixPath(f"{kind}s.lock"), _MAX_LOCK) != _lock_bytes(locks, kind):
                    raise RegistryLifecycleError(
                        "The published lock generation differs from its journal."
                    )
        return {key: str(target / f"{key}.lock") for key in ("skills", "powers")}

    def _view(self, revision: str | None, locks: RegistryLocks) -> dict[str, object]:
        return {
            **locks.model_dump(mode="json"),
            "revision": revision,
            "locks": self._checked_locks(locks) if revision else {},
            "state_sha256": locks.digest,
        }

    def inspect(self) -> dict[str, object]:
        history = self._history(self._journal())
        revision, locks = history[-1] if history else (None, RegistryLocks())
        self._verify_entries(locks)
        return self._view(revision, locks)

    def generation_reference(self) -> RegistryGenerationRef | None:
        """Return the active checked lock generation."""
        observed = self._verified_generation()
        return observed[0] if observed is not None else None

    def run_binding(self) -> RegistryRunBinding | None:
        """Project the exact available Skills and Powers from a single verified generation."""
        observed = self._verified_generation()
        if observed is None:
            self._require_no_retained_registry()
            return None
        generation, locks = observed
        return RegistryRunBinding(
            generation=generation,
            skills=self._definition_refs(locks, "skill"),
            powers=self._definition_refs(locks, "power"),
        )

    def _skill_bytes(
        self, generation: RegistryGenerationRef, identity: DefinitionRef, resource: str | None
    ) -> bytes:
        """Read an exact Skill or one declared resource from an already authorized generation."""
        verified = self._verified_generation()
        if verified is None or verified[0] != generation:
            raise RegistryLifecycleError("The approved Skill generation is no longer current.")
        for entry in verified[1].entries:
            for pin in entry.closure:
                if pin.kind != "skill" or pin.identity != identity:
                    continue
                path = resource_path(pin.path)
                digest = pin.sha256
                if resource is not None:
                    member = next((item for item in pin.resources if item.path == resource), None)
                    if member is None:
                        raise RegistryLifecycleError("The selected Skill resource is unavailable.")
                    path = path.parent / resource_path(member.path)
                    digest = member.sha256
                directory = _content_path(self.location[0], entry, self.scope_id)
                with _directory(None, directory.parts[1:]) as fd:
                    data = _read(
                        fd, path, MANIFEST_LIMIT if resource is None else 2 * MANIFEST_LIMIT
                    )
                if hashlib.sha256(data).hexdigest() != digest:
                    raise RegistryLifecycleError("The selected Skill content changed.")
                return data
        raise RegistryLifecycleError("This Skill revision is unavailable in the approved registry.")

    def _require_no_retained_registry(self) -> None:
        # A first install can leave staged files before its journal commit. Treat those
        # the same as lost authority for planning while leaving install retry available.
        prefixes = (f"registry-locks-{self.scope_id}-", f"registry-content-{self.scope_id}-")
        with _directory(None, self.location[0].parts[1:]) as fd, os.scandir(fd) as entries:
            info = os.fstat(fd)
            if (info.st_dev, info.st_ino) != self.location[1]:
                raise RegistryLifecycleError("The reviewed private registry directory changed.")
            if any(entry.name.startswith(prefixes) for entry in entries):
                raise RegistryLifecycleError("The registry history is missing for retained data.")

    @staticmethod
    def _definition_refs(locks: RegistryLocks, kind: LockKind) -> tuple[RegistryDefinitionRef, ...]:
        pins = {pin for entry in locks.entries for pin in entry.closure if pin.kind == kind}
        return tuple(
            RegistryDefinitionRef(identity=pin.identity, sha256=pin.sha256)
            for pin in sorted(pins, key=lambda member: member.identity.key)
        )

    def _verified_generation(self) -> tuple[RegistryGenerationRef, RegistryLocks] | None:
        for _ in range(4):
            history = self._history(self._journal())
            if not history:
                return None
            revision, locks = history[-1]
            for entry in locks.entries:
                self._check_revision_history(entry, history)
            self._verify_entries(locks)
            self._checked_locks(locks)
            current = self._history(self._journal())
            if current and current[-1][0] == revision:
                return (
                    RegistryGenerationRef(
                        scope_id=self.scope_id,
                        revision=revision,
                        state_sha256=locks.digest,
                        skills_sha256=hashlib.sha256(_lock_bytes(locks, "skill")).hexdigest(),
                        powers_sha256=hashlib.sha256(_lock_bytes(locks, "power")).hexdigest(),
                    ),
                    locks,
                )
        raise RegistryLifecycleError(
            "The active registry lock generation changed during inspection."
        )

    def _resolve_retained(self, entry: LockedEntry) -> PowerResolution | None:
        resolved, power = _resolve_entry(
            self.audience,
            _content_path(self.location[0], entry, self.scope_id),
            entry.bundle,
            entry.trust_sha256,
            entry.trust_mode,
        )
        if resolved != entry:
            raise RegistryLifecycleError("The retained package has a different exact resolution.")
        return power

    def _retained_power(self, entry: LockedEntry) -> PowerResolution:
        power = self._resolve_retained(entry)
        if power is None:
            raise RegistryLifecycleError("Select an installed Power.")
        return power

    def installed_power(
        self, generation: RegistryGenerationRef, identity: DefinitionRef
    ) -> tuple[LockedEntry, PowerResolution]:
        """Resolve the approved root from the current registration and verified content."""
        current = RegistryLifecycle(self.root, self.location[0])
        if current.scope_id != self.scope_id or generation.scope_id != self.scope_id:
            raise RegistryLifecycleError("The reviewed project registration changed.")
        observed = current._verified_generation()
        if observed is not None and observed[0] == generation:
            for entry in observed[1].entries:
                if entry.root.kind == "power" and entry.root.identity == identity:
                    return entry, current._retained_power(entry)
        raise RegistryLifecycleError("The approved Power generation is unavailable.")

    def _verify_entries(self, locks: RegistryLocks) -> None:
        self._check_revocation(locks.entries, locks.revoked)
        for entry in locks.entries:
            self._resolve_retained(entry)

    def replay(self, approved_digest: str) -> dict[str, object] | None:
        """Return a committed receipt without re-applying its old plan."""
        if len(approved_digest) != 64 or any(c not in "0123456789abcdef" for c in approved_digest):
            raise RegistryLifecycleError("An exact registry review digest is required.")
        journal = self._journal()
        event = journal.get_event(self.scope, f"registry-{approved_digest}") if journal else None
        return self._view(event.event_id, _from_event(event).locks) if event else None
