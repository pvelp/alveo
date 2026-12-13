"""Route owner-scoped delivery and checkpoint one authorized handoff at a time."""

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from secrets import token_hex
from typing import Annotated, Literal, Protocol

from pydantic import StringConstraints

from alveo.bootstrap.discovery import _directory
from alveo.bootstrap.project import registered_manifest, registration_status
from alveo.config.models import SPEC_KIT_CONSTITUTION, ConfigModel, StableId
from alveo.context.feature import _digest
from alveo.domain.canonical import ArtifactRef
from alveo.knowledge.queries import View, open_owner_context
from alveo.orchestration.routing import RiskLevel
from alveo.providers.specs._inspection import LocalInspection, local_path
from alveo.providers.specs.speckit import SpecKitStage, read_speckit_capabilities
from alveo.security.policy import Disposition
from alveo.storage import EventInput, LocalEventStore, ProjectScope

_SHA = re.compile("[0-9a-f]{64}")
_ROLES = {
    "brief": "analyst",
    "epics": "analyst",
    "constitution": "architect-and-appsec",
    "intake": "lead",
    "specify": "analyst",
    "clarify": "analyst",
    "plan": "architect",
    "checklist": "reviewer",
    "tasks": "lead",
    "analyze": "reviewer",
    "schedule": "coordinator",
    "implement": "scoped-executor",
    "verify": "independent-reviewer",
    "converge": "reviewer",
    "release": "release-coordinator",
    "learning": "learning-reviewer",
    "read-only": "reader",
    "trivial-operations": "operator",
}
_PROVIDER = {
    "constitution",
    "specify",
    "clarify",
    "plan",
    "checklist",
    "tasks",
    "analyze",
    "converge",
}


class Change(ConfigModel):
    """Trusted policy assessment. Configuration alone never authorizes execution."""

    run: StableId
    feature: str
    kind: Literal["read-only", "trivial-operations", "bugfix", "feature"]
    policy: Disposition
    risk: RiskLevel
    persistence: Literal["git", "local"]
    integration: Literal["codex", "claude"]
    size: Literal["small", "large"] = "small"
    architecture: bool = False
    behavior: bool = False
    contracts: bool = False
    escalation: bool = False
    allow_repair: bool = False
    trace: Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9._-]{1,64}$")] | None = None


@dataclass(frozen=True)
class Delivery:
    root: Path
    scope: ProjectScope
    registration: str
    change: Change
    stages: tuple[str, ...]
    paths: dict[str, str]
    initial: dict[str, str]
    deviation: str | None
    skills: tuple[SpecKitStage, ...]
    version: str | None
    template: ArtifactRef | None

    @property
    def digest(self) -> str:
        return _digest(
            [
                str(self.root),
                self.registration,
                self.change.model_dump(mode="json"),
                self.stages,
                self.paths,
                self.initial,
                self.deviation,
                [asdict(skill) for skill in self.skills],
                self.version,
                self.template.to_dict() if self.template else None,
            ]
        )


@dataclass(frozen=True)
class Handoff:
    plan: Delivery
    name: str
    role: str
    skill: SpecKitStage | None
    inputs: dict[str, str]
    digest: str

    @property
    def root(self) -> Path:
        return self.plan.root

    @property
    def persistence(self) -> str:
        return self.plan.change.persistence

    @property
    def environment(self) -> dict[str, str]:
        return {
            "SPECIFY_FEATURE_DIRECTORY": self.plan.change.feature,
            "SPECIFY_FEATURE_NO_PERSIST": "1",
        }


class DeliveryBroker(Protocol):
    """Trusted runtime boundary. Verify current owner and policy receipts for each step.

    Return None on unresolved clarification or missing grants. Execute only an authorized
    handoff, enforcing the role, pinned inputs, scoped executor and independent review.
    Release and learning are referrals. They cannot publish or promote by themselves.
    """

    def authorize(self, step: Handoff) -> str | None: ...
    def execute(self, step: Handoff) -> str: ...


@dataclass(frozen=True)
class Progress:
    status: Literal["ready", "waiting-for-user", "completed"]
    stage: str
    evidence: dict[str, object] | None = None


def _snapshot(root: Path, paths: dict[str, str]) -> dict[str, str]:
    result = {}
    with _directory(None, root.parts[1:]) as fd:
        local = LocalInspection(fd)
        for key, path in paths.items():
            raw = local.data(local_path(path, "delivery input"))
            if raw is not None:
                if not raw.strip():
                    raise ValueError(f"Empty delivery input: {key}.")
                result[key] = hashlib.sha256(raw).hexdigest()
    return result


def _template(root: Path) -> ArtifactRef:
    """Follow Spec Kit's override priority and refuse unqualified layer composition."""
    with _directory(None, root.parts[1:]) as fd:
        local = LocalInspection(fd)
        path = local_path(".specify/templates/overrides/spec-template.md", "template")
        raw = local.data(path)
        if raw is None:
            for layer in ("presets", "extensions"):
                folder = local_path(f".specify/{layer}", "template layers")
                for child in local.folders(folder):
                    if any(
                        local.exists(child / name)
                        for name in ("spec-template.md", "templates/spec-template.md")
                    ):
                        raise ValueError("Review composed specification templates manually.")
            path = local_path(".specify/templates/spec-template.md", "template")
            raw = local.data(path)
        if not raw or not raw.strip():
            raise ValueError("The installed specification template is missing.")
        return ArtifactRef("template", path.as_posix(), hashlib.sha256(raw).hexdigest())


def plan_delivery(root: Path, change: Change) -> Delivery:
    return _plan(root.resolve(strict=True), change, None)


def resume_delivery(root: Path, change: Change, store: LocalEventStore) -> Delivery:
    """Recover the initial pins from the first claim or wait, retaining all later drift checks."""
    root = root.resolve(strict=True)
    manifest, _, _ = registered_manifest(root)
    scope = ProjectScope(tenant_id="local", project_id=manifest.project.id)
    events = store.read_events(scope, correlation_id="delivery-" + change.run, limit=1)
    if not events or events[0].actor_id != "delivery-coordinator":
        raise ValueError("Missing original delivery checkpoint.")
    first = json.loads(events[0].payload_json)
    plan = _plan(root, change, first["initial"])
    if plan.digest != first["plan"]:
        raise ValueError("Delivery context changed after the first checkpoint.")
    return plan


def _plan(root: Path, change: Change, initial: dict[str, str] | None) -> Delivery:
    manifest, provider, registration = registered_manifest(root)
    registration = _digest([registration, registration_status(root)["registration_instance"]])
    scope = ProjectScope(tenant_id="local", project_id=manifest.project.id)
    feature = local_path(change.feature, "feature").as_posix()
    if change.policy == Disposition.DENY:
        raise ValueError("Project policy denied delivery.")
    material = (
        change.risk != "low"
        or change.size != "small"
        or change.architecture
        or change.contracts
        or change.behavior
    )
    stages = ["approve-policy"] if change.policy == Disposition.NEEDS_APPROVAL else []
    if change.escalation:
        stages.append("approve-escalation")
    if change.kind in ("read-only", "trivial-operations"):
        if material or change.kind not in manifest.workflow.allow_direct:
            raise ValueError("Direct work is outside project policy.")
        return Delivery(
            root, scope, registration, change, (*stages, change.kind), {}, {}, None, (), None, None
        )
    if provider != "spec-kit":
        raise ValueError("This delivery sequence needs a registered Spec Kit project.")
    links = manifest.specification.canonical_links or {}
    paths = {
        "brief": links.get("overview", "docs/project/index.md"),
        "epics": links.get("backlog", "docs/project/backlog.md"),
        "constitution": SPEC_KIT_CONSTITUTION,
        "specify": f"{feature}/spec.md",
        "plan": f"{feature}/plan.md",
        "tasks": f"{feature}/tasks.md",
        "verify": links.get("evidence", f"{feature}/evidence/review.md"),
    }
    if len(set(paths.values())) != len(paths):
        raise ValueError("Ambiguous delivery input paths.")
    if initial is None:
        initial = _snapshot(root, paths)
    repair = (
        change.kind == "bugfix"
        and not material
        and change.allow_repair
        and change.trace
        and {"specify", "plan", "tasks", "constitution"} <= initial.keys()
    )
    deviation = f"Lightweight repair requested for {change.trace}" if repair else None
    if "constitution" not in initial:
        stages.extend(name for name in ("brief", "epics", "constitution") if name not in initial)
    stages.extend(["approve-constitution", "intake"])
    if change.risk == "high":
        stages.append("approve-risk")
    if repair:
        stages.append("approve-repair")
    else:
        stages.extend(["specify", "clarify", "approve-requirements", "plan"])
        if change.architecture or change.contracts:
            stages.append("approve-architecture")
        stages.extend(["checklist", "tasks", "analyze"])
    stages.extend(
        [
            "schedule",
            "implement",
            "verify",
            "converge",
            "approve-acceptance",
            "approve-release",
            "release",
            "learning",
        ]
    )
    caps = read_speckit_capabilities(root, integration=change.integration)
    skills = tuple(
        skill for skill in caps.stages if skill.stage in stages and skill.stage in _PROVIDER
    )
    missing = (set(stages) & _PROVIDER) - {s.stage for s in skills}
    if missing:
        raise ValueError(f"Unsupported stages require manual review: {sorted(missing)}")
    template = None if repair else _template(root)
    return Delivery(
        root,
        scope,
        registration,
        change,
        tuple(stages),
        paths,
        initial,
        deviation,
        skills,
        caps.version,
        template,
    )


def _completed(plan: Delivery, refs: dict[str, str]) -> Progress:
    evidence = None
    if plan.paths:
        reader = open_owner_context(plan.root, plan.change.feature, view=View.EVIDENCE)
        items = reader.query(View.EVIDENCE, limit=100)["items"]
        if isinstance(items, list):
            evidence = next(
                (
                    item
                    for item in items
                    if item["id"] == plan.paths["verify"] and item["version"] == refs["verify"]
                ),
                None,
            )
        if not evidence:
            raise ValueError("Accepted evidence is unavailable to project knowledge.")
    return Progress("completed", plan.stages[-1], evidence)


def advance(plan: Delivery, store: LocalEventStore, broker: DeliveryBroker) -> Progress:
    """Advance the enclosing lifecycle without acquiring ownership of a provider subflow."""
    if _plan(plan.root, plan.change, plan.initial) != plan:
        raise ValueError("Delivery registration, template or stage changed.")
    head = store.head_sequence(plan.scope)
    key = "delivery-" + plan.change.run
    events = store.read_events(plan.scope, correlation_id=key, limit=100)
    refs = plan.initial
    index = 0
    pending = False
    for event in events:
        body = json.loads(event.payload_json)
        if event.actor_id != "delivery-coordinator" or body["plan"] != plan.digest:
            raise ValueError("Run already belongs to another delivery plan.")
        pending = event.kind == "delivery.claimed"
        if event.kind == "delivery.observed":
            refs = body["refs"]
            index += 1
    if pending:
        raise ValueError("Unknown handoff outcome requires reconciliation.")
    if _snapshot(plan.root, plan.paths) != refs:
        raise ValueError("Canonical delivery input changed.")
    if index == len(plan.stages):
        return _completed(plan, refs)
    name = plan.stages[index]
    skill = next((s for s in plan.skills if s.stage == name), None)
    digest = _digest([plan.digest, index, refs])
    step = Handoff(plan, name, _ROLES.get(name, "owner"), skill, dict(refs), digest)
    grant = broker.authorize(step)
    if grant is None:
        if not events or events[-1].kind != "delivery.waiting":
            store.append(
                plan.scope,
                EventInput(
                    kind="delivery.waiting",
                    actor_id="delivery-coordinator",
                    correlation_id=key,
                    event_id=_digest([digest, "waiting"]),
                    payload={"plan": plan.digest, "stage": name, "initial": dict(plan.initial)},
                ),
                expected_sequence=head,
            )
        return Progress("waiting-for-user", name)
    if (
        not _SHA.fullmatch(grant)
        or _snapshot(plan.root, plan.paths) != refs
        or _plan(plan.root, plan.change, plan.initial) != plan
    ):
        raise ValueError("Approval or delivery inputs changed.")
    claim = _digest([digest, "claim"])
    store.append(
        plan.scope,
        EventInput(
            kind="delivery.claimed",
            actor_id="delivery-coordinator",
            correlation_id=key,
            event_id=claim,
            payload={
                "plan": plan.digest,
                "stage": name,
                "attempt": token_hex(16),
                "grant": grant,
                "initial": dict(plan.initial),
                "deviation": plan.deviation,
            },
        ),
        expected_sequence=head,
    )
    proof = grant if name.startswith("approve-") else broker.execute(step)
    after = _snapshot(plan.root, plan.paths)
    changed = {k for k in plan.paths if refs.get(k) != after.get(k)}
    output = "specify" if name == "clarify" else name
    if (
        not _SHA.fullmatch(proof)
        or changed - {output}
        or (name == "verify" and "verify" not in changed)
        or (output in plan.paths and output not in after)
        or _plan(plan.root, plan.change, plan.initial) != plan
    ):
        raise ValueError("Unverified handoff or unrelated inputs changed. Reconciliation required.")
    store.append(
        plan.scope,
        EventInput(
            kind="delivery.observed",
            actor_id="delivery-coordinator",
            correlation_id=key,
            event_id=_digest([digest, "observed"]),
            causation_id=claim,
            payload={"plan": plan.digest, "stage": name, "proof": proof, "refs": dict(after)},
        ),
    )
    if index + 1 == len(plan.stages):
        return _completed(plan, after)
    return Progress("ready", plan.stages[index + 1])
