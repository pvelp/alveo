"""Verify current, pinned validator receipts without running instructions from the project."""

import hashlib
import json
import os
import stat
from pathlib import PurePosixPath
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from alveo.bootstrap.discovery import _directory, _read
from alveo.config.loader import decode_document
from alveo.config.models import ConfigModel, StableId
from alveo.domain.roles import SchemaV1
from alveo.quality.drift import Digest, Requirement, Revision
from alveo.security.verification import ArtifactPin

type Category = Literal["deterministic", "security", "protocol", "platform", "live", "optional"]
type ReviewID = Annotated[str, StringConstraints(pattern=r"^consistency-[a-f0-9]{64}$")]
type Outcome = Literal["pass", "fail", "skip", "not-run"]
type Purpose = Literal["waive", "publish"]
type Signature = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{128}$")]


def signing_bytes(purpose: Purpose, digest: str, subject: str, reason: str) -> bytes:
    return json.dumps(
        ["alveo-release-v1", purpose, digest, subject, reason],
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode()


class Approval(ConfigModel):
    purpose: Purpose
    subject: StableId
    reason: StableId
    signature: Signature

    def verify(self, key: str, digest: str) -> None:
        try:
            from cryptography.exceptions import InvalidSignature
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        except ImportError:
            raise ValueError("Install the registry extra for signed release approvals.") from None
        try:
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(
                bytes.fromhex(self.signature),
                signing_bytes(self.purpose, digest, self.subject, self.reason),
            )
        except (InvalidSignature, ValueError):
            raise ValueError("Invalid owner signature for the selected release decision.") from None


class CheckIdentity(ConfigModel):
    id: StableId
    requirement: Requirement
    review_id: ReviewID
    category: Category


class Gate(CheckIdentity):
    report: ArtifactPin
    waivable: bool = False

    @model_validator(mode="after")
    def optional_only(self) -> Self:
        if self.waivable and self.category != "optional":
            raise ValueError("Mandatory verification cannot be waived.")
        return self


class CheckReport(CheckIdentity):
    schema_version: SchemaV1
    revision: Revision
    project_scope: Digest
    inventory_sha256: Digest
    command_id: StableId
    environment: StableId
    tool: StableId
    tool_version: Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9.+_-]{1,64}$")]
    exit_code: Annotated[int, Field(ge=-255, le=255)] | None
    outcome: Outcome
    output: ArtifactPin

    @model_validator(mode="after")
    def consistent_exit(self) -> Self:
        if (self.exit_code is None) != (self.outcome in ("skip", "not-run")) or (
            self.exit_code == 0
        ) != (self.outcome == "pass"):
            raise ValueError("The reported outcome conflicts with the command status.")
        return self


class CheckResult(CheckReport):
    report: ArtifactPin
    waived: bool


def verify_file(root_fd: int, pin: ArtifactPin) -> None:
    """Bounded streaming hash for distributions, including files above the document limit."""
    path = PurePosixPath(pin.path)
    with _directory(root_fd, path.parent.parts) as parent:
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_nlink != 1
                or not 0 < info.st_size <= 512 * 1024 * 1024
            ):
                raise ValueError("Expected a bounded nonempty release artifact.")
            digest = hashlib.sha256()
            remaining = info.st_size
            while remaining:
                chunk = stream.read(min(remaining, 1024 * 1024))
                if not chunk:
                    raise ValueError("Release artifact truncated during verification.")
                remaining -= len(chunk)
                digest.update(chunk)
            current = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
            if (
                not os.path.samestat(info, current)
                or current.st_ctime_ns != info.st_ctime_ns
                or digest.hexdigest() != pin.sha256
            ):
                raise ValueError("Release artifact changed or does not match the reviewed bytes.")


class EvidenceVerifier:
    def __init__(self, fd: int, scope: str, revision: str, inventory: str) -> None:
        self.fd = fd
        self.scope = scope
        self.revision = revision
        self.inventory = inventory

    def verify(
        self, gate: Gate, waiver: Approval | None, *, policy_sha256: str, owner_key: str
    ) -> CheckResult:
        data = _read(self.fd, PurePosixPath(gate.report.path), 65536)
        if hashlib.sha256(data).hexdigest() != gate.report.sha256:
            raise ValueError("A validator report no longer matches the release plan.")
        report = CheckReport.model_validate(decode_document(data, as_json=True))
        if (
            report.revision != self.revision
            or report.project_scope != self.scope
            or report.inventory_sha256 != self.inventory
            or any(
                getattr(report, field) != getattr(gate, field)
                for field in CheckIdentity.model_fields
            )
        ):
            raise ValueError("A report does not match its approved check, scope or inventory.")
        verify_file(self.fd, report.output)
        if waiver is not None:
            if (
                waiver.purpose != "waive"
                or waiver.subject != gate.id
                or not gate.waivable
                or gate.category != "optional"
                or report.outcome not in ("skip", "not-run")
            ):
                raise ValueError("This result cannot be waived.")
            waiver.verify(owner_key, policy_sha256)
        return CheckResult(**report.model_dump(), report=gate.report, waived=waiver is not None)
