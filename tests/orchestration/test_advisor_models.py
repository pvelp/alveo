"""Portable workforce model recommendations use independent coordinator evidence."""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from test_advisor_inputs import graph, inputs

from alveo.domain.runtime import CapabilityEvidence, ExecutableIdentity, ProfileBinding
from alveo.orchestration import advisor
from alveo.orchestration.workflow import load_workflow
from alveo.providers.runtimes.profiles import runtime_profiles
from alveo.security.isolation import Boundary, HostPlatform, Probe, RuntimeReceipt, Workload


def observations():
    raw = inputs()
    raw["steps"][0]["complexity"] = "complex"
    return advisor.AdvisorInputs.model_validate_json(json.dumps(raw))


def settings():
    profile = next(p for p in runtime_profiles() if p.profile_id == "codex-headless")
    binding = ProfileBinding(
        ExecutableIdentity("/fixture/tool", 1, 2, 3, 4, 5),
        profile.candidate_version,
        "a" * 64,
        "b" * 64,
    )
    report = replace(profile, observation=binding)
    probe = Probe(
        profile.profile_id,
        HostPlatform.current(),
        Boundary.ISOLATED_WORKER,
        Workload.REPOSITORY_CODE,
        binding,
    )
    skill = observations().steps[0].skills[0]
    now = datetime.now(UTC)
    receipt = advisor.ModelReceipt(
        probe,
        frozenset(),
        frozenset({"model-selection"}),
        "d" * 64,
        now - timedelta(minutes=1),
        now + timedelta(minutes=2),
        models=(
            advisor.VerifiedModel(
                name="old",
                roles=("backend",),
                skills=(skill.model_copy(update={"version": "0.1.0"}),),
            ),
            advisor.VerifiedModel(name="designer", roles=("frontend",), skills=(skill,)),
            advisor.VerifiedModel(name="engineer", roles=("backend",), skills=(skill,)),
        ),
    )
    return advisor.ModelSettings(report, binding, advisor.ModelPreferences(), receipt=receipt)


def plan(tmp_path, trusted):
    return advisor.propose(
        load_workflow(graph(tmp_path / "graph.json")),
        observations(),
        model_settings={"codex": trusted},
    )


def test_task_role_and_exact_skill_select_without_running_or_editing(tmp_path, monkeypatch):
    trusted = settings()
    original = repr(trusted)
    config = tmp_path / "settings.json"
    config.write_text("{}")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("subprocess.Popen", lambda *a, **k: pytest.fail("provider launch"))
    proposal = plan(tmp_path, trusted)
    assert [w.recommended_model for w in proposal.workers] == ["engineer", "designer"]
    assert all(w.model_selection == "verified-setting" for w in proposal.workers)
    assert proposal.requires_approval
    assert repr(trusted) == original
    assert config.read_text() == "{}"
    assert set(tmp_path.iterdir()) == {config, tmp_path / "graph.json"}
    renewed = replace(trusted, receipt=replace(trusted.receipt, evidence_sha256="e" * 64))
    assert proposal.fingerprint != plan(tmp_path, renewed).fingerprint


@pytest.mark.parametrize(("choice", "expected"), [("designer", "designer"), ("missing", None)])
def test_explicit_setting_never_silently_substituted(tmp_path, choice, expected):
    trusted = replace(settings(), preferences=advisor.ModelPreferences(complex=choice))
    assert plan(tmp_path, trusted).workers[0].recommended_model == expected


@pytest.mark.parametrize(
    "reason",
    [
        "expired",
        "changed",
        "profile",
        "unavailable",
        "provider",
        "unsupported",
        "unskilled",
        "generic",
    ],
)
def test_missing_or_stale_qualification_preserves_default(tmp_path, reason):
    trusted = settings()
    receipt = trusted.receipt
    if reason == "expired":
        receipt = replace(receipt, expires_at=datetime.now(UTC))
    elif reason == "changed":
        current = replace(trusted.current, configuration_digest="e" * 64)
        trusted = replace(
            trusted, current=current, report=replace(trusted.report, observation=current)
        )
    elif reason == "profile":
        receipt = replace(receipt, probe=replace(receipt.probe, profile_id="codex-interactive"))
    elif reason == "unavailable":
        receipt = replace(receipt, capabilities=frozenset())
    elif reason == "provider":
        trusted = replace(trusted, report=replace(trusted.report, provider="claude-code"))
    elif reason == "unsupported":
        veto = CapabilityEvidence("model:engineer", "unsupported", "removed")
        trusted = replace(trusted, report=replace(trusted.report, evidence=(veto,)))
    elif reason == "generic":
        receipt = RuntimeReceipt(
            receipt.probe,
            receipt.flags,
            receipt.capabilities,
            receipt.evidence_sha256,
            receipt.observed_at,
            receipt.expires_at,
        )
    else:
        receipt = replace(receipt, models=receipt.models[:2])
    worker = plan(tmp_path, replace(trusted, receipt=receipt)).workers[0]
    assert worker.recommended_model is None
    assert "model-selection-unverified" in worker.rationale


def routed_inputs():
    raw = inputs()
    raw["policy"]["role_models"] = {"backend": "engineer", "frontend": "designer"}
    return raw


def qualified_settings():
    trusted = settings()
    return replace(trusted, receipt=replace(trusted.receipt, flags=frozenset({"--model"})))


def routed_workers(tmp_path, trusted):
    return advisor.propose(
        load_workflow(graph(tmp_path / "routed.json")),
        advisor.AdvisorInputs.model_validate_json(json.dumps(routed_inputs())),
        model_settings={"codex": trusted},
    ).workers


def test_cli_policy_does_not_treat_local_settings_as_qualification(tmp_path):
    from typer.testing import CliRunner

    from alveo.cli import app

    path = graph(tmp_path / "workflow.json")
    file = tmp_path / "inputs.json"
    file.write_text(json.dumps(routed_inputs()))
    result = CliRunner().invoke(app, ["workflow", "advise", str(path), "--inputs", str(file)])
    assert result.exit_code == 2 and "verified model" in result.output


@pytest.mark.parametrize("reason", ["missing", "ambiguous", "flag", "expired", "role", "skill"])
def test_required_role_model_must_be_verified_without_substitution(tmp_path, reason):
    trusted = qualified_settings()
    receipt = trusted.receipt
    model = receipt.models[-1]
    if reason == "missing":
        receipt = replace(receipt, models=receipt.models[:-1])
    elif reason == "ambiguous":
        receipt = replace(receipt, models=(*receipt.models, model))
    elif reason == "flag":
        receipt = replace(receipt, flags=frozenset())
    elif reason == "expired":
        receipt = replace(receipt, expires_at=datetime.now(UTC))
    else:
        invalid = model.model_copy(
            update={"roles": ("qa",)} if reason == "role" else {"skills": ()}
        )
        receipt = replace(receipt, models=(*receipt.models[:-1], invalid))
    with pytest.raises(advisor.AdvisorError, match="verified model"):
        routed_workers(tmp_path, replace(trusted, receipt=receipt))


def test_headless_route_is_part_of_process_plan_and_rechecked_at_dispatch(tmp_path):
    from alveo.providers.runtimes.codex import CodexAdapter

    trusted = qualified_settings()
    backend, frontend = routed_workers(tmp_path, trusted)
    assert backend.model_route.name == "engineer"
    assert frontend.model_route.name == "designer"
    plan = CodexAdapter.assignment_plan(
        trusted.current.executable, b"task", None, backend.model_route
    )
    assert plan.args[-3:] == ("--model", "engineer", "-")
    assert "--model" in plan.flags
    assert "--model" not in CodexAdapter.plan(trusted.current.executable, b"task", None).flags
    assert backend.model_route.matches(trusted.report, trusted.receipt)
    for changed in (
        None,
        replace(trusted.receipt, models=trusted.receipt.models[:-1]),
        replace(trusted.receipt, evidence_sha256="e" * 64),
        replace(trusted.receipt, expires_at=datetime.now(UTC)),
    ):
        assert not backend.model_route.matches(trusted.report, changed)


def test_required_role_cannot_override_a_conflicting_task_preference(tmp_path):
    trusted = replace(qualified_settings(), preferences=advisor.ModelPreferences(complex="other"))
    raw = routed_inputs()
    raw["steps"][0]["complexity"] = "complex"
    with pytest.raises(advisor.AdvisorError, match="verified model"):
        advisor.propose(
            load_workflow(graph(tmp_path / "routed.json")),
            advisor.AdvisorInputs.model_validate_json(json.dumps(raw)),
            model_settings={"codex": trusted},
        )
