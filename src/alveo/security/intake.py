"""Verify locked local bundles and stage inert files in an owner-controlled directory."""

import hmac
import io
import json
import os
import re
import shutil
import stat
import tarfile
import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal, Self
from uuid import uuid4

import yaml
from pydantic import Field, StringConstraints, model_validator

from alveo.bootstrap.discovery import _directory
from alveo.config.loader import decode_document
from alveo.config.models import ConfigModel, StableId
from alveo.domain.roles import SchemaV1, Version
from alveo.storage._atomic import rename_no_replace

_MAX_ARCHIVE = 16 * 1024 * 1024
_MAX_DOCUMENT = 1024 * 1024
_MAX_FILE = 2 * 1024 * 1024
_MAX_MEMBERS = 256
_DEVICE_NAME = re.compile(r"(?:aux|con|nul|prn|com[0-9]|lpt[0-9]|conin\$|conout\$)")
_RESERVED_CHARACTERS = frozenset('/\\:*?"<>|')
_REGULAR_MEMBERS = frozenset({tarfile.REGTYPE, tarfile.AREGTYPE})
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class IntakeError(ValueError):
    """The selected inputs or staging destination failed an intake check."""


class _PlainTarMember(tarfile.TarInfo):
    @classmethod
    def fromtarfile(cls, archive: tarfile.TarFile) -> Self:
        # Inspect the header before the stdlib dispatches extension handlers.
        # Newer CPython versions bypass public frombuf() during that dispatch.
        stream = archive.fileobj
        offset = stream.tell()
        member = cls.frombuf(stream.read(tarfile.BLOCKSIZE), archive.encoding, archive.errors)
        if member.type not in _REGULAR_MEMBERS and member.type != tarfile.DIRTYPE:
            raise IntakeError("The archive contains an unsupported member header.")
        stream.seek(offset)
        return super().fromtarfile(archive)


class PackageProvenance(ConfigModel):
    package: StableId
    version: Version
    source: StableId
    revision_sha256: Digest
    license: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9().+ -]{1,100}$")]


class BundleFile(ConfigModel):
    path: Annotated[str, StringConstraints(min_length=1, max_length=512)]
    size: Annotated[int, Field(ge=0, le=_MAX_FILE)]
    sha256: Digest


class BundleLock(ConfigModel):
    schema_version: SchemaV1
    archive_sha256: Digest
    provenance: PackageProvenance
    dependencies: Annotated[tuple[PackageProvenance, ...], Field(max_length=128, strict=False)] = ()
    files: Annotated[
        tuple[BundleFile, ...], Field(min_length=1, max_length=_MAX_MEMBERS, strict=False)
    ]


class IntakeTrust(ConfigModel):
    """Separately provisioned owner policy for one lock and its dependency sources."""

    schema_version: SchemaV1
    lock_sha256: Digest
    signing_public_key: Digest | None = None
    allow_unsigned_local: bool = False
    dependencies: Annotated[tuple[PackageProvenance, ...], Field(max_length=128, strict=False)] = ()

    @model_validator(mode="after")
    def require_trust(self) -> "IntakeTrust":
        if self.allow_unsigned_local == (self.signing_public_key is not None):
            raise ValueError("Select one trusted signing key or explicit unsigned local intake.")
        return self


@dataclass(frozen=True)
class _VerifiedBundle:
    lock: BundleLock
    trust_sha256: str
    trust_mode: Literal["ed25519", "owner-pinned-local"]
    files: tuple[tuple[PurePosixPath, bytes], ...]


def _read_file(path: Path, limit: int, *, trusted: bool = False) -> bytes:
    path = path.absolute()
    if len(path.parts) < 2 or ".." in path.parts:
        raise IntakeError("Select an explicit local intake file.")
    with _directory(None, path.parts[1:-1]) as parent:
        if trusted:
            _check_owner(parent, write_only=True)
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > limit:
                raise IntakeError("Intake requires a regular one-link file within its byte limit.")
            if trusted:
                _check_owner(fd, write_only=True)
            raw = stream.read(limit + 1)
            if len(raw) > limit or os.fstat(fd).st_ctime_ns != info.st_ctime_ns:
                raise IntakeError("The intake file changed or exceeded its byte limit.")
    return raw


def _check_owner(fd: int, *, write_only: bool = False) -> None:
    info = os.fstat(fd)
    if info.st_uid != os.geteuid() or info.st_mode & (0o022 if write_only else 0o077):
        raise IntakeError("Use an owner-controlled location for intake trust and staging.")


def _document[T: ConfigModel](raw: bytes, path: Path, model: type[T]) -> T:
    try:
        if path.suffix.lower() not in {".json", ".yaml", ".yml"}:
            raise ValueError
        return model.model_validate(decode_document(raw, as_json=path.suffix.lower() == ".json"))
    except (ValueError, RecursionError, yaml.YAMLError):
        raise IntakeError("Invalid, unsupported or unsafe lock or trust document.") from None


def _verify_signature(
    raw: bytes, key: str | None, signature: Path | None
) -> Literal["ed25519", "owner-pinned-local"]:
    if key is None and signature is None:
        return "owner-pinned-local"
    if key is None or signature is None:
        raise IntakeError("A detached signature and its trusted public key are required together.")
    try:
        from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError:
        raise IntakeError(
            "Ed25519 verification requires the registry installation extra."
        ) from None
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(
            _read_file(signature, 64), raw
        )
    except (InvalidSignature, UnsupportedAlgorithm, OSError, ValueError):
        raise IntakeError("The bundle lock signature could not be verified.") from None
    return "ed25519"


def _portable_component(part: str) -> bool:
    normalized = unicodedata.normalize("NFKC", part)
    return (
        bool(part)
        and len(part.encode()) <= 255
        and normalized == normalized.strip()
        and not normalized.endswith(".")
        and not _RESERVED_CHARACTERS.intersection(normalized)
        and _DEVICE_NAME.fullmatch(normalized.casefold().split(".")[0]) is None
    )


def _relative(name: str) -> PurePosixPath:
    parts = name.split("/")
    if (
        not name.isprintable()
        or len(name.encode()) > 512
        or len(parts) > 16
        or name != unicodedata.normalize("NFC", name)
        or not all(_portable_component(part) for part in parts)
    ):
        raise IntakeError("The archive contains an unsafe or non-portable member path.")
    return PurePosixPath(name)


def _check_layout(
    path: PurePosixPath, *, is_file: bool, names: dict[str, tuple[PurePosixPath, bool]]
) -> None:
    for location in (*reversed(path.parents[:-1]), path):
        entry = (location, is_file and location == path)
        folded = unicodedata.normalize("NFKC", location.as_posix()).casefold()
        if names.setdefault(folded, entry) != entry:
            raise IntakeError(
                "The archive contains a case, normalization or file/directory collision."
            )


def _unpack(raw: bytes, lock: BundleLock) -> tuple[tuple[PurePosixPath, bytes], ...]:
    pins: dict[PurePosixPath, BundleFile] = {}
    for file_pin in lock.files:
        path = _relative(file_pin.path)
        if path in pins:
            raise IntakeError("The lock contains duplicate file pins.")
        pins[path] = file_pin
    directories = {ancestor for path in pins for ancestor in path.parents if ancestor.parts}
    names: dict[str, tuple[PurePosixPath, bool]] = {}
    seen: set[PurePosixPath] = set()
    files: dict[PurePosixPath, bytes] = {}
    extracted_size = 0
    data_end = 0
    try:
        # Use the stdlib parser without compressed formats or filesystem extraction APIs.
        with tarfile.open(
            fileobj=io.BytesIO(raw),
            mode="r:",
            encoding="utf-8",
            errors="strict",
            tarinfo=_PlainTarMember,
        ) as tar:
            for index, member in enumerate(tar, start=1):
                if index > _MAX_MEMBERS:
                    raise IntakeError("The archive exceeds its member limit.")
                path = _relative(member.name)
                is_file = member.type in _REGULAR_MEMBERS
                if path in seen:
                    raise IntakeError("The archive contains duplicate members.")
                seen.add(path)
                _check_layout(path, is_file=is_file, names=names)
                blocks = (member.size + tarfile.BLOCKSIZE - 1) // tarfile.BLOCKSIZE
                data_end = member.offset_data + blocks * tarfile.BLOCKSIZE
                if not is_file:
                    if path not in directories or member.size != 0:
                        raise IntakeError("The archive contains an undeclared directory.")
                    continue
                pin = pins.get(path)
                extracted_size += member.size
                if (
                    pin is None
                    or member.size != pin.size
                    or extracted_size > _MAX_ARCHIVE
                    or member.offset_data + member.size > len(raw)
                ):
                    raise IntakeError(
                        "The archive contains an unpinned, truncated or oversized file."
                    )
                stream = tar.extractfile(member)
                assert stream is not None
                with stream:
                    data = stream.read(pin.size + 1)
                if len(data) != pin.size or sha256(data).hexdigest() != pin.sha256:
                    raise IntakeError("An archive file did not match its locked digest.")
                files[path] = data
    except (tarfile.TarError, OSError, UnicodeError, OverflowError, RecursionError):
        raise IntakeError("The bundle is not a supported uncompressed tar archive.") from None
    if files.keys() != pins.keys():
        raise IntakeError("The archive is missing a locked file.")
    trailer = raw[data_end:]
    if len(raw) % tarfile.BLOCKSIZE or len(trailer) < 2 * tarfile.BLOCKSIZE or any(trailer):
        raise IntakeError("The archive trailer contains extra data or missing end markers.")
    return tuple(sorted(files.items()))


def _verified(archive: Path, lock: Path, trust: Path, signature: Path | None) -> _VerifiedBundle:
    trust_bytes = _read_file(trust, _MAX_DOCUMENT, trusted=True)
    policy = _document(trust_bytes, trust, IntakeTrust)
    lock_bytes = _read_file(lock, _MAX_DOCUMENT)
    if sha256(lock_bytes).hexdigest() != policy.lock_sha256:
        raise IntakeError("The bundle lock did not match the owner pin.")
    mode = _verify_signature(lock_bytes, policy.signing_public_key, signature)
    parsed = _document(lock_bytes, lock, BundleLock)
    pinned = {p.package: p for p in policy.dependencies}
    required = {p.package: p for p in parsed.dependencies}
    if (
        len(pinned) != len(policy.dependencies)
        or len(required) != len(parsed.dependencies)
        or parsed.provenance.package in required
        or required != pinned
    ):
        raise IntakeError(
            "The bundle dependencies differ from the independently pinned provenance."
        )
    data = _read_file(archive, _MAX_ARCHIVE)
    if sha256(data).hexdigest() != parsed.archive_sha256:
        raise IntakeError("The archive did not match the locked digest.")
    return _VerifiedBundle(parsed, sha256(trust_bytes).hexdigest(), mode, _unpack(data, parsed))


@contextmanager
def _destination(path: Path) -> Iterator[tuple[int, str]]:
    path = path.absolute()
    if len(path.parts) < 2 or ".." in path.parts or not path.name.isprintable():
        raise IntakeError("Select an explicit new staging directory.")
    with _directory(None, path.parts[1:-1]) as parent:
        _check_owner(parent)
        yield parent, path.name


def _publish(parent: int, destination: str, package: _VerifiedBundle) -> None:
    pending = f".bundle-intake-{uuid4().hex}"
    os.mkdir(pending, dir_fd=parent, mode=0o700)
    original = os.stat(pending, dir_fd=parent, follow_symlinks=False)
    published = False
    try:
        with _directory(parent, (pending,)) as staging:
            created: set[tuple[str, ...]] = {()}
            for path, data in package.files:
                parts = path.parts
                for index in range(1, len(parts)):
                    directory = parts[:index]
                    if directory not in created:
                        with _directory(staging, directory[:-1]) as inside:
                            os.mkdir(directory[-1], mode=0o700, dir_fd=inside)
                        created.add(directory)
                with _directory(staging, parts[:-1]) as inside:
                    fd = os.open(
                        parts[-1],
                        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                        dir_fd=inside,
                        mode=0o600,
                    )
                    with os.fdopen(fd, "wb") as stream:
                        stream.write(data)
                        stream.flush()
                        os.fsync(stream.fileno())
            for directory in sorted(created, key=len, reverse=True):
                with _directory(staging, directory) as descriptor:
                    os.fsync(descriptor)
        active = os.stat(pending, dir_fd=parent, follow_symlinks=False)
        if not os.path.samestat(original, active):
            raise IntakeError("The staged directory changed before publication.")
        rename_no_replace(parent, pending, parent, destination)
        published = True
        os.fsync(parent)
    except FileExistsError:
        raise IntakeError(
            "The staging directory already exists. Its contents were preserved."
        ) from None
    finally:
        if not published:
            with suppress(FileNotFoundError):
                active = os.stat(pending, dir_fd=parent, follow_symlinks=False)
                if os.path.samestat(original, active):
                    shutil.rmtree(pending, dir_fd=parent)


def inspect_bundle(
    archive: Path,
    lock: Path,
    trust: Path,
    *,
    signature: Path | None = None,
    stage: Path | None = None,
    approve_plan: str | None = None,
) -> dict[str, object]:
    """Inspect an approved bundle or atomically stage verified inert bytes after review."""
    package = _verified(archive, lock, trust, signature)
    result = package.lock.model_dump(mode="json")
    result.update(trust=package.trust_mode, status="verified", trust_sha256=package.trust_sha256)
    if stage is None:
        if approve_plan is not None:
            raise IntakeError("A staging destination is required with an approval digest.")
        return result
    with _destination(stage) as (parent, name):
        identity = os.fstat(parent)
        result["destination"] = str(stage.absolute())
        review = json.dumps(
            {**result, "parent": (identity.st_dev, identity.st_ino)}, sort_keys=True
        )
        digest = sha256(review.encode()).hexdigest()
        result["digest"] = digest
        if approve_plan is not None:
            if not approve_plan.isascii() or not hmac.compare_digest(digest, approve_plan):
                raise IntakeError("The reviewed bundle staging plan changed.")
            _publish(parent, name, package)
            result["status"] = "staged"
        return result
