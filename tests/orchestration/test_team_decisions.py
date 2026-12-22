import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from test_advisor_inputs import _registered_project, graph, inputs
from typer.testing import CliRunner

from alveo.cli import app
from alveo.orchestration.runs import _project
from alveo.storage import LocalEventStore, supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


@pytest.fixture
def setup(tmp_path):
    root, store = tmp_path / "source", tmp_path / "private"
    backlog = _registered_project(root)
    store.mkdir(mode=0o700)
    path = graph(tmp_path / "workflow.json")
    observations = tmp_path / "inputs.json"
    values = inputs() | {"project": {"root": str(root)}}
    values["policy"]["component_owners"] = {"api": "delivery", "ui": "delivery"}
    observations.write_text(json.dumps(values))

    def call(*args, expected=0, directory=store):
        result = CliRunner().invoke(
            app,
            [
                "workflow",
                "decision",
                str(path),
                "--inputs",
                str(observations),
                "--store",
                str(directory),
                "--json",
                *args,
            ],
        )
        assert result.exit_code == expected, result.output
        return json.loads(result.stdout) if not expected else result.output

    return call, root, store, backlog, observations, path


def test_partial_review_preserves_remaining_work_retries_and_avoids_persisting_prose(setup):
    call, root, store, _, _, _ = setup
    args = ["--action", "partial", "--step", "api"]
    assert call()["status"] == "pending"
    preview = call(*args)
    assert preview["status"] == "preview"
    assert preview["approved_steps"] == ["api"]
    assert preview["sequential_steps"] == ["review", "ui"]
    assert not list(store.iterdir())
    applied = call(*args, "--approve", preview["digest"])
    assert applied["status"] == "recorded"
    assert applied["granted_permissions"] == []
    assert call(*args, "--approve", preview["digest"]) == applied == call()
    assert "proposal" not in applied
    events = LocalEventStore(store).read_events(_project(root, provider=None).scope)
    assert len(events) == 1
    assert str(root) not in events[0].payload_json and "services/api" not in events[0].payload_json
    assert "already" in call("--action", "reject", expected=2)


@pytest.mark.parametrize("steps", [[], ["api", "ui"], ["api", "api"], ["review"], ["unknown"]])
def test_partial_requires_an_exact_nonempty_proper_subset(setup, steps):
    call, _, store, *_ = setup
    selection = [word for name in steps for word in ("--step", name)]
    call("--action", "partial", *selection, expected=2)
    assert not list(store.iterdir())


@pytest.mark.parametrize("final", ["approve-all", "reject"])
def test_defer_can_be_resolved_but_old_preview_cannot_override_newer_decision(setup, final):
    call, root, store, *_ = setup
    prior = call("--action", final)
    defer = call("--action", "defer")
    saved = call("--action", "defer", "--approve", defer["digest"])
    assert call() == saved and saved["approved_steps"] == []
    call("--action", final, "--approve", prior["digest"], expected=2)
    new = call("--action", final)
    assert new["digest"] != prior["digest"]
    final_receipt = call("--action", final, "--approve", new["digest"])
    assert final_receipt["approved_steps"] == (["api", "ui"] if final == "approve-all" else [])
    call("--action", "defer", "--approve", defer["digest"], expected=2)
    assert len(LocalEventStore(store).read_events(_project(root, provider=None).scope)) == 2


def test_current_registration_canonical_files_decision_action_and_store_bind_approval(setup):
    call, _, store, backlog, _, _ = setup
    review = call("--action", "approve-all")
    other = store.parent / "other"
    other.mkdir(mode=0o700)
    approval = ["--approve", review["digest"]]
    call("--action", "approve-all", *approval, directory=other, expected=2)
    call("--action", "reject", *approval, expected=2)
    assert not list(other.iterdir()) and not list(store.iterdir())
    call("--action", "approve-all", *approval)
    assert call(directory=other)["status"] == "pending"
    backlog.write_text("# Revised scope")
    assert call()["status"] == "pending"
    call("--action", "approve-all", *approval, expected=2)


def test_manual_policy_requires_a_request_and_automatic_mode_never_grants(setup):
    call, _, store, _, observations, _ = setup
    data = json.loads(observations.read_text())
    data["policy"]["mode"] = "manual"
    observations.write_text(json.dumps(data))
    call("--action", "approve-all", expected=2)
    data["trigger"] = "request"
    observations.write_text(json.dumps(data))
    assert call()["status"] == "pending"
    data["policy"]["mode"] = "automatic"
    observations.write_text(json.dumps(data))
    assert call()["status"] == "pending"
    assert not list(store.iterdir())
    data.pop("project")
    observations.write_text(json.dumps(data))
    call("--action", "approve-all", expected=2)
    assert not list(store.iterdir())


def test_competing_decisions_allow_only_one_receipt(setup):
    from alveo.orchestration.advisor import load_advisor_inputs
    from alveo.orchestration.teams import team_decision
    from alveo.orchestration.workflow import load_workflow

    call, root, store, _, observations, workflow = setup
    approvals = {name: call("--action", name)["digest"] for name in ("approve-all", "reject")}

    def race(action):
        try:
            return team_decision(
                load_workflow(workflow),
                load_advisor_inputs(observations),
                store,
                action=action,
                approval=approvals[action],
            )
        except ValueError:
            return None

    with ThreadPoolExecutor(max_workers=2) as workers:
        accepted = [item for item in workers.map(race, approvals) if item]
    assert accepted == [call()]
    assert len(LocalEventStore(store).read_events(_project(root, provider=None).scope)) == 1


def test_same_recommendation_suppressed_even_after_reordered_observation_lists(setup):
    call, _, store, _, observations, _ = setup
    raw = json.loads(observations.read_text())
    raw["steps"][0]["write_paths"].append("tests/api")
    observations.write_text(json.dumps(raw))
    plan = call("--action", "reject")
    receipt = call("--action", "reject", "--approve", plan["digest"])
    raw["previous"] = plan["proposal"]["inputs"]
    raw["steps"][0]["write_paths"].reverse()
    raw["steps"].reverse()
    raw["trigger"] = "completion"
    observations.write_text(json.dumps(raw))
    assert call() == receipt


def test_changed_registration_requires_fresh_review_even_with_same_project_id(setup):
    from alveo.bootstrap.ownership import apply_detach, compile_detach
    from alveo.bootstrap.project import apply_plan, compile_plan, registered_manifest

    call, root, store, _, _, _ = setup
    first = call("--action", "approve-all")
    manifest = registered_manifest(root)[0]
    detach = compile_detach(root)
    apply_detach(detach, str(detach.to_dict()["digest"]))
    attach = compile_plan(manifest, root)
    apply_plan(attach, str(attach.to_dict()["digest"]))
    call("--action", "approve-all", "--approve", first["digest"], expected=2)
    assert not list(store.iterdir())


def test_journal_integrity_failure_blocks_a_second_choice(setup):
    from alveo.storage import EventInput

    call, root, store, *_ = setup
    first = call("--action", "defer")
    call("--action", "defer", "--approve", first["digest"])
    scope = _project(root, provider=None).scope
    journal = LocalEventStore(store)
    event = journal.read_events(scope)[0]
    journal.append(
        scope,
        EventInput(
            kind=event.kind,
            actor_id="worker",
            correlation_id=event.correlation_id,
            event_id="unexpected-receipt",
            payload=json.loads(event.payload_json),
        ),
    )
    assert "cannot be verified" in call("--action", "approve-all", expected=2)


@pytest.fixture
def scaling(tmp_path):
    from dataclasses import replace

    from test_package_staleness import FEATURE, NOW, _checkout, _request, _scheduler

    from alveo.orchestration.advisor import AdvisorInputs
    from alveo.orchestration.packages import PackageRequest
    from alveo.orchestration.runs import enqueue_run, plan_work_package
    from alveo.orchestration.scheduler import DurableScheduler
    from alveo.orchestration.teams import team_decision
    from alveo.orchestration.workflow import load_workflow
    from alveo.security.authority import AuthorityAssignment, AuthorityRole, IdentityKind

    root = tmp_path / "source"
    store = _checkout(root)
    workflow = load_workflow(graph(tmp_path / "flow.json"))
    values = inputs() | {"project": {"root": str(root), "feature": FEATURE}}
    values["policy"]["component_owners"] = {"api": "delivery", "ui": "delivery"}
    observations = AdvisorInputs.model_validate_json(json.dumps(values))
    scheduler, coordinator, worker, _, roster = _scheduler(store, _project(root).scope)
    workers = [worker, replace(worker, actor_id="second")]
    extra = AuthorityAssignment(workers[1], AuthorityRole.EXECUTOR, IdentityKind.SERVICE)
    roster = replace(roster, assignments=(*roster.assignments, extra))
    scheduler = DurableScheduler(
        scheduler._store,
        coordinator,
        roster,
        scheduler._limits.model_copy(update={"max_generations": 2}),
    )
    packages = []
    for index, name in enumerate(("api", "ui"), start=1):
        task = f"T00{index}"
        config = _request("accounts" if index == 1 else "settings").model_dump(mode="json")
        config["workspace"] = {
            "repositories": [{"id": "app", "root": ".", "writes": [f"services/{name}/app.py"]}]
        }
        package = plan_work_package(
            root, FEATURE, task, store, PackageRequest.model_validate_json(json.dumps(config))
        )
        enqueue_run(root, FEATURE, task, store, package.run_id)
        scheduler.plan(package, now=NOW)
        scheduler.admit(
            package.package_id,
            reviewed_digest=package.digest,
            live_admission_digest=package.admission_digest,
            now=NOW,
        )
        packages.append(package)

    def decide(observed, action="approve-all"):
        args = dict(action=action, selected=("api",) if action == "partial" else ())
        digest = team_decision(workflow, observed, store, **args)["digest"]
        return team_decision(workflow, observed, store, approval=digest, **args)

    return scheduler, workflow, observations, workers, packages, decide


def _assignment(fixture, observations, index=0, step=None):
    from datetime import timedelta

    from test_package_staleness import NOW

    from alveo.orchestration.teams import preview_assignment

    scheduler, workflow, _, workers, packages, _ = fixture
    return preview_assignment(
        scheduler,
        workflow,
        observations,
        step=step or ("api", "ui")[index],
        package_id=packages[index].package_id,
        worker=workers[index],
        deadline=NOW + timedelta(seconds=10),
    )


def _authorize(scheduler, preview, *, gate=True):
    from datetime import timedelta

    from test_package_staleness import NOW

    from alveo.security.approvals import ApprovalLedger, EffectAuthority
    from alveo.security.authority import AuthorityRole
    from alveo.security.policy import (
        Action,
        Disposition,
        GateDeclaration,
        GateKind,
        PolicyContext,
        PolicyRule,
        PolicyScope,
    )

    intent = preview.intent("policy-v1")
    issuer = next(
        a.principal for a in scheduler._roster.assignments if a.role == AuthorityRole.HUMAN_APPROVER
    )
    declarations = (GateDeclaration("expand", GateKind.TEAM_EXPANSION),) if gate else ()
    rules = (
        PolicyRule("expand", intent.scope, Disposition.ALLOW, declarations),
        *(
            PolicyRule(
                operation,
                PolicyScope(
                    issuer,
                    intent.scope.resource,
                    Action(capability="approval", operation=operation),
                ),
                Disposition.ALLOW,
            )
            for operation in ("issue", "revoke")
        ),
    )
    policy = PolicyContext(
        revision="policy-v1",
        platform=rules,
        user_org=rules,
        project=rules,
        role=rules,
        skills_powers=rules,
        task=rules,
    )
    authority = EffectAuthority(
        roster=scheduler._roster,
        policy=policy,
        resource=intent.scope.resource,
        action=intent.scope.action,
        target_account=intent.target_account,
        context_revision=intent.context_revision,
    )
    grant = ApprovalLedger(scheduler._store).issue(
        intent,
        presented=intent,
        issuer=issuer,
        authority=authority,
        issued_at=NOW,
        expires_at=NOW + timedelta(seconds=20),
        nonce=intent.payload_digest[:32],
    )
    return {"grant": grant, "authority": authority, "now": NOW}


@pytest.mark.parametrize("mode", ["manual", "recommend", "automatic"])
def test_scoped_expansion_requires_exact_preapproval_and_rechecks_inputs(scaling, mode):
    from alveo.orchestration.teams import assign_worker

    scheduler, workflow, observations, workers, packages, decide = scaling
    observed = observations.model_copy(
        update={
            "policy": observations.policy.model_copy(update={"mode": mode}),
            "trigger": "request",
        }
    )
    if mode != "automatic":
        with pytest.raises(ValueError):
            _assignment(scaling, observed)
        decide(observed, "partial")
        with pytest.raises(ValueError):
            _assignment(scaling, observed, 1)
    with pytest.raises(ValueError):
        _assignment(scaling, observed, 1, "api")
    preview = _assignment(scaling, observed)
    authorization = _authorize(scheduler, preview)
    changed = observed.model_copy(
        update={"capacity": observed.capacity.model_copy(update={"remaining_calls": 3})}
    )
    with pytest.raises(ValueError):
        assign_worker(scheduler, workflow, changed, preview, **authorization)
    token = assign_worker(scheduler, workflow, observed, preview, **authorization)
    assert token.worker == workers[0]
    assert scheduler.inspect(packages[0].package_id).phase.value == "leased"
    assert scheduler.inspect(packages[1].package_id).phase.value == "ready"
    with pytest.raises(ValueError):
        assign_worker(scheduler, workflow, observed, preview, **authorization)


@pytest.mark.parametrize(
    "reason", ["reject", "defer", "revoked", "missing-gate", "expired", "stale", "wrong-worker"]
)
def test_automatic_assignment_remains_deny_by_default(scaling, reason):
    from dataclasses import replace
    from datetime import timedelta
    from pathlib import Path

    from test_package_staleness import NOW

    from alveo.orchestration.teams import assign_worker
    from alveo.security.approvals import ApprovalLedger

    scheduler, workflow, obs, workers, packages, decide = scaling
    auto = obs.model_copy(update={"policy": obs.policy.model_copy(update={"mode": "automatic"})})
    preview = _assignment(scaling, auto)
    auth = _authorize(scheduler, preview, gate=reason != "missing-gate")
    if reason in ("reject", "defer"):
        decide(auto, reason)
    if reason == "revoked":
        grant = auth["grant"]
        ApprovalLedger(scheduler._store).revoke(
            grant, issuer=grant.issuer, authority=auth["authority"], now=NOW
        )
    if reason == "expired":
        auth["now"] = NOW + timedelta(seconds=21)
    if reason == "wrong-worker":
        preview = replace(preview, worker=workers[1])
    if reason == "stale":
        (Path(auto.project.root) / "controls/policy.json").write_text("changed")
    with pytest.raises(ValueError):
        assign_worker(scheduler, workflow, auto, preview, **auth)
    assert scheduler.inspect(packages[0].package_id).phase.value == "ready"


def test_retirement_archives_scoped_handoff_before_cleanup_and_preserves_independent_lease(scaling):
    from test_package_staleness import NOW

    from alveo.orchestration.scheduler import CleanupEvidence, DurableScheduler, TaskPhase
    from alveo.orchestration.teams import assign_worker, retire_worker

    scheduler, workflow, obs, workers, packages, decide = scaling
    decide(obs)
    tokens = []
    for i, package in enumerate(packages):
        preview = _assignment(scaling, obs, i)
        token = assign_worker(scheduler, workflow, obs, preview, **_authorize(scheduler, preview))
        scheduler.record_start(
            token, authenticated=workers[i], now=NOW, live_admission_digest=package.admission_digest
        )
        tokens.append(token)
    checkpoint = "a" * 64
    args = {"checkpoint_sha256": checkpoint, "now": NOW, "authenticated": scheduler._coordinator}
    first = tokens[0]
    with pytest.raises(ValueError):
        retire_worker(scheduler, first, **(args | {"authenticated": workers[0]}))
    with pytest.raises(ValueError):
        retire_worker(scheduler, first.model_copy(update={"generation": 2}), **args)
    pending = retire_worker(scheduler, first, **args)
    assert pending.holds_resources and pending.phase == TaskPhase.BLOCKED
    event = scheduler._store.get_event(first.scope, pending.evidence_ref)
    assert event.kind == "team.handoff"
    payload = json.loads(event.payload_json)
    assert (
        payload["checkpoint_sha256"] == checkpoint
        and payload["package_sha256"] == packages[0].digest
    )
    assert "services/" not in event.payload_json and obs.project.root not in event.payload_json
    live = DurableScheduler(
        LocalEventStore(scheduler._store.location[0], create=False),
        scheduler._coordinator,
        scheduler._roster,
        scheduler._limits,
    )
    with pytest.raises(ValueError):
        retire_worker(live, first, **(args | {"checkpoint_sha256": "b" * 64}))
    with pytest.raises(ValueError):
        live.submit_result(
            first, authenticated=workers[0], now=NOW, result_digest="a" * 64, evidence_ref="late"
        )
    evidence = CleanupEvidence(termination_ref="stopped", reconciliation_ref="settled")
    retired = retire_worker(live, first, **args, cleanup=evidence)
    assert retired.phase == TaskPhase.CANCELLED and not retired.holds_resources
    assert retire_worker(live, first, **args, cleanup=evidence) == retired
    assert live.heartbeat(tokens[1], authenticated=workers[1], now=NOW).phase == TaskPhase.RUNNING


def test_scheduler_observations_drive_owner_decisions_and_grants(scaling):
    from datetime import timedelta

    from test_package_staleness import NOW

    from alveo.orchestration.advisor_events import observe_advisor
    from alveo.orchestration.teams import assign_worker, preview_assignment, team_decision

    scheduler, workflow, obs, workers, packages, _ = scaling
    store = scheduler._store.location[0]
    bindings = dict(zip(("api", "ui"), (p.package_id for p in packages), strict=True))
    observed = observe_advisor(workflow, obs, store, bindings=bindings)
    args = {"bindings": bindings, "action": "partial", "selected": ("api",)}
    pending = team_decision(workflow, obs, store, **args)
    assert pending["fingerprint"] == observed.proposal.fingerprint
    recorded = team_decision(workflow, obs, store, **args, approval=pending["digest"])
    assert recorded == team_decision(workflow, obs, store, bindings=bindings)
    options = {
        "step": "api",
        "package_id": packages[0].package_id,
        "worker": workers[0],
        "deadline": NOW + timedelta(seconds=10),
    }
    with pytest.raises(ValueError):
        preview_assignment(scheduler, workflow, obs, **options)
    preview = preview_assignment(scheduler, workflow, obs, bindings=bindings, **options)
    auth = _authorize(scheduler, preview)
    assert recorded == team_decision(workflow, obs, store, bindings=bindings)
    with pytest.raises(ValueError):
        assign_worker(
            scheduler, workflow, obs, preview, bindings={"api": packages[1].package_id}, **auth
        )
    assert (
        assign_worker(scheduler, workflow, obs, preview, bindings=bindings, **auth).worker
        == workers[0]
    )


def test_forged_handoff_cannot_retire_a_lease(scaling):
    from test_package_staleness import NOW

    from alveo.orchestration.teams import _digest, assign_worker, retire_worker
    from alveo.storage import EventInput

    scheduler, workflow, obs, workers, packages, decide = scaling
    decide(obs)
    preview = _assignment(scaling, obs)
    token = assign_worker(scheduler, workflow, obs, preview, **_authorize(scheduler, preview))
    checkpoint = "a" * 64
    key = _digest(["team-handoff-v1", token.model_dump(mode="json"), checkpoint])
    scheduler._store.append(
        token.scope,
        EventInput(
            kind="foreign",
            actor_id=workers[0].actor_id,
            event_id=key,
            correlation_id="unexpected",
            payload={},
        ),
    )
    with pytest.raises(ValueError):
        retire_worker(
            scheduler,
            token,
            authenticated=scheduler._coordinator,
            checkpoint_sha256=checkpoint,
            now=NOW,
        )
    assert scheduler.inspect(packages[0].package_id).holds_resources


def test_unstarted_lease_archives_and_releases_without_cleanup(scaling):
    from test_package_staleness import NOW

    from alveo.orchestration.teams import assign_worker, retire_worker

    scheduler, workflow, obs, _, _, decide = scaling
    decide(obs)
    preview = _assignment(scaling, obs)
    token = assign_worker(scheduler, workflow, obs, preview, **_authorize(scheduler, preview))
    task = retire_worker(
        scheduler, token, authenticated=scheduler._coordinator, checkpoint_sha256="b" * 64, now=NOW
    )
    assert task.phase.value == "cancelled" and not task.holds_resources


def test_approval_revoked_at_lease_commit_is_rechecked(scaling, monkeypatch):
    from test_package_staleness import NOW

    from alveo.orchestration.teams import assign_worker
    from alveo.security.approvals import ApprovalLedger

    scheduler, workflow, obs, _, packages, decide = scaling
    decide(obs)
    preview = _assignment(scaling, obs)
    auth = _authorize(scheduler, preview)
    grant = auth["grant"]
    store = scheduler._store
    append = store.append

    def revoke_first(scope, event, **kwargs):
        if event.kind == "scheduler.task-state":
            grant_store = LocalEventStore(store.location[0], create=False)
            ApprovalLedger(grant_store).revoke(
                grant, issuer=grant.issuer, authority=auth["authority"], now=NOW
            )
        return append(scope, event, **kwargs)

    monkeypatch.setattr(store, "append", revoke_first)
    with pytest.raises(ValueError, match="revoked"):
        assign_worker(scheduler, workflow, obs, preview, **auth)
    assert scheduler.inspect(packages[0].package_id).phase.value == "ready"


def test_second_exact_grant_cannot_reuse_same_proposal_step(scaling):
    from pathlib import Path

    from test_package_staleness import FEATURE, NOW, _request

    from alveo.orchestration.packages import PackageRequest
    from alveo.orchestration.runs import plan_work_package
    from alveo.orchestration.teams import assign_worker, preview_assignment

    scheduler, workflow, obs, workers, packages, decide = scaling
    decide(obs)
    first = _assignment(scaling, obs)
    assign_worker(scheduler, workflow, obs, first, **_authorize(scheduler, first))
    scheduler.request_cancel(packages[1].package_id, now=NOW)
    config = _request("settings").model_dump(mode="json")
    config["workspace"] = {
        "repositories": [{"id": "app", "root": ".", "writes": ["services/api/second.py"]}]
    }
    other = plan_work_package(
        Path(obs.project.root),
        FEATURE,
        "T002",
        scheduler._store.location[0],
        PackageRequest.model_validate_json(json.dumps(config)),
    )
    scheduler.plan(other, now=NOW)
    scheduler.admit(
        other.package_id,
        reviewed_digest=other.digest,
        live_admission_digest=other.admission_digest,
        now=NOW,
    )
    second = preview_assignment(
        scheduler,
        workflow,
        obs,
        step="api",
        worker=workers[1],
        package_id=other.package_id,
        deadline=first.deadline,
    )
    with pytest.raises(ValueError, match="already obtained"):
        assign_worker(scheduler, workflow, obs, second, **_authorize(scheduler, second))
    assert scheduler.inspect(other.package_id).phase.value == "ready"


def test_expired_leases_do_not_reset_the_total_agent_limit(scaling):
    from dataclasses import replace
    from datetime import timedelta

    from test_package_staleness import NOW

    from alveo.orchestration.scheduler import DurableScheduler
    from alveo.orchestration.teams import preview_assignment
    from alveo.security.authority import AuthorityAssignment, AuthorityRole, IdentityKind

    scheduler, workflow, obs, workers, packages, decide = scaling
    bounded = obs.model_copy(
        update={
            "capacity": obs.capacity.model_copy(
                update={"max_total_agents": 2, "max_parallel_agents": 2}
            )
        }
    )
    decide(bounded)
    for worker, package in zip(workers, packages, strict=True):
        ready = scheduler.inspect(package.package_id)
        scheduler.acquire(
            package.package_id,
            worker,
            expected_revision=ready.revision,
            live_admission_digest=package.admission_digest,
            deadline=NOW + timedelta(seconds=5),
            now=NOW,
        )
    for package in packages:
        assert scheduler.expire(package.package_id, now=NOW + timedelta(seconds=6)).lease is None
    third = replace(workers[0], actor_id="third")
    extra = AuthorityAssignment(third, AuthorityRole.EXECUTOR, IdentityKind.SERVICE)
    roster = replace(scheduler._roster, assignments=(*scheduler._roster.assignments, extra))
    live = DurableScheduler(scheduler._store, scheduler._coordinator, roster, scheduler._limits)
    args = {
        "step": "api",
        "package_id": packages[0].package_id,
        "deadline": NOW + timedelta(seconds=20),
    }
    with pytest.raises(ValueError, match="team limits"):
        preview_assignment(live, workflow, bounded, worker=third, **args)
    assert (
        preview_assignment(live, workflow, bounded, worker=workers[0], **args).worker == workers[0]
    )


def test_required_routes_survive_decision_and_are_rechecked_before_lease(scaling):
    from datetime import UTC, datetime, timedelta

    from test_advisor_models import qualified_settings
    from test_package_staleness import NOW

    from alveo.orchestration.teams import assign_worker, preview_assignment, team_decision

    scheduler, workflow, original, workers, packages, _ = scaling
    observed = original.model_copy(
        update={
            "policy": original.policy.model_copy(
                update={"role_models": {"backend": "engineer", "frontend": "designer"}}
            )
        }
    )
    trusted = qualified_settings()
    inventory = {"codex": trusted}
    store = scheduler._store.location[0]
    action = dict(action="approve-all", model_settings=inventory)
    preview = team_decision(workflow, observed, store, **action)
    team_decision(workflow, observed, store, approval=preview["digest"], **action)
    appointment = preview_assignment(
        scheduler,
        workflow,
        observed,
        step="api",
        package_id=packages[0].package_id,
        worker=workers[0],
        deadline=NOW + timedelta(seconds=10),
        model_settings=inventory,
    )
    assert appointment.model_route.name == "engineer"
    auth = _authorize(scheduler, appointment)
    from dataclasses import replace

    expired = replace(trusted, receipt=replace(trusted.receipt, expires_at=datetime.now(UTC)))
    with pytest.raises(ValueError):
        assign_worker(
            scheduler, workflow, observed, appointment, model_settings={"codex": expired}, **auth
        )
    assert scheduler.inspect(packages[0].package_id).phase.value == "ready"
    assign_worker(scheduler, workflow, observed, appointment, model_settings=inventory, **auth)
    assert scheduler.inspect(packages[0].package_id).phase.value == "leased"
