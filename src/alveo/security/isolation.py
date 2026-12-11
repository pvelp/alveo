"""ADR-004 worker admission and credential-free inspection of the local profile binding.

The admitted operation would execute a worker. An unqualified profile instead offers
the existing offline profile inventory. Reading installation metadata proves file
identity only. It cannot demonstrate how the worker enforces filesystem or network policy.
"""

import os
import platform
import re
import stat
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path
from typing import Literal

from alveo.bootstrap.discovery import _directory
from alveo.domain.runtime import CapabilityReport, ExecutableIdentity, ProfileBinding
from alveo.providers.runtimes.profiles import assess_profile, runtime_profiles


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
class Admission:
    admitted: bool
    reasons: tuple[str, ...]
    unverified_controls: tuple[str, ...]
    executable_identity_matches: bool
    restricted_route: Literal["metadata-only"] = "metadata-only"
    restricted_command: tuple[str, ...] = ("alveo", "runtime", "profiles", "--json")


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
) -> Admission:
    """Compare separately resolved live facts and pinned runtime inventory before dispatch.

    Conformance is specific to host, runtime, configuration and boundary. The runtime
    inventory currently has no end-to-end qualified enforcement receipts. An adapter's
    self-described verified controls therefore cannot authorize execution.
    """
    if not isinstance(workload, Workload) or not isinstance(profile.boundary, Boundary):
        raise ValueError("Select an explicit worker workload and isolation boundary.")
    if (
        not isinstance(required_controls, frozenset)
        or len(required_controls) > 64
        or any(
            not isinstance(item, str) or not _CONTROL.fullmatch(item) for item in required_controls
        )
    ):
        raise ValueError("Worker control identifiers must be a bounded, immutable selection.")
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
    if pinned is None:
        reasons.append("unknown-profile")
    else:
        assessment = assess_profile(
            replace(pinned, observation=observed), current, frozenset({"sandbox"})
        )
        reasons.extend(assessment.reasons)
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
    return Admission(False, tuple(reasons), tuple(sorted(controls)), matches)
