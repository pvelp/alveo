"""Credential-free runtime inventory and preflight checks for candidate profiles."""

import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from alveo.domain.runtime import (
    CapabilityEvidence,
    CapabilityReport,
    ExecutableIdentity,
    ProfileBinding,
    RuntimeMode,
)

_NAMES = {"codex": "codex", "claude-code": "claude"}
_MODES: tuple[RuntimeMode, ...] = ("external", "interactive", "headless")
_CAPABILITIES = (
    "shell",
    "files",
    "skills",
    "subagents",
    "background-tasks",
    "sandbox",
    "approvals",
    "structured-output",
    "worker-workspaces",
    "external-events",
    "usage",
    "concurrency",
    "cancellation",
    "resume",
    "durable-sessions",
)


def _candidate_evidence(mode: RuntimeMode) -> tuple[CapabilityEvidence, ...]:
    evidence: list[CapabilityEvidence] = []
    for capability in _CAPABILITIES:
        if mode == "external":
            status: Literal["unsupported", "unverified"] = "unsupported"
            reason = "Manual handoff has no ALVEO enforcement or evidence channel."
        elif mode == "headless" and capability == "approvals":
            status = "unsupported"
            reason = "The selected print or exec interface has no configured live approval channel."
        else:
            status = "unverified"
            reason = "Verify in an authenticated run under the exact version and worker boundary."
        evidence.append(CapabilityEvidence(capability, status, reason))
    return tuple(evidence)


def runtime_profiles() -> tuple[CapabilityReport, ...]:
    """Inspect candidate profiles without reading PATH, credentials or runtime configuration."""

    return tuple(
        CapabilityReport(
            profile_id=f"{provider}-{mode}",
            provider=provider,
            mode=mode,
            candidate_version=version,
            entitlement="Entitled native account for user-managed interactive handoff."
            if mode != "headless"
            else headless_entitlement,
            evidence=_candidate_evidence(mode),
        )
        for provider, version, headless_entitlement in (
            ("codex", "0.175.0", "Entitled OpenAI access via a documented authentication method."),
            ("claude-code", "2.1.345", "Entitled API access for packaged third-party automation."),
        )
        for mode in _MODES
    )


def discover_executable(provider: str, *, search_path: str) -> ExecutableIdentity | None:
    """Identify a candidate through file metadata. This never launches the executable."""

    name = _NAMES.get(provider)
    if name is None:
        return None
    absolute_dirs = [entry for entry in search_path.split(os.pathsep) if Path(entry).is_absolute()]
    if not absolute_dirs:
        return None
    located = shutil.which(name, path=os.pathsep.join(absolute_dirs))
    if located is None:
        return None
    try:
        path = Path(located).resolve(strict=True)
        info = path.stat()
        if not stat.S_ISREG(info.st_mode):
            return None
        return ExecutableIdentity(
            str(path), info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns
        )
    except (OSError, RuntimeError):
        return None


@dataclass(frozen=True, slots=True)
class ProfileDecision:
    eligible: bool
    reasons: tuple[str, ...]


def assess_profile(
    report: CapabilityReport,
    current: ProfileBinding | None,
    required: frozenset[str],
) -> ProfileDecision:
    """Explain candidate exclusion without accepting self-reported execution claims."""

    reasons = ["execution-unqualified"]
    if current is None or current.version is None:
        reasons.append("version-unknown")
    elif current.version != report.candidate_version:
        reasons.append("version-mismatch")
    observed = report.observation
    if current is None or observed is None:
        reasons.append("binding-unobserved")
    else:
        if current.executable != observed.executable:
            reasons.append("executable-changed")
        if current.version != observed.version and "version-mismatch" not in reasons:
            if current.version is not None:
                reasons.append("version-changed")
        if current.configuration_digest != observed.configuration_digest:
            reasons.append("configuration-changed")
        if current.boundary_digest != observed.boundary_digest:
            reasons.append("boundary-changed")
    statuses = {item.capability: item.status for item in report.evidence}
    for capability in sorted(required):
        status = statuses.get(capability, "unknown")
        if status != "verified":
            reasons.append(f"capability-{status}:{capability}")
    return ProfileDecision(False, tuple(reasons))
