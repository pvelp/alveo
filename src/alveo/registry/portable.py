"""Attended, scoped transfer of screened, inert registry definitions."""

import hashlib
import io
import json
import os
import re
import shutil
import tarfile
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import Field, field_validator

from alveo.bootstrap.project import _lock_project, registration_status
from alveo.config.models import ConfigModel
from alveo.domain.roles import AgentRole, SchemaV1, TeamTemplate
from alveo.domain.skills import PowerManifest
from alveo.learning.sanitize import _WORDS, _screen
from alveo.security.intake import (
    _MAX_ARCHIVE,
    BundleFile,
    BundleLock,
    IntakeTrust,
    PackageProvenance,
    _destination,
    _publish,
    _read_file,
    _VerifiedBundle,
)
from alveo.storage import owner_storage_location
from alveo.storage._atomic import rename_no_replace

from ._local import RegistryError, decode_definition
from .lifecycle import BundleInputs, Digest, RegistryLifecycle, _Index
from .resolution import CatalogSource, RegistryAudience, RevisionPin, resolve_local_registry
from .skills import _frontmatter

_LICENSES = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "CC0-1.0", "CC-BY-4.0"}
_WORDLIST = _WORDS | {
    "documented",
    "checks",
    "worker",
    "lead",
    "agent",
    "role",
    "support",
    "human",
    "procedure",
    "tasks",
    "steps",
}
_WORDLIST |= {"notice", "license", "copyright"}
_MANIFEST = "portable-manifest.json"
_INDEX = "catalog-index.json"


class ShareGrant(ConfigModel):
    schema_version: SchemaV1
    operation: Literal["export", "import"]
    source: Digest
    target: Digest
    source_lock_sha256: Digest
    trust_sha256: Digest
    export_lock_sha256: Digest | None = None
    share_definitions: Literal[True]
    notice_sha256: Digest | None = None

    @field_validator("share_definitions", mode="before")
    @classmethod
    def _explicit(cls, value: object) -> Literal[True]:
        if value is not True:
            raise ValueError("A sharing grant requires explicit owner opt-in.")
        return True


class Manifest(ConfigModel):
    schema_version: SchemaV1
    source: Digest
    target: Digest
    source_lock_sha256: Digest
    source_archive_sha256: Digest
    export_grant_sha256: Digest
    notice_sha256: Digest | None
    original: Annotated[
        tuple[PackageProvenance, ...], Field(min_length=1, max_length=128, strict=False)
    ]


def _bytes(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _screen_line(value: str, private: set[str]) -> None:
    if (
        _screen(value, private, vocabulary=False)
        or not re.fullmatch(r"[a-zA-Z .,;:!?-]+", value)
        or not re.findall(r"[a-z]+", value.lower())
        or set(re.findall(r"[a-z]+", value.lower())) - _WORDLIST
    ):
        raise RegistryError("Shareable procedure text needs owner generalization.")


def _identifier(value: str, private: set[str]) -> None:
    if _screen(value, private, vocabulary=False) or not re.fullmatch(
        r"[a-z]{1,24}(?:-[a-z]{1,24})*", value
    ):
        raise RegistryError("A definition identifier is unsuitable for sharing.")


def _projection(pin: RevisionPin, raw: bytes, private: set[str]) -> bytes:
    ident = pin.identity
    for value in (ident.namespace, ident.id, pin.source):
        _identifier(value, private)
    if not re.fullmatch(r"\d{1,6}\.\d{1,6}\.\d{1,6}", ident.version) or pin.resources:
        raise RegistryError(
            "Portable definitions require stable releases without companion resources."
        )
    path = PurePosixPath(pin.path)
    if pin.kind == "skill":
        if path.name != "SKILL.md" or path.parent.name != ident.id:
            raise RegistryError("A portable Skill requires its identity-matched SKILL.md.")
        stream = io.BytesIO(raw)
        header = _frontmatter(stream, ident.id)
        if (
            header.metadata
            or header.compatibility
            or header.allowed_tools
            or header.license not in (None, *_LICENSES)
        ):
            raise RegistryError("Portable Skills require reviewed plain-text metadata.")
        _screen_line(header.description, private)
        lines = [
            line.strip() for line in stream.read().decode("utf-8").splitlines() if line.strip()
        ]
        if not lines or len(lines) > 128 or any(len(line) > 1024 for line in lines):
            raise RegistryError("The procedural Skill body is outside the supported bounds.")
        for line in lines:
            _screen_line(line, private)
        front = f"---\nname: {ident.id}\ndescription: {json.dumps(header.description)}\n"
        if header.license:
            front += f"license: {header.license}\n"
        return (front + "---\n" + "\n".join(lines) + "\n").encode()
    if path.suffix not in {".json", ".yaml", ".yml"}:
        raise RegistryError("Select an explicitly typed registry definition.")
    is_json = path.suffix == ".json"
    if pin.kind == "role":
        role = decode_definition(raw, AgentRole, label="role", as_json=is_json)
        if role.capabilities:
            raise RegistryError("Portable roles cannot request capabilities.")
        for field in (
            role.inputs,
            role.outputs,
            role.responsibilities,
            role.prohibited_actions,
            role.handoffs,
            role.escalation,
            role.quality_criteria,
            role.examples,
            (role.mission,),
        ):
            for line in field:
                _screen_line(line, private)
        model: AgentRole | TeamTemplate | PowerManifest = role
    elif pin.kind == "team":
        team = decode_definition(raw, TeamTemplate, label="team", as_json=is_json)
        for line in (team.mission, *team.collaboration):
            _screen_line(line, private)
        for value in (
            team.default_workflow,
            *team.review_gates,
            *(slot.id for slot in team.members),
        ):
            _identifier(value, private)
        model = team
    elif pin.kind == "power":
        power = decode_definition(raw, PowerManifest, label="power", as_json=is_json)
        if (
            power.capabilities
            or power.permissions
            or any(
                c.kind != "skill" or not c.required or c.permissions or c.capabilities
                for c in power.components
            )
        ):
            raise RegistryError("Portable Powers support inert, required Skill definitions only.")
        _screen_line(power.summary, private)
        model = power
    else:
        raise RegistryError("Only role, team, Skill and Power definitions are shareable.")
    if model.identity != ident:
        raise RegistryError("Definition differs from its approved identity.")
    return _bytes(model.model_dump(mode="json"))


def _project(package: _VerifiedBundle, private: set[str]) -> tuple[dict[str, bytes], _Index]:
    data = {str(k): v for k, v in package.files}
    index = decode_definition(data.get(_INDEX, b""), _Index, label="portable index", as_json=True)
    root = index.root
    if root not in index.pins or len({(p.kind, p.identity) for p in index.pins}) != len(index.pins):
        raise RegistryError("The portable root or revision set is ambiguous.")
    provenance = package.lock.provenance
    if (root.identity.id, root.identity.version, root.source, root.sha256) != (
        provenance.package,
        provenance.version,
        provenance.source,
        provenance.revision_sha256,
    ):
        raise RegistryError("The root does not match the reviewed package provenance.")
    original = {
        (item.package, item.version, item.source, item.revision_sha256): item.license
        for item in (provenance, *package.lock.dependencies)
    }
    if (
        set(original)
        != {(p.identity.id, p.identity.version, p.source, p.sha256) for p in index.pins}
        or not set(original.values()) <= _LICENSES
    ):
        raise RegistryError("Every shareable revision requires exact approved license provenance.")
    projected = {}
    pins = []
    mapped_root = None
    for p in index.pins:
        raw = data.get(p.path)
        if (
            raw is None
            or _sha(raw) != p.sha256
            or p.source != root.source
            or p.identity.namespace != root.identity.namespace
        ):
            raise RegistryError(
                "Portable revisions require one authorized namespace and exact bytes."
            )
        output = _projection(p, raw, private)
        path = f"definitions/{p.kind}/{p.identity.id}/" + (
            "SKILL.md" if p.kind == "skill" else "definition.json"
        )
        if path in projected:
            raise RegistryError("Conflicting portable revision slots.")
        projected[path] = output
        pin = p.model_copy(update={"path": path, "sha256": _sha(output)})
        pins.append(pin)
        if p == root:
            mapped_root = pin
    assert mapped_root is not None
    # The standard resolver parses only sanitized declarations in a disposable local tree.
    with TemporaryDirectory(prefix="alveo-portable-") as directory:
        tree = Path(directory).resolve()
        for name, body in projected.items():
            dest = tree / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(body)
        audience = RegistryAudience(tenant="local", user="owner", project="portable")
        source = CatalogSource(
            id=root.source,
            namespace=root.identity.namespace,
            visibility="project",
            tenant=audience.tenant,
            project=audience.project,
            root=tree,
        )
        closure = resolve_local_registry(audience, (source,), tuple(pins), root=mapped_root)
        if len(closure.ordered) != len(pins) or closure.omitted_optional:
            raise RegistryError("Only a complete single-root definition closure may be shared.")
    result = _Index(schema_version=1, root=mapped_root, pins=closure.ordered)
    projected[_INDEX] = _bytes(result.model_dump(mode="json"))
    return projected, result


def _include_notice(
    package: _VerifiedBundle, files: dict[str, bytes], pin: str | None, private: set[str]
) -> None:
    notices = {
        str(path): raw
        for path, raw in package.files
        if re.match(r"(?i)^(?:licen[cs]e|copying|notice)(?:$|[._-])", path.name)
    }
    if not notices and pin is None:
        return
    if set(notices) != {"LICENSE"} or _sha(notices["LICENSE"]) != pin:
        raise RegistryError("Every legal notice requires an exact owner-reviewed transfer pin.")
    raw = notices["LICENSE"]
    if not 1 <= len(raw) <= 8192:
        raise RegistryError("The legal notice needs separate owner review.")
    for line in raw.decode("ascii").splitlines():
        if line.strip():
            _screen_line(line, private)
    files["LICENSE"] = raw


def _archive(files: dict[str, bytes]) -> bytes:
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name, data in sorted(files.items()):
            member = tarfile.TarInfo(name)
            member.size = len(data)
            member.mode = 0o600
            tar.addfile(member, io.BytesIO(data))
    archive = output.getvalue()
    if len(archive) > _MAX_ARCHIVE:
        raise RegistryError("The reviewed transfer exceeds the trusted intake archive limit.")
    return archive


def _outbound(
    package: _VerifiedBundle, grant: ShareGrant, grant_pin: str, private: set[str]
) -> tuple[dict[str, bytes], BundleLock, Manifest, _Index]:
    files, index = _project(package, private)
    original = (
        package.lock.provenance,
        *sorted(package.lock.dependencies, key=lambda v: v.package),
    )
    manifest = Manifest(
        schema_version=1,
        source=grant.source,
        target=grant.target,
        source_lock_sha256=grant.source_lock_sha256,
        source_archive_sha256=package.lock.archive_sha256,
        export_grant_sha256=grant_pin,
        notice_sha256=grant.notice_sha256,
        original=original,
    )
    _include_notice(package, files, grant.notice_sha256, private)
    files[_MANIFEST] = _bytes(manifest.model_dump(mode="json"))
    archive = _archive(files)
    pinned = {(p.identity.id, p.identity.version, p.source): p for p in index.pins}
    projected = tuple(
        origin.model_copy(
            update={
                "revision_sha256": pinned[(origin.package, origin.version, origin.source)].sha256
            }
        )
        for origin in original
    )
    lock = BundleLock(
        schema_version=1,
        archive_sha256=_sha(archive),
        provenance=projected[0],
        dependencies=projected[1:],
        files=tuple(
            BundleFile(path=name, size=len(body), sha256=_sha(body))
            for name, body in sorted(files.items())
        ),
    )
    return (
        {"portable.tar": archive, "portable.lock.json": _bytes(lock.model_dump(mode="json"))},
        lock,
        manifest,
        index,
    )


class PortableRegistry:
    def __init__(self, root: Path, store: Path):
        self.registry = RegistryLifecycle(root, store)
        self.store = self.registry.location[0]
        self.root = self.registry.root
        self.binding = self._binding()

    def _binding(self) -> str:
        status = registration_status(self.root)
        if (
            status.get("status") != "registered"
            or status.get("registration_instance") != self.registry.instance
            or owner_storage_location(self.store) != self.registry.location
        ):
            raise RegistryError("The portable endpoint registration or private store changed.")
        return _sha(_bytes([self.registry.scope_id, status["registration_sha256"]]))

    def _grant(self, operation: Literal["export", "import"], pin: str) -> ShareGrant:
        raw = _read_file(self.store / f"portable-{operation}-authority.json", 65536, trusted=True)
        if _sha(raw) != pin:
            raise RegistryError("The sharing grant differs from its owner-approved pin.")
        grant = decode_definition(raw, ShareGrant, label="owner sharing grant", as_json=True)
        if (
            self.binding != self._binding()
            or grant.operation != operation
            or grant.source == grant.target
            or getattr(grant, "source" if operation == "export" else "target") != self.binding
            or (grant.export_lock_sha256 is not None) != (operation == "import")
        ):
            raise RegistryError(
                "The sharing grant does not authorize this registration and direction."
            )
        return grant

    def _inputs(self, inputs: BundleInputs, grant: ShareGrant) -> _VerifiedBundle:
        package = inputs.verify()
        raw = _read_file(inputs.trust, 1024 * 1024, trusted=True)
        trust = decode_definition(
            raw, IntakeTrust, label="owner intake trust", as_json=inputs.trust.suffix == ".json"
        )
        if (
            grant.trust_sha256 != package.trust_sha256
            or _sha(raw) != package.trust_sha256
            or trust.lock_sha256 != (grant.export_lock_sha256 or grant.source_lock_sha256)
            or (grant.operation == "import" and package.trust_mode != "ed25519")
        ):
            raise RegistryError("An exact independently trusted lock and origin are required.")
        return package

    def _generation(
        self,
        grant: ShareGrant,
        package: _VerifiedBundle,
        manifest: Manifest,
        lock: BundleLock,
        index: _Index,
    ) -> str | None:
        history = self.registry._history(self.registry._journal())
        if not history:
            return None
        revoked = set(history[-1][1].revoked)
        # Intake verified the actual input bytes against this lock and owner trust.
        pins = {
            package.trust_sha256,
            package.lock.archive_sha256,
            grant.export_lock_sha256 or grant.source_lock_sha256,
            grant.source_lock_sha256,
            *(item.sha256 for item in package.lock.files),
            manifest.source_archive_sha256,
            lock.archive_sha256,
            *(o.revision_sha256 for o in manifest.original),
            *(p.sha256 for p in lock.files),
        }
        if revoked & pins:
            raise RegistryError("A selected portable revision has been revoked.")
        origins = {item.package: item for item in manifest.original}
        revisions: dict[tuple[str, str, str, str], RevisionPin] = {
            (pin.kind, *pin.identity.key): pin for pin in index.pins
        }
        for _, observed in history:
            for entry in observed.entries:
                for key, (prior, provenance) in entry.revision_bindings().items():
                    selected = revisions.get(key)
                    if selected is None:
                        continue
                    origin = origins[selected.identity.id]
                    if (
                        prior.source != selected.source
                        or prior.sha256 not in {origin.revision_sha256, selected.sha256}
                        or (provenance and provenance.license != origin.license)
                    ):
                        raise RegistryError(
                            "A known immutable revision has different bytes or provenance."
                        )
        return history[-1][0]

    def _stage(
        self,
        grant: ShareGrant,
        pin: str,
        inputs: BundleInputs,
        package: _VerifiedBundle,
        files: dict[str, bytes],
        lock: BundleLock,
        manifest: Manifest,
        index: _Index,
        approve: str | None,
    ) -> dict[str, object]:
        revision = self._generation(grant, package, manifest, lock, index)
        digest = _sha(_bytes([self.binding, pin, lock.archive_sha256, revision, grant.operation]))
        slot = (
            digest
            if grant.operation == "export"
            else _sha(_bytes([self.binding, index.root.kind, index.root.identity.key]))
        )
        dest = self.store / f"registry-{grant.operation}-{slot}"
        if self._grant(grant.operation, pin) != grant:
            raise RegistryError("The sharing authority changed.")
        with _destination(dest) as (parent, name):
            try:
                os.stat(name, dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise RegistryError("The destination already exists. Its contents were preserved.")
            if approve is not None:
                if approve != digest:
                    raise RegistryError("The reviewed portable transfer changed.")
                material = tuple((PurePosixPath(k), v) for k, v in sorted(files.items()))
                pending = f".portable-{uuid4().hex}"
                _publish(
                    parent,
                    pending,
                    _VerifiedBundle(lock, package.trust_sha256, package.trust_mode, material),
                )
                staged = os.stat(pending, dir_fd=parent, follow_symlinks=False)
                try:
                    if (
                        self._inputs(inputs, grant) != package
                        or self._generation(grant, package, manifest, lock, index) != revision
                        or self._grant(grant.operation, pin) != grant
                    ):
                        raise RegistryError(
                            "The reviewed portable inputs or sharing scope changed."
                        )
                    if not os.path.samestat(
                        staged, os.stat(pending, dir_fd=parent, follow_symlinks=False)
                    ):
                        raise RegistryError("The private staging directory changed.")
                    try:
                        rename_no_replace(parent, pending, parent, name)
                    except FileExistsError:
                        raise RegistryError(
                            "The destination already exists. Its contents were preserved."
                        ) from None
                    os.fsync(parent)
                finally:
                    try:
                        current = os.stat(pending, dir_fd=parent, follow_symlinks=False)
                    except FileNotFoundError:
                        pass
                    else:
                        if os.path.samestat(current, staged):
                            shutil.rmtree(pending, dir_fd=parent)
        return {
            "digest": digest,
            "directory": str(dest),
            "status": "staged" if approve else "preview",
            "archive_sha256": lock.archive_sha256,
            "scope": self.binding,
            "activation": False,
        }

    def export(
        self, inputs: BundleInputs, grant_sha256: str, *, approve: str | None = None
    ) -> dict[str, object]:
        with _lock_project(self.root):
            grant = self._grant("export", grant_sha256)
            package = self._inputs(inputs, grant)
            files, lock, manifest, index = _outbound(
                package, grant, grant_sha256, {self.registry.audience.project}
            )
            return self._stage(
                grant, grant_sha256, inputs, package, files, lock, manifest, index, approve
            )

    def import_bundle(
        self, inputs: BundleInputs, grant_sha256: str, *, approve: str | None = None
    ) -> dict[str, object]:
        with _lock_project(self.root):
            grant = self._grant("import", grant_sha256)
            package = self._inputs(inputs, grant)
            raw = {str(n): v for n, v in package.files}
            manifest = decode_definition(
                raw.get(_MANIFEST, b""), Manifest, label="portable manifest", as_json=True
            )
            projected, index = _project(package, {self.registry.audience.project})
            _include_notice(
                package, projected, grant.notice_sha256, {self.registry.audience.project}
            )
            projected[_MANIFEST] = _bytes(manifest.model_dump(mode="json"))
            pins = (package.lock.provenance, *package.lock.dependencies)
            if (
                raw != projected
                or manifest.notice_sha256 != grant.notice_sha256
                or manifest.source != grant.source
                or manifest.target != grant.target
                or manifest.source_lock_sha256 != grant.source_lock_sha256
                or len(manifest.original) != len(pins)
                or any(
                    a.model_dump(exclude={"revision_sha256"})
                    != b.model_dump(exclude={"revision_sha256"})
                    for a, b in zip(manifest.original, pins, strict=True)
                )
            ):
                raise RegistryError(
                    "The imported closure differs from the authorized portable projection."
                )
            return self._stage(
                grant,
                grant_sha256,
                inputs,
                package,
                projected,
                package.lock,
                manifest,
                index,
                approve,
            )
