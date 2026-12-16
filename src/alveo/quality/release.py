"""Prepare private, versioned release records from an independently pinned plan."""

import hashlib
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal, Self, get_args
from unicodedata import normalize

from pydantic import Field, TypeAdapter, model_validator

from alveo.bootstrap.discovery import _read
from alveo.bootstrap.project import _lock_project
from alveo.config.loader import decode_document
from alveo.config.models import ConfigModel, StableId
from alveo.domain.roles import SchemaV1, Version
from alveo.orchestration.runs import _digest, _project
from alveo.quality.converge import Trace, converge
from alveo.quality.drift import Digest, DriftJournal, Revision
from alveo.quality.evidence import Approval, CheckResult, EvidenceVerifier, Gate, verify_file
from alveo.quality.live import CampaignReview, load_campaign, review_observations
from alveo.quality.profiles import (
    Profile,
    live_profiles,
    required_checks,
    verify_installations,
    verify_suite,
    verify_wsl_receipt,
)
from alveo.security.verification import ArtifactPin
from alveo.storage import LocalEventStore

type ReleaseVersion = (
    Version
    | Annotated[
        str,
        Field(
            pattern=(
                r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
                r"(\.dev|a|b|rc)(0|[1-9][0-9]*)$"
            ),
            max_length=64,
        ),
    ]
)

type ArtifactKind = Literal[
    "wheel",
    "sdist",
    "sbom",
    "license",
    "notices",
    "instructions",
    "changes",
    "limits",
    "security-policy",
    "api-reference",
    "catalog",
    "ci",
    "examples",
    "recovery",
    "checklist",
]


class Artifact(ArtifactPin):
    kind: (
        ArtifactKind | Literal["checksums", "constraints", "sidecar-image", "sidecar-requirements"]
    )


def _unique(paths: list[str]) -> None:
    if len({normalize("NFC", p.casefold()) for p in paths}) != len(paths):
        raise ValueError("Release artifacts and evidence require distinct paths.")


class ReleasePlan(ConfigModel):
    schema_version: SchemaV1
    version: ReleaseVersion
    project_scope: Digest
    revision: Revision
    owner_key: Digest
    destination_sha256: Digest | None = None
    profile: Profile | None = None
    candidate_sha256: Digest | None = None
    campaign_sha256: Digest | None = None
    artifacts: Annotated[tuple[Artifact, ...], Field(min_length=1, max_length=128, strict=False)]
    checks: Annotated[tuple[Gate, ...], Field(min_length=1, max_length=256, strict=False)]

    @model_validator(mode="after")
    def complete(self) -> Self:
        expected = set(get_args(ArtifactKind.__value__))
        if (self.profile is None) != (self.candidate_sha256 is None):
            raise ValueError("A named release needs a pinned source candidate.")
        if (self.profile in ("core-codex", "full")) != (self.campaign_sha256 is not None):
            raise ValueError("Pin the live campaign only for profiles requiring workers.")
        if self.profile:
            expected.update({"checksums", "constraints"})
            if self.profile == "full":
                expected.update({"sidecar-image", "sidecar-requirements"})
            mandatory = required_checks(self.profile)
            actual = {gate.id: gate.category for gate in self.checks}
            if not mandatory.items() <= actual.items() or any(
                category in ("platform", "live") and key not in mandatory
                for key, category in actual.items()
            ):
                raise ValueError("Missing or unexpected checks for this release profile.")
        if expected != {a.kind for a in self.artifacts}:
            raise ValueError("The reviewed release inventory is incomplete.")
        if len(set(c.id for c in self.checks)) != len(self.checks):
            raise ValueError("Check IDs must be unique.")
        if not {"deterministic", "security"} <= {c.category for c in self.checks}:
            raise ValueError("Deterministic and security verification are mandatory.")
        required = {(c.requirement, c.review_id) for c in self.checks if c.category != "optional"}
        if any((c.requirement, c.review_id) not in required for c in self.checks):
            raise ValueError("Each accepted requirement review needs a mandatory check.")
        _unique([a.path for a in self.artifacts] + [c.report.path for c in self.checks])
        return self

    @staticmethod
    def inventory_digest(
        version: str,
        artifacts: object,
        *,
        profile: Profile | None = None,
        candidate_sha256: str | None = None,
    ) -> str:
        inventory = TypeAdapter(list[Artifact]).validate_python(artifacts)
        if (profile is None) != (candidate_sha256 is None):
            raise ValueError("Pin both profile and candidate.")
        data: list[object] = [version, [a.model_dump(mode="json") for a in inventory]]
        if profile:
            data.extend([profile, candidate_sha256])
        return _digest(data)


class ReleaseRecord(ConfigModel):
    schema_version: SchemaV1 = 1
    status: Literal["prepared"] = "prepared"
    version: ReleaseVersion
    revision: Revision
    project_scope: Digest
    policy_sha256: Digest
    destination_sha256: Digest | None
    candidate_sha256: Digest | None = Field(default=None, exclude_if=lambda value: value is None)
    scope: Profile | Literal["reviewed-inventory"] = "reviewed-inventory"
    traces: tuple[Trace, ...]
    artifacts: tuple[Artifact, ...]
    checks: tuple[CheckResult, ...]
    waivers: tuple[Approval, ...]
    verified_checks: tuple[StableId, ...]


class ReleaseAssembler:
    """The owner selects the expected plan hash independently of the untrusted files."""

    def __init__(self, root: Path, store: LocalEventStore) -> None:
        self.journal = DriftJournal(root, store)
        self.store = store

    def prepare(
        self,
        raw: bytes,
        *,
        policy_sha256: str,
        approvals: tuple[Approval, ...] = (),
        record_verification: bool = False,
        profile: str | None = None,
        campaign: Path | None = None,
    ) -> dict[str, object]:
        if len(raw) > 1024 * 1024 or hashlib.sha256(raw).hexdigest() != policy_sha256:
            raise ValueError("Review and pin the exact release plan before verification.")
        plan = ReleasePlan.model_validate(decode_document(raw, as_json=True))
        if profile is not None and profile != plan.profile:
            raise ValueError("The selected release profile does not match the plan.")
        if (campaign is None) != (plan.campaign_sha256 is None):
            raise ValueError("Provide a campaign directory only for live profiles.")
        if plan.project_scope != self.journal.scope.project_id:
            raise ValueError("The plan belongs to another checkout.")
        waivers = {a.subject: a for a in approvals if a.purpose == "waive"}
        intent = next((a for a in approvals if a.purpose == "publish"), None)
        if len(waivers) + int(intent is not None) != len(approvals) or not set(waivers).issubset(
            c.id for c in plan.checks
        ):
            raise ValueError("Unexpected or duplicate owner decision.")
        with _lock_project(self.journal.root) as fd:
            project = _project(self.journal.root)
            head = self.store.head_sequence(self.journal.scope)
            record = self._inspect(fd, plan, policy_sha256, waivers, campaign)
            if (
                self._inspect(fd, plan, policy_sha256, waivers, campaign) != record
                or _project(self.journal.root) != project
                or self.store.head_sequence(self.journal.scope) != head
            ):
                raise ValueError("The release inputs changed. Review the current revision.")
            result = self._report(record, intent, plan)
            if record_verification and result["status"] == "prepared":
                from alveo.orchestration.hook_lifecycle import receipt

                self.store.append(
                    self.journal.scope,
                    receipt(
                        self.journal.scope,
                        project.registration_instance,
                        "release.verified",
                        str(result["record_sha256"]),
                        record.traces[0].review_id,
                    ),
                    expected_sequence=head,
                )
            return result

    @staticmethod
    def _report(
        record: ReleaseRecord, intent: Approval | None, plan: ReleasePlan
    ) -> dict[str, object]:
        if any(c.outcome != "pass" and not c.waived for c in record.checks):
            return {
                "status": "blocked",
                "published": False,
                "checks": [c.model_dump(mode="json") for c in record.checks],
            }
        data = record.model_dump(mode="json")
        digest = _digest(data)
        if intent:
            if plan.destination_sha256 is None:
                raise ValueError("An external intent requires an exact pinned destination.")
            intent.verify(plan.owner_key, digest)
        return {
            "status": "prepared",
            "record": data,
            "record_sha256": digest,
            "published": False,
            "publication_authorized": False,
            "publication_intent": intent.model_dump(mode="json") if intent else None,
        }

    def _inspect(
        self,
        fd: int,
        plan: ReleasePlan,
        policy_sha256: str,
        waivers: dict[str, Approval],
        campaign: Path | None,
    ) -> ReleaseRecord:
        traces = converge(self.journal, self.store, plan.revision, plan.checks)
        for artifact in plan.artifacts:
            verify_file(fd, artifact)
        verifier = EvidenceVerifier(
            fd,
            plan.project_scope,
            plan.revision,
            plan.inventory_digest(
                plan.version,
                list(plan.artifacts),
                profile=plan.profile,
                candidate_sha256=plan.candidate_sha256,
            ),
        )
        checks = tuple(
            verifier.verify(
                c, waivers.get(c.id), policy_sha256=policy_sha256, owner_key=plan.owner_key
            )
            for c in plan.checks
        )
        _unique(
            [a.path for a in plan.artifacts]
            + [c.report.path for c in checks]
            + [c.output.path for c in checks]
        )
        if plan.profile:
            from alveo.quality.scenarios import candidate_digest

            review = _inspect_profile(fd, plan, checks, campaign)
            if candidate_digest(self.journal.root) != plan.candidate_sha256:
                raise ValueError("The reviewed source candidate changed.")
            if review is not None:
                review.receipts()
        return ReleaseRecord(
            candidate_sha256=plan.candidate_sha256,
            scope=plan.profile or "reviewed-inventory",
            version=plan.version,
            revision=plan.revision,
            project_scope=plan.project_scope,
            policy_sha256=policy_sha256,
            destination_sha256=plan.destination_sha256,
            traces=traces,
            artifacts=plan.artifacts,
            checks=checks,
            waivers=tuple(waivers[k] for k in sorted(waivers)),
            verified_checks=tuple(c.id for c in checks if c.outcome == "pass"),
        )


def _pinned(fd: int, pin: ArtifactPin) -> bytes:
    raw = _read(fd, PurePosixPath(pin.path), 1024 * 1024)
    if hashlib.sha256(raw).hexdigest() != pin.sha256:
        raise ValueError("Verification input changed.")
    return raw


def _inspect_profile(
    fd: int, plan: ReleasePlan, checks: tuple[CheckResult, ...], campaign: Path | None
) -> CampaignReview | None:
    profile, candidate = plan.profile, plan.candidate_sha256
    if profile is None or candidate is None:
        raise ValueError("Missing release profile.")
    names = {
        "wheel": f"alveo_cli-{plan.version}-py3-none-any.whl",
        "sdist": f"alveo_cli-{plan.version}.tar.gz",
        "sbom": "sbom.cdx.json",
        "constraints": "constraints.txt",
        "checksums": "SHA256SUMS",
    }
    if profile == "full":
        names.update(
            {"sidecar-image": "sidecar.oci.tar", "sidecar-requirements": "sidecar-requirements.txt"}
        )
    files = [a for a in plan.artifacts if a.kind in names]
    if len(files) != len(names) or any(PurePosixPath(a.path).name != names[a.kind] for a in files):
        raise ValueError("Unexpected distribution names or duplicate artifacts.")
    pins = {a.kind: a for a in files}
    manifest = pins.pop("checksums")
    expected = "".join(
        f"{pins[k].sha256}  {names[k]}\n" for k in sorted(pins, key=lambda k: names[k])
    )
    if _pinned(fd, manifest) != expected.encode():
        raise ValueError("The checksum inventory does not match the distribution.")
    packages = {names[k]: pins[k].sha256 for k in ("wheel", "sdist")}
    receipts = {}
    review = None
    if live_profiles(profile):
        if campaign is None or plan.campaign_sha256 is None:
            raise ValueError("Missing signed observations.")
        try:
            reviewed = load_campaign(campaign, plan.campaign_sha256, candidate)
            review = review_observations(
                campaign, reviewed, profile, pin_sha256=plan.campaign_sha256
            )
            receipts = review.receipts()
        except ImportError:
            raise ValueError("Install the registry extra for live verification.") from None
    for result in checks:
        if result.outcome != "pass":
            continue
        if result.id == "local-suite":
            verify_suite(_pinned(fd, result.output), profile, candidate, receipts)
        elif result.category == "platform":
            if result.environment != result.id:
                raise ValueError("Platform check ran in an unexpected environment.")
            if result.id == "wsl2":
                verify_wsl_receipt(_pinned(fd, result.output), candidate, plan.revision, packages)
            else:
                verify_installations(
                    _pinned(fd, result.output), profile, result.id, plan.version, packages
                )
    return review
