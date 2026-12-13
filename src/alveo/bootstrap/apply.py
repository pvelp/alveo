"""Read-only evidence for registration and exact owner-reviewed instruction edits."""

import hashlib
from pathlib import PurePosixPath
from typing import Annotated

from pydantic import StringConstraints

from alveo.bootstrap.discovery import DiscoveryReport, Evidence, _read
from alveo.config.models import SPEC_KIT_CONSTITUTION, ConfigModel

type _Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]


class AdoptionLock(ConfigModel):
    """Pins at original setup. Live provider and registry checks remain independent."""

    manifest_sha256: _Digest
    canonical_sha256: dict[str, _Digest]
    packaged_team_sha256: _Digest | None = None


def adoption_report(
    fd: int, discovery: DiscoveryReport, provider: str, evidence: tuple[Evidence, ...]
) -> dict[str, object]:
    """Describe the selected root only. No user-authored text enters this report."""
    local = [item for item in discovery.evidence if item.workspace == "."]
    instructions = [item.path for item in local if item.kind == "instruction"]
    proposals: list[dict[str, object]] = []
    hashes: dict[str, str] = {}

    def propose(kind: str, reason: str, action: str, *paths: str) -> None:
        proposals.append(
            {
                "kind": kind,
                "reason": reason,
                "action": action,
                "paths": list(paths),
                "status": "requires-owner-review",
            }
        )

    for issue in discovery.disagreements:
        if issue.kind == "instruction-precedence" and set(issue.paths).issubset(instructions):
            propose(issue.kind, "multiple-instructions", issue.decision, *issue.paths)
    if provider != "none" and not discovery.provider_inventory_complete:
        propose("provider-inventory", "incomplete", "Review coverage before adding artifacts.")
    elif provider == "spec-kit":
        paths = {item.path for item in evidence}
        specs = sorted(path for path in paths if PurePosixPath(path).name == "spec.md")
        if SPEC_KIT_CONSTITUTION not in paths:
            propose("constitution", "missing", "Propose a constitution.", SPEC_KIT_CONSTITUTION)
        if not specs:
            propose("specification", "missing", "Select a feature and propose its specification.")
        remaining = 16 * 1024 * 1024
        for path in ([SPEC_KIT_CONSTITUTION] if SPEC_KIT_CONSTITUTION in paths else []) + specs:
            kind = "constitution" if path == SPEC_KIT_CONSTITUTION else "specification"
            try:
                content = _read(fd, PurePosixPath(path), min(remaining, 1024 * 1024))
                remaining -= len(content)
                hashes[path] = hashlib.sha256(content).hexdigest()
                text = content.decode("utf-8-sig").strip()
            except (OSError, ValueError):
                propose(kind, "unverified", "Verify the existing file before editing.", path)
                continue
            if not text:
                propose(kind, "empty", "Propose content for the existing file.", path)
            elif any(
                token in text
                for token in ("[PROJECT_NAME]", "[PRINCIPLE_1_NAME]", "[FEATURE NAME]")
            ):
                propose(kind, "template", "Review unresolved template fields.", path)
    elif provider != "none" and not evidence:
        propose("provider-configuration", "missing", "Confirm provider configuration.")
    return {
        "instructions": instructions,
        "dependency_locks": [item.path for item in local if item.kind == "dependency-lock"],
        "components": [
            item.to_dict() for item in discovery.components if item.repository in {None, "."}
        ],
        "canonical_sha256": hashes,
        "review_proposals": proposals,
    }
