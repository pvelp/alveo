"""Verify opt-in worker observations independently of local fixture results."""

import hashlib
import json
import re
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Self, TypedDict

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


@dataclass(frozen=True)
class CampaignReview:
    states: dict[str, str]
    observations: dict[str, Observation]

    @property
    def expires_at(self) -> int | None:
        return min((item.expires_at for item in self.observations.values()), default=None)

    def receipts(self) -> dict[str, str]:
        if "reused" in self.states.values():
            raise ValueError("Every live check requires a distinct output separate from metadata.")
        if not self.observations or self.observations.keys() != self.states.keys():
            raise ValueError("Incomplete, changed or invalid live evidence.")
        now = time.time()
        if any(
            not item.observed_at <= now < item.expires_at for item in self.observations.values()
        ):
            raise ValueError("The live campaign expired during review.")
        return {
            case: hashlib.sha256(item.message()).hexdigest()
            for case, item in self.observations.items()
        }


def review_observations(
    directory: Path, plan: Campaign, profile: str, *, pin_sha256: str | None = None
) -> CampaignReview:
    """Check individual evidence, then recheck the set before reporting any successes."""
    required = sorted(live_profiles(profile))
    if not required:
        raise ValueError("The selected profile has no live campaign.")
    states: dict[str, str] = {}
    observations: dict[str, Observation] = {}
    for case in required:
        try:
            observations[case] = read_observation(directory, plan, case)
        except FileNotFoundError:
            states[case] = "absent"
        except OSError:
            states[case] = "unreadable"
        except (ValueError, RecursionError):
            states[case] = "invalid"

    # Attribute reuse to every participating profile, independent of input order.
    owners: dict[tuple[str, str], str] = {}
    for case, item in observations.items():
        for pin in item.checks.values():
            for key in (("path", pin.path.casefold()), ("digest", pin.sha256)):
                previous = owners.setdefault(key, case)
                if previous != case:
                    states[case] = states[previous] = "reused"
        try:
            if read_observation(directory, plan, case) != item:
                states[case] = "changed"
        except (ValueError, OSError, RecursionError):
            states[case] = "changed"
    if pin_sha256 is not None and load_campaign(directory, pin_sha256, plan.candidate) != plan:
        raise ValueError("The reviewed campaign changed.")
    now = time.time()
    for case, item in observations.items():
        if not item.observed_at <= now < item.expires_at:
            states[case] = "expired"
        states.setdefault(case, "verified")
    return CampaignReview(
        states, {k: v for k, v in observations.items() if states[k] == "verified"}
    )


def campaign_receipts(directory: Path, plan: Campaign, *, profile: str = "full") -> dict[str, str]:
    """Collect all signed cases or reject the campaign as a whole."""
    return review_observations(directory, plan, profile).receipts()


class EvidenceRow(TypedDict):
    version: str
    checks: list[str]
    evidence: str


class EvidenceReport(TypedDict):
    schema_version: int
    profile: str
    evidence_status: str
    release_authorized: bool
    verified: int
    expires_at: int | None
    observations: dict[str, EvidenceRow]


def evidence_readiness(
    profile: str, directory: Path | None, pin: str | None, candidate: str | None
) -> EvidenceReport:
    """Inspect explicit inputs only. Never return operator or output identifiers."""
    required = sorted(live_profiles(profile))
    states = dict.fromkeys(required, "not-run")
    status = "checklist" if required else "not-required"
    review = CampaignReview(states, {})
    if directory is not None or pin is not None or candidate is not None:
        if (
            not required
            or not directory
            or not directory.is_absolute()
            or not pin
            or not re.fullmatch("[0-9a-f]{64}", pin)
            or not candidate
            or not re.fullmatch("[0-9a-f]{64}", candidate)
        ):
            raise ValueError(
                "Select core-codex or full with an absolute campaign directory, "
                "campaign SHA-256 and candidate SHA-256."
            )
        try:
            plan = load_campaign(directory, pin, candidate)
            review = review_observations(directory, plan, profile, pin_sha256=pin)
        except (ValueError, OSError, RecursionError):
            review = CampaignReview(dict.fromkeys(required, "untrusted-campaign"), {})
        status = "verified" if len(review.observations) == len(required) else "incomplete"
    return {
        "schema_version": 1,
        "profile": profile,
        "evidence_status": status,
        "release_authorized": False,
        "verified": len(review.observations),
        "expires_at": review.expires_at,
        "observations": {
            name: {
                "version": REQUIRED[name][0],
                "checks": sorted(REQUIRED[name][1]),
                "evidence": review.states[name],
            }
            for name in required
        },
    }
