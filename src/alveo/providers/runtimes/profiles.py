"""Credential-free runtime inventory and preflight checks for candidate profiles."""

import os
import re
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

_VERSION = re.compile(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}(?:-[A-Za-z0-9.-]{1,40})?")


_HEADLESS_FLAGS = {
    "codex": frozenset({"--cd", "--json", "--output-schema", "--sandbox"}),
    "claude-code": frozenset(
        {
            "--print",
            "--output-format",
            "--verbose",
            "--json-schema",
            "--permission-mode",
            "--strict-mcp-config",
            "--tools",
        }
    ),
}
_OPTION = re.compile(r"^[ \t]*(?:-[a-zA-Z],[ \t]+)?(--[a-zA-Z0-9-]+)(?=[ \t=]|$)")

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


def _installed_version(provider: str, executable: Path) -> tuple[str | None, str | None]:
    parts = executable.parts
    if (
        provider == "codex"
        and parts[-5:-3] == ("Cellar", "codex")
        and parts[-2:] == ("bin", "codex")
    ):
        candidate, source = parts[-3], "homebrew-installation-path"
    elif provider == "claude-code" and parts[-5:-1] == (".local", "share", "claude", "versions"):
        candidate, source = parts[-1], "native-installation-path"
    else:
        return None, None
    return (candidate, source) if _VERSION.fullmatch(candidate) else (None, None)


def installation_report(
    profile: CapabilityReport, installation: ExecutableIdentity | None
) -> dict[str, object]:
    """Describe version hints without exporting the installation path."""
    detected, source = None, None
    if installation is None:
        status, required = "missing", "Install a supported provider distribution."
    else:
        detected, source = _installed_version(profile.provider, Path(installation.path))
        if detected is None:
            status, required = "version_unverified", "Verify the installed provider version."
        elif detected != profile.candidate_version:
            status, required = "version_mismatch", "Select the pinned candidate version."
        else:
            status, required = "enforcement_unverified", "Verify the selected runtime boundary."
    return {
        "status": status,
        "candidate_version": profile.candidate_version,
        "installation_version": detected,
        "version_source": source,
        "execution_available": False,
        "required": required,
        "unsupported_capabilities": [
            item.capability for item in profile.evidence if item.status == "unsupported"
        ],
    }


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

    reasons = _exclusions(report, current.version if current else None, required, None)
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
    return ProfileDecision(False, tuple(reasons))


def _required_flags(report: CapabilityReport) -> frozenset[str]:
    return (
        _HEADLESS_FLAGS.get(report.provider, frozenset())
        if report.mode == "headless"
        else frozenset()
    )


def _assess_verified_runtime(
    pinned: CapabilityReport,
    required: frozenset[str],
    flags: frozenset[str],
    capabilities: frozenset[str],
    required_flags: frozenset[str],
) -> ProfileDecision:
    """Compare independent observations after the host checks provenance and binding."""
    missing = (_required_flags(pinned) | required_flags) - flags
    reasons = [f"flag-missing:{flag}" for flag in sorted(missing)]
    statuses = {item.capability: item.status for item in pinned.evidence}
    for name in sorted(required):
        status = statuses.get(name, "unknown")
        if status in {"unsupported", "unknown"} or name not in capabilities:
            reasons.append(f"capability-{status}:{name}")
    return ProfileDecision(not reasons, tuple(reasons))


def _exclusions(
    report: CapabilityReport,
    version: str | None,
    required: frozenset[str],
    declared: frozenset[str] | None,
) -> list[str]:
    reasons = ["execution-unqualified", "isolation-unverified"]
    if version is None:
        reasons.append("version-unknown")
    elif version != report.candidate_version:
        reasons.append("version-mismatch")
    flags = _required_flags(report)
    if flags:
        reasons.append("flags-unobserved" if declared is None else "flags-unverified")
        if declared is not None:
            reasons.extend(f"flag-missing:{flag}" for flag in sorted(flags - declared))
    # Adapter assertions and help captures never constitute live capability receipts.
    statuses = {item.capability: item.status for item in report.evidence}
    for capability in sorted(required):
        status = statuses.get(capability, "unknown")
        if status == "verified":
            status = "unverified"
        reasons.append(f"capability-{status}:{capability}")
    return reasons


def _help_flags(path: Path, expected: frozenset[str]) -> frozenset[str]:
    from alveo.security.intake import _read_file

    try:
        text = _read_file(path, 256 * 1024).decode("utf-8")
    except (OSError, ValueError):
        raise ValueError("Select a regular UTF-8 help capture of at most 256 KiB.") from None
    return frozenset(
        match[1]
        for line in text.splitlines()
        if (match := _OPTION.match(line)) and match[1] in expected
    )


def local_preflight(
    profile_id: str,
    *,
    search_path: str,
    required: frozenset[str] = frozenset(),
    help_file: Path | None = None,
) -> dict[str, object]:
    """Inspect one packaged profile without running a command or trusting a help capture."""
    profile = next((p for p in runtime_profiles() if p.profile_id == profile_id), None)
    if profile is None:
        raise ValueError("Select a profile ID from alveo runtime profiles.")
    if not required.issubset(_CAPABILITIES):
        raise ValueError("Select a listed capability from alveo runtime profiles.")
    flags = _required_flags(profile)
    if help_file is not None and not flags:
        raise ValueError("Help captures apply only to headless profiles.")
    installation = discover_executable(profile.provider, search_path=search_path)
    declared = _help_flags(help_file, flags) if help_file is not None else None
    if discover_executable(profile.provider, search_path=search_path) != installation:
        raise ValueError("The runtime installation changed during inspection. Retry.")
    inventory = installation_report(profile, installation)
    version = inventory["installation_version"]
    reasons = _exclusions(
        profile, version if isinstance(version, str) else None, required, declared
    )
    return {
        **profile.to_dict(),
        "command": _NAMES[profile.provider],
        "installation": inventory,
        "required_capabilities": sorted(required),
        "reasons": reasons,
        "flags": {
            "required": sorted(flags),
            "declared": sorted(declared) if declared is not None else None,
            "absent": sorted(flags - declared) if declared is not None else None,
        },
    }


def qualification_matrix() -> dict[str, object]:
    """Describe the release's recorded checks without inspecting accounts or invoking clients."""
    audit_versions = {"codex": "0.46.0", "claude-code": "2.1.296"}
    profiles = []
    for profile in runtime_profiles():
        entry = profile.to_dict()
        checks = ["native-projection"]
        if profile.mode == "headless":
            checks.append("event-stream")
        entry["qualification"] = {
            "fixture": {"format_version": profile.candidate_version, "checks": checks},
            "audit_probe": {
                "version": audit_versions[profile.provider],
                "checks": ["version", "help"],
                "source": "docs/project/integrations.md",
            },
            "live": {"status": "unverified", "tested_versions": entry["tested_versions"]},
        }
        profiles.append(entry)
    return {
        "profiles": profiles,
        "account_access": {"observed": "unknown", "when_required_and_unavailable": "blocked"},
        "handoff_modes": [
            {
                "id": mode,
                "source": source,
                "account": account,
                "delivery": "unverified",
                "execution_available": False,
            }
            for mode, source, account in (
                ("manual-file", "operator-selected-file", "client-dependent"),
                ("work-desktop", "operator-selected-local-folder", "work-entitlement-required"),
                (
                    "work-cloud",
                    "operator-approved-upload-or-connector",
                    "work-entitlement-required",
                ),
            )
        ],
    }
