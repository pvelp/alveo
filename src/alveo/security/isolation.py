"""ADR-004 worker admission and credential-free inspection of the local profile binding.

The admitted operation would execute a worker. An unqualified profile instead offers
the existing offline profile inventory. Reading installation metadata proves file
identity only. It cannot demonstrate how the worker enforces filesystem or network policy.
"""

import os
import platform
import re
import stat
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Literal

from alveo.bootstrap.discovery import _directory
from alveo.domain.runtime import CapabilityReport, ExecutableIdentity, ProfileBinding
from alveo.providers.runtimes.profiles import (
    _assess_verified_runtime,
    assess_profile,
    runtime_profiles,
)


class Workload(StrEnum):
    REPOSITORY_CODE = "repository-code"
    HOOK = "hook"
    PLUGIN = "plugin"
    VALIDATOR = "validator"
    PRIVILEGED_TOOL = "privileged-tool"
    SENSITIVE_CODE = "sensitive-code"


class Boundary(StrEnum):
    NATIVE = "native-runtime"
    ISOLATED_WORKER = "isolated-worker"
    DISPOSABLE_VM = "disposable-vm"
    EQUIVALENT = "equivalent-isolation"


@dataclass(frozen=True, slots=True)
class HostPlatform:
    system: str
    kernel_release: str
    architecture: str

    @classmethod
    def current(cls) -> "HostPlatform":
        return cls(platform.system(), platform.release(), platform.machine())


@dataclass(frozen=True, slots=True)
class WorkerProfile:
    report: CapabilityReport
    host: HostPlatform
    boundary: Boundary


@dataclass(frozen=True, slots=True)
class Probe:
    profile_id: str
    host: HostPlatform
    boundary: Boundary
    workload: Workload
    binding: ProfileBinding


@dataclass(frozen=True, slots=True)
class ControlReceipt:
    """Verified observations supplied by an independent trusted enforcement verifier.

    The verifier checks provenance, the underlying evidence bytes and revocation.
    Neither worker reports nor installation metadata are control receipts.
    """

    probe: Probe
    passed: frozenset[str]
    evidence_sha256: str
    observed_at: datetime
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class RuntimeReceipt:
    """Verified executable-bound observations from the coordinator's trusted verifier.

    The verifier checks provenance, version, executable content, entitlement, flags,
    exercised capabilities and revocation. Never accept these from an adapter.
    """

    probe: Probe
    flags: frozenset[str]
    capabilities: frozenset[str]
    evidence_sha256: str
    observed_at: datetime
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class Admission:
    admitted: bool
    reasons: tuple[str, ...]
    unverified_controls: tuple[str, ...]
    executable_identity_matches: bool
    receipt_sha256: str | None = None
    restricted_route: Literal["metadata-only"] = "metadata-only"
    restricted_command: tuple[str, ...] = ("alveo", "runtime", "profiles", "--json")
    runtime_sha256: str | None = None


_REQUIRED = frozenset(
    {
        "worker-identity",
        "filesystem-roots",
        "shared-git-isolation",
        "network-egress",
        "environment-isolation",
        "credential-isolation",
        "host-socket-isolation",
        "descendant-cleanup",
        "brokered-or-native-mediation",
    }
)
_CONTROL = re.compile(r"[a-z][a-z0-9-]{0,63}")
_DIGEST = re.compile(r"[a-f0-9]{64}")
_FLAG = re.compile(r"--?[A-Za-z][A-Za-z0-9-]{0,62}")


def _names(items: frozenset[str], pattern: re.Pattern[str]) -> bool:
    return (
        isinstance(items, frozenset)
        and len(items) <= 256
        and all(isinstance(item, str) and pattern.fullmatch(item) for item in items)
    )


def _current(receipt: ControlReceipt | RuntimeReceipt, probe: Probe) -> bool:
    return (
        receipt.probe == probe
        and isinstance(receipt.evidence_sha256, str)
        and _DIGEST.fullmatch(receipt.evidence_sha256) is not None
        and isinstance(receipt.observed_at, datetime)
        and isinstance(receipt.expires_at, datetime)
        and receipt.observed_at.utcoffset() is not None
        and receipt.expires_at.utcoffset() is not None
        and receipt.observed_at <= datetime.now(UTC) < receipt.expires_at
    )


def _same_local_executable(identity: ExecutableIdentity) -> bool:
    path = Path(identity.path)
    if not path.is_absolute() or ".." in path.parts or not path.name:
        return False
    try:
        # Descriptor-relative no-follow lookup avoids reading executable content or following
        # a substituted executable link. This observation authorizes no later launch.
        with _directory(None, path.parent.parts[1:]) as fd:
            info = os.stat(path.name, follow_symlinks=False, dir_fd=fd)
    except (OSError, ValueError):
        return False
    return (
        stat.S_ISREG(info.st_mode)
        and bool(info.st_mode & 0o111)
        and identity
        == ExecutableIdentity(
            str(path), info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns
        )
    )


def admit(
    profile: WorkerProfile,
    workload: Workload,
    *,
    current: ProfileBinding | None,
    required_controls: frozenset[str] = frozenset(),
    verify: Callable[[Probe], ControlReceipt | None] | None = None,
    required_capabilities: frozenset[str] = frozenset(),
    required_flags: frozenset[str] = frozenset(),
    qualify: Callable[[Probe], RuntimeReceipt | None] | None = None,
) -> Admission:
    """Compare separately resolved live facts and pinned runtime inventory before dispatch.

    Conformance is specific to host, runtime, configuration and boundary. The runtime
    inventory currently has no end-to-end qualified enforcement receipts. An adapter's
    self-described verified controls therefore cannot authorize execution.
    """
    if not isinstance(workload, Workload) or not isinstance(profile.boundary, Boundary):
        raise ValueError("Select an explicit worker workload and isolation boundary.")
    if not _names(required_controls, _CONTROL) or len(required_controls) > 64:
        raise ValueError("Worker control identifiers must be a bounded, immutable selection.")
    if not _names(required_capabilities, _CONTROL) or not _names(required_flags, _FLAG):
        raise ValueError("Select bounded immutable runtime capabilities and flags.")
    required = required_capabilities | {"sandbox"}
    controls = set(_REQUIRED | required_controls)
    reasons: list[str] = []
    observed = profile.report.observation
    pinned = next(
        (
            p
            for p in runtime_profiles()
            if (p.profile_id, p.provider, p.mode, p.candidate_version)
            == (
                profile.report.profile_id,
                profile.report.provider,
                profile.report.mode,
                profile.report.candidate_version,
            )
        ),
        None,
    )
    assessment = None
    if pinned is None:
        reasons.append("unknown-profile")
    else:
        assessment = assess_profile(replace(pinned, observation=observed), current, required)
        if pinned.mode != "headless":
            reasons.append("not-a-worker-profile")
    if profile.host != HostPlatform.current():
        reasons.append("platform-changed")
    matches = current is not None and _same_local_executable(current.executable)
    if not matches:
        reasons.append("local-executable-changed" if current else "local-executable-unobserved")
    if current is not None and (
        not _DIGEST.fullmatch(current.configuration_digest)
        or not _DIGEST.fullmatch(current.boundary_digest)
    ):
        reasons.append("invalid-binding-digest")
    if workload is Workload.SENSITIVE_CODE:
        controls.add("disposable-vm-or-equivalent")
        if profile.boundary not in (Boundary.DISPOSABLE_VM, Boundary.EQUIVALENT):
            reasons.append("disposable-vm-or-equivalent-required")
    receipt_digest = None
    runtime_digest = None
    if (
        verify is not None
        and pinned is not None
        and pinned.mode == "headless"
        and current is not None
        and current == observed
        and current.version == pinned.candidate_version
        and matches
        and "invalid-binding-digest" not in reasons
        and "platform-changed" not in reasons
        and "disposable-vm-or-equivalent-required" not in reasons
    ):
        probe = Probe(pinned.profile_id, profile.host, profile.boundary, workload, current)
        try:
            receipt = verify(probe)
        except Exception:
            receipt = None
        try:
            runtime = qualify(probe) if qualify is not None else None
        except Exception:
            runtime = None
        matches = _same_local_executable(current.executable)
        if not matches:
            reasons.append("local-executable-changed")
        elif profile.host != HostPlatform.current():
            reasons.append("platform-changed")
        elif (
            isinstance(receipt, ControlReceipt)
            and _current(receipt, probe)
            and isinstance(receipt.passed, frozenset)
            and receipt.passed <= controls
        ):
            receipt_digest = receipt.evidence_sha256
            controls.difference_update(receipt.passed)
            if not controls and (
                isinstance(runtime, RuntimeReceipt)
                and _current(runtime, probe)
                and _names(runtime.flags, _FLAG)
                and _names(runtime.capabilities, _CONTROL)
            ):
                runtime_digest = runtime.evidence_sha256
                assessment = _assess_verified_runtime(
                    pinned, required, runtime.flags, runtime.capabilities, required_flags
                )
            elif qualify is not None:
                reasons.append("runtime-receipt-unverified")
        else:
            reasons.append("control-receipt-unverified")
    if assessment is not None:
        reasons.extend(assessment.reasons)
    admitted = runtime_digest is not None and not reasons and not controls
    return Admission(
        admitted,
        tuple(reasons),
        tuple(sorted(controls)),
        matches,
        receipt_digest,
        runtime_sha256=runtime_digest,
    )
