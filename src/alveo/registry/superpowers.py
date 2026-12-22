"""Read-only Superpowers mappings and release-pinned, inert local Skill bundles."""

import hashlib
import json
import tarfile
from dataclasses import dataclass
from importlib.resources import files
from io import BytesIO

from alveo.domain.roles import DefinitionRef
from alveo.domain.runtime import CapabilityReport
from alveo.orchestration.runs import _project
from alveo.providers.runtimes.profiles import assess_profile
from alveo.providers.specs.aidlc_bridge import AidlcSpecBinding, bind_speckit_lifecycle
from alveo.registry._local import RegistryError
from alveo.registry.resolution import ResourcePin, RevisionPin
from alveo.registry.skills import _discover_header
from alveo.security.approvals import EffectAuthority, EffectIntent
from alveo.security.authority import AuthorityRole, authorize_action
from alveo.security.gates import _checked_requirements, evaluate_gate
from alveo.security.intake import BundleFile, BundleLock, PackageProvenance
from alveo.security.policy import Action, Disposition, GateKind, Principal

_ASSETS = files("alveo.registry").joinpath("superpowers_assets")
_INDEX = "c3558aa73eeef3ffc6ca006e9892f9025fc7363d8705b02ea7dcdc14f826e84e"
_NOTICE = "a37e0e9697144819e1d965176ac4ae5bc3fa02d11e7812036bbcadf6dafe2400"
_RELEASE = "7.0.2"
_COMMIT = "22f0b463e7a5e579904dd6211a520321035526f7"
_SOURCE = {
    "repository": "https://github.com/obra/superpowers",
    "commit": _COMMIT,
    "release": _RELEASE,
    "license": "MIT",
}


@dataclass(frozen=True, slots=True)
class _Practice:
    stage: str
    targets: tuple[str, ...]
    tools: tuple[str, ...]
    checks: tuple[str, ...] = ()
    unsupported: tuple[str, ...] = ()


_PRACTICES = {
    "brainstorming": _Practice(
        "requirements-analysis", ("spec",), ("approvals",), unsupported=("visual-companion",)
    ),
    "writing-plans": _Practice("delivery-planning", ("plan", "tasks"), ("approvals",)),
    "test-driven-development": _Practice("code-generation", ("tasks",), ("shell",), ("tdd",)),
    "systematic-debugging": _Practice(
        "code-generation", ("tasks",), ("shell",), unsupported=("find-polluter",)
    ),
    "subagent-driven-development": _Practice(
        "code-generation",
        ("plan", "tasks"),
        ("shell", "subagents", "worker-workspaces"),
        ("tdd", "review"),
        ("task-brief", "review-package", "sdd-repo", "sdd-workspace"),
    ),
    "requesting-code-review": _Practice(
        "build-and-test", ("spec", "plan", "tasks"), ("shell", "subagents"), ("review",)
    ),
    "receiving-code-review": _Practice(
        "build-and-test", ("spec", "plan", "tasks"), ("shell",), ("review",)
    ),
    "verification-before-completion": _Practice(
        "build-and-test", ("tasks",), ("shell",), ("verification",)
    ),
    "using-git-worktrees": _Practice("code-generation", ("tasks",), ("shell", "worker-workspaces")),
}


def _asset(path: str, digest: str) -> bytes:
    try:
        with _ASSETS.joinpath(*path.split("/")).open("rb") as stream:
            raw = stream.read(65537)
    except OSError:
        raise RegistryError("A packaged Superpowers asset is unavailable.") from None
    if len(raw) > 65536 or hashlib.sha256(raw).hexdigest() != digest:
        raise RegistryError("Superpowers asset integrity check failed.")
    return raw


def _pin(name: str, pins: dict[str, str]) -> RevisionPin:
    if name not in _PRACTICES:
        raise RegistryError("Select a mapped Superpowers Skill.")
    prefix = f"skills/{name}/"
    path = prefix + "SKILL.md"
    return RevisionPin(
        kind="skill",
        source="obra-superpowers",
        identity=DefinitionRef(namespace="superpowers", id=name, version=_RELEASE),
        path=path,
        sha256=pins[path],
        resources=tuple(
            ResourcePin(path=key.removeprefix(prefix), sha256=digest)
            for key, digest in pins.items()
            if key.startswith(prefix) and key != path
        ),
    )


def _verified_files(pin: RevisionPin) -> dict[str, bytes]:
    prefix = pin.path.removesuffix("SKILL.md")
    return {
        pin.path: _asset(pin.path, pin.sha256),
        **{prefix + item.path: _asset(prefix + item.path, item.sha256) for item in pin.resources},
    }


def verified_superpowers_pins(names: tuple[str, ...]) -> tuple[RevisionPin, ...]:
    """Verify selected procedures and companions locally, returning only their metadata."""
    _asset("LICENSE", _NOTICE)
    index = json.loads(_asset("pins.json", _INDEX))
    pins = tuple(_pin(name, index) for name in names)
    for pin in pins:
        _verified_files(pin)
    return pins


def superpowers_bundle(name: str) -> tuple[bytes, bytes]:
    """Compile archive and lock bytes for RegistryLifecycle. Trust is supplied independently."""
    notice = _asset("LICENSE", _NOTICE)
    pins = json.loads(_asset("pins.json", _INDEX))
    pin = _pin(name, pins)
    definition = pin.model_dump(mode="json")
    index = {"schema_version": 1, "root": definition, "pins": [definition]}
    contents = {
        "LICENSE": notice,
        "upstream.json": json.dumps(_SOURCE, sort_keys=True).encode(),
        "catalog-index.json": json.dumps(index, sort_keys=True).encode(),
        **_verified_files(pin),
    }
    buffer = BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for path, data in contents.items():
            item = tarfile.TarInfo(path)
            item.size = len(data)
            item.mode = 0o600
            tar.addfile(item, BytesIO(data))
    archive = buffer.getvalue()
    lock = BundleLock(
        schema_version=1,
        archive_sha256=hashlib.sha256(archive).hexdigest(),
        provenance=PackageProvenance(
            package=name,
            source=pin.source,
            version=_RELEASE,
            revision_sha256=pin.sha256,
            license="MIT",
        ),
        files=tuple(
            BundleFile(path=path, size=len(data), sha256=hashlib.sha256(data).hexdigest())
            for path, data in contents.items()
        ),
    )
    return archive, lock.model_dump_json().encode()


def _require_current(binding: AidlcSpecBinding) -> None:
    current = bind_speckit_lifecycle(
        binding.feature.cwd, binding.feature.feature, binding.task, depth=binding.depth
    )
    if current != binding:
        raise RegistryError("The selected canonical task binding is stale.")


def practice_requirements(names: tuple[str, ...]) -> tuple[list[str], list[str]]:
    """Describe the exact existing capability and check set without granting it."""
    required = {"files", "skills"}
    checks: set[str] = set()
    for name in names:
        required.update(_PRACTICES[name].tools)
        checks.update(_PRACTICES[name].checks)
    return sorted(required), sorted(checks)


def superpowers_profile(
    report: CapabilityReport, binding: AidlcSpecBinding | None = None
) -> dict[str, object]:
    """Show compatibility and canonical proposal targets without emitting Skill instructions."""
    notice = _asset("LICENSE", _NOTICE)
    pins = json.loads(_asset("pins.json", _INDEX))
    skills: dict[str, dict[str, object]] = {}
    profile: dict[str, object] = {
        "schema_version": 1,
        **_SOURCE,
        "notice": notice.decode(),
        "profile": report.profile_id,
        "skills": skills,
        "execution_available": False,
    }
    if binding:
        _require_current(binding)
        profile.update(
            canonical_provider="spec-kit",
            task=binding.task,
            binding_sha256=binding.digest,
            writes_enabled=False,
        )
    for name, practice in _PRACTICES.items():
        pin = _pin(name, pins)
        skill = _discover_header(BytesIO(_asset(pin.path, pin.sha256)), name)
        required = frozenset(("files", "skills", *practice.tools))
        decision = assess_profile(report, report.observation, required)
        row: dict[str, object] = {
            "pin": pin.model_dump(mode="json"),
            "description": skill.metadata.description,
            "stage": practice.stage,
            "required_capabilities": sorted(required),
            "blockers": decision.reasons,
            "unsupported_helpers": practice.unsupported,
            "mandatory_checks": practice.checks,
        }
        if binding:
            stage = next(item for item in binding.stages if item.id == practice.stage)
            refs = {ref.kind: ref for ref in stage.canonical_refs}
            row.update(phase=stage.phase, targets=[refs[k].to_dict() for k in practice.targets])
        skills[name] = row
    return profile


def require_practice_checks(
    binding: AidlcSpecBinding,
    skill: str,
    *,
    phase: str,
    worker: Principal,
    actor: Principal,
    intent: EffectIntent,
    authority: EffectAuthority,
) -> None:
    """Check trusted coordinator gate observations. This grants no execution or acceptance."""
    practice = _PRACTICES.get(skill)
    if practice is None or not practice.checks:
        raise RegistryError("Select a practice with mandatory checks.")
    _require_current(binding)
    stage = next(item for item in binding.stages if item.id == practice.stage)
    scope = _project(binding.feature.cwd).scope
    resource = authority.resource
    review = "review" in practice.checks
    if (
        stage.phase != phase
        or stage.skip_reason
        or (resource.tenant_id, resource.project_id) != (scope.tenant_id, scope.project_id)
        or resource.object_id != binding.task
        or resource.version != intent.payload_digest
        or intent.context_revision != binding.digest
        or authority.context_revision != binding.digest
        or intent.preview_digest != binding.digest
        or authority.policy.revision != intent.policy_revision
        or intent.target_account != authority.target_account
        or not authority.roster.has_role(worker, AuthorityRole.EXECUTOR)
        or (review and worker == actor)
        or (not review and worker != actor)
    ):
        raise RegistryError("Practice checks require current, independently scoped evidence.")
    operation = "review" if review else practice.checks[0]
    action = Action(capability="verification", operation=operation)
    decision = authorize_action(
        actor,
        intent.scope,
        resource,
        action,
        AuthorityRole.REVIEWER if review else AuthorityRole.EXECUTOR,
        authority.roster,
        authority.policy,
    )
    if authority.action != action or decision.disposition != Disposition.ALLOW:
        raise RegistryError("Practice checks require an explicit policy permit.")
    checks = _checked_requirements(intent, authority)
    passed = set()
    for gate in checks:
        requirement = gate.requirement
        if (
            evaluate_gate(requirement, decision.disposition, check_passed=gate.check_passed)
            != Disposition.ALLOW
        ):
            raise RegistryError("A required policy check is pending.")
        expected = (
            GateKind.INDEPENDENT_REVIEW
            if requirement.gate_id == "review"
            else GateKind.HARD_SECURITY_CONTROL
        )
        if requirement.kind == expected:
            passed.add(requirement.gate_id)
    if not passed.issuperset(practice.checks):
        raise RegistryError("Missing mandatory practice checks.")
