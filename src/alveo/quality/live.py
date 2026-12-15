"""Verify opt-in worker observations independently of local fixture results."""

import hashlib
import json
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Annotated, Self

from pydantic import Field, model_validator

from alveo.bootstrap.discovery import _directory
from alveo.config.loader import decode_document
from alveo.config.models import ConfigModel, StableId
from alveo.domain.roles import SchemaV1
from alveo.providers.runtimes.profiles import local_preflight, runtime_profiles
from alveo.quality.drift import Digest
from alveo.quality.evidence import Signature, verify_file
from alveo.quality.profiles import live_profiles
from alveo.security.intake import _read_file
from alveo.security.verification import ArtifactPin

_RUNTIME = frozenset(
    {
        "invocation",
        "usage-availability",
        "structured-output",
        "artifact",
        "isolation",
        "scope-denial",
        "cancellation",
        "resume",
        "exit-status",
    }
)
_STAGE = frozenset(
    {
        "spec-kit-version",
        "stage-dispatch",
        "approval",
        "managed-output",
        "stage-dispositions",
        "canonical-ownership",
    }
)
_SKILL = frozenset(
    {"registry-lock", "activation", "scope-denial", "host-negotiation", "withdrawal"}
)
REQUIRED: dict[str, tuple[str, frozenset[str]]] = {}
for _profile in runtime_profiles():
    if _profile.mode == "headless":
        REQUIRED[_profile.provider] = (
            _profile.candidate_version,
            _RUNTIME
            | (
                {"shell-denial", "non-shell-denial"}
                if _profile.provider == "claude-code"
                else set()
            ),
        )
        REQUIRED["speckit-" + _profile.provider] = (_profile.candidate_version, _STAGE)
        REQUIRED["skill-" + _profile.provider] = (_profile.candidate_version, _SKILL)
REQUIRED.update(
    {
        "openbot": (
            "1.2.16",
            frozenset(
                {
                    "licensed-intelligence",
                    "tenant",
                    "registration",
                    "authentication",
                    "ag-ui-events",
                    "approval-accepted",
                    "approval-denied",
                    "recovery",
                    "policy-gate",
                }
            ),
        ),
        "work-codex": (
            "manual-v1",
            frozenset(
                {
                    "owner-approval",
                    "mode",
                    "client-version",
                    "accessible-files",
                    "read-write",
                    "returned-artifact",
                    "import-review",
                    "unavailable-modes",
                }
            ),
        ),
    }
)


class Campaign(ConfigModel):
    schema_version: SchemaV1
    candidate: Digest
    scope: Digest
    nonce: Digest
    witness: Digest
    reviewer: Digest

    @model_validator(mode="after")
    def independent(self) -> Self:
        if self.witness == self.reviewer:
            raise ValueError("Two independent verified identities are required.")
        return self

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()


class Observation(ConfigModel):
    schema_version: SchemaV1
    campaign: Digest
    profile: StableId
    version: Annotated[str, Field(pattern=r"^[a-zA-Z0-9._-]{1,48}$")]
    observed_at: Annotated[int, Field(gt=0)]
    expires_at: Annotated[int, Field(gt=0)]
    environment: StableId
    checks: Annotated[dict[StableId, ArtifactPin], Field(min_length=1, max_length=32)]

    def message(self) -> bytes:
        payload = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return b"alveo-live-v1\0" + payload.encode()


class _Envelope(ConfigModel):
    observation: Observation
    witness: Signature
    reviewer: Signature


def inspect_local(*, search_path: str) -> dict[str, dict[str, str | None]]:
    probes = {}
    for name in ("codex", "claude-code"):
        result = local_preflight(name + "-headless", search_path=search_path)
        installation = result["installation"]
        if isinstance(installation, dict):
            probes[name] = installation["installation_version"]
    return {
        name: {
            "status": "not-run",
            "expected": version,
            "installed": probes.get(name.removeprefix("speckit-").removeprefix("skill-")),
        }
        for name, (version, _) in REQUIRED.items()
    }


def load_campaign(directory: Path, expected: str, candidate: str) -> Campaign:
    """The owner supplies a separate pin for the campaign, never keys from a report."""
    raw = _read_file(directory / "campaign.json", 8192, trusted=True)
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("The reviewed campaign changed.")
    plan = Campaign.model_validate(decode_document(raw, as_json=True))
    if plan.candidate != candidate:
        raise ValueError("The live campaign is for another candidate.")
    return plan


def _require_distinct_outputs(pins: Iterable[ArtifactPin]) -> None:
    paths = {"campaign.json", *(case + ".json" for case in REQUIRED)}
    digests: set[str] = set()
    for pin in pins:
        path = pin.path.casefold()
        if path in paths or pin.sha256 in digests:
            raise ValueError("Every live check requires a distinct output separate from metadata.")
        paths.add(path)
        digests.add(pin.sha256)


def verify_observation(directory: Path, plan: Campaign, case: str, raw: bytes) -> Observation:
    """Only a successful dual-signed, externally observed check may pass.

    The verifier checks output custody and integrity. Real operator and reviewer
    identities, authorization and the semantics of each observation require
    independent review before the campaign keys are pinned.
    """
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    if case not in REQUIRED or len(raw) > 65536:
        raise ValueError("Invalid live evidence profile or size.")
    envelope = _Envelope.model_validate(decode_document(raw, as_json=True))
    result = envelope.observation
    version, required = REQUIRED[case]
    if (
        plan.witness == plan.reviewer
        or result.campaign != plan.digest
        or result.profile != case
        or result.version != version
        or result.checks.keys() != required
        or not result.observed_at <= time.time() < result.expires_at
        or result.expires_at - result.observed_at > 86400
    ):
        raise ValueError("Stale, incomplete or mismatched live evidence.")
    _require_distinct_outputs(result.checks.values())
    signature = bytes.fromhex(envelope.witness)
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(plan.witness)).verify(
            signature, result.message()
        )
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(plan.reviewer)).verify(
            bytes.fromhex(envelope.reviewer), result.message() + signature
        )
        with _directory(None, directory.absolute().parts[1:]) as fd:
            for pin in result.checks.values():
                verify_file(fd, pin)
    except (OSError, InvalidSignature):
        raise ValueError("Live signatures or their output files could not be verified.") from None
    if result.expires_at <= time.time():
        raise ValueError("Qualification expired while checking evidence.")
    return result


def read_observation(directory: Path, plan: Campaign, case: str) -> Observation:
    if case not in REQUIRED:
        raise ValueError("Unknown observation profile.")
    raw = _read_file(directory / (case + ".json"), 65536, trusted=True)
    result = verify_observation(directory, plan, case, raw)
    current = _read_file(directory / (case + ".json"), 65536, trusted=True)
    if current != raw or verify_observation(directory, plan, case, current) != result:
        raise ValueError("Live evidence changed during verification.")
    return result


def campaign_receipts(directory: Path, plan: Campaign, *, profile: str = "full") -> dict[str, str]:
    """Collect all signed cases or reject the campaign as a whole."""
    required = live_profiles(profile)
    if not required:
        raise ValueError("The selected profile has no live campaign.")
    observations = {case: read_observation(directory, plan, case) for case in sorted(required)}
    _require_distinct_outputs(pin for item in observations.values() for pin in item.checks.values())
    if min(item.expires_at for item in observations.values()) <= time.time():
        raise ValueError("The live campaign expired during review.")
    return {case: hashlib.sha256(item.message()).hexdigest() for case, item in observations.items()}
