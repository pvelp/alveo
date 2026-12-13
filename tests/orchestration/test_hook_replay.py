import json
import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.bootstrap.ownership import apply_detach, compile_detach
from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.cli import app
from alveo.config import BootstrapManifest
from alveo.orchestration.events import HookError, HookJournal, HookPolicy
from alveo.orchestration.runs import cancel_run, enqueue_run, plan_run
from alveo.security.authority import (
    AuthorityAssignment,
    AuthorityRole,
    AuthorityRoster,
    IdentityKind,
)
from alveo.security.policy import Action, Principal
from alveo.storage import (
    ConcurrentWrite,
    EventInput,
    LocalEventStore,
    ProjectScope,
    supports_fixed_wal,
)

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")

SCOPE = ProjectScope(tenant_id="tenant", project_id="project")
OTHER = ProjectScope(tenant_id="tenant", project_id="sibling")
OWNER = Principal(actor_id="owner", tenant_id="tenant", project_id="project")
COORDINATOR = replace(OWNER, actor_id="coordinator")
WORKER = replace(OWNER, actor_id="worker")
ROSTER = AuthorityRoster(
    tenant_id="tenant",
    project_id="project",
    assignments=(
        AuthorityAssignment(OWNER, AuthorityRole.HUMAN_APPROVER, IdentityKind.HUMAN),
        AuthorityAssignment(COORDINATOR, AuthorityRole.COORDINATOR, IdentityKind.SERVICE),
        AuthorityAssignment(WORKER, AuthorityRole.EXECUTOR, IdentityKind.SERVICE),
    ),
)


def store_at(tmp_path: Path) -> LocalEventStore:
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    return LocalEventStore(directory)


def configure(journal: HookJournal, **settings):
    policy = HookPolicy.model_validate_json(json.dumps({"schema_version": 1, **settings}))
    preview = journal.preview(SCOPE, policy)
    return journal.configure(SCOPE, policy, OWNER, ROSTER, str(preview["digest"]))


def append_event(store, event_id, kind, *, scope=SCOPE, cause=None):
    return store.append(
        scope,
        EventInput(
            event_id=event_id,
            kind=kind,
            actor_id="coordinator",
            correlation_id="workflow-one",
            causation_id=cause,
            payload={"description": "private test source"},
        ),
    )


def test_post_hooks_checkpoint_resume_and_filter_without_copying_payload(tmp_path: Path):
    store = store_at(tmp_path)
    journal = HookJournal(store)
    append_event(store, "before-policy", "run.planned")
    revision = configure(journal, post=[{"id": "record-completion", "kind": "run.planned"}])
    first = append_event(store, "run-one", "run.planned")
    append_event(store, "ignored", "run.cancelled", cause="run-one")
    append_event(store, "different-project", "run.planned", scope=OTHER)
    second = append_event(store, "run-two", "run.planned", cause="run-one")
    one = journal.replay(SCOPE, COORDINATOR, ROSTER, limit=1)
    assert one.cursor == first.sequence and one.observed == 1
    reopened = HookJournal(LocalEventStore(store.location[0], create=False))
    two = reopened.replay(SCOPE, COORDINATOR, ROSTER, limit=1)
    assert two.cursor == second.sequence and two.observed == 1
    head = store.head_sequence(SCOPE)
    assert reopened.replay(SCOPE, COORDINATOR, ROSTER).observed == 0
    assert store.head_sequence(SCOPE) == head
    receipts = [row for row in store.read_events(SCOPE) if row.kind == "hooks.observed"]
    assert [row.causation_id for row in receipts] == [first.event_id, second.event_id]
    assert all(row.correlation_id == revision and row.schema_version == 1 for row in receipts)
    assert not any("private test source" in row.payload_json for row in receipts)


def test_owner_approval_is_revision_bound_and_workers_cannot_configure_hooks(tmp_path: Path):
    store = store_at(tmp_path)
    journal = HookJournal(store)
    policy = HookPolicy(schema_version=1)
    preview = journal.preview(SCOPE, policy)
    assert store.head_sequence(SCOPE) == 0
    with pytest.raises(HookError, match="owner"):
        journal.configure(SCOPE, policy, WORKER, ROSTER, str(preview["digest"]))
    configure(journal, post=[{"id": "record", "kind": "run.cancelled"}])
    with pytest.raises(HookError, match="preview"):
        journal.configure(SCOPE, policy, OWNER, ROSTER, str(preview["digest"]))
    with pytest.raises(HookError, match="coordinator"):
        journal.replay(SCOPE, WORKER, ROSTER)
    with pytest.raises(ValueError, match="recursive"):
        HookPolicy.model_validate_json(
            '{"schema_version":1,"post":[{"id":"bad","kind":"hooks.observed"}]}'
        )


def test_pre_hooks_deny_only_matching_effect_and_replay_one_deny(tmp_path: Path):
    store = store_at(tmp_path)
    journal = HookJournal(store)
    revision = configure(
        journal, pre=[{"id": "deny-update", "capability": "contracts", "operation": "update"}]
    )
    source = append_event(store, "reserved", "effect.reserved")
    allowed = journal.guard_effect(source, Action(capability="contracts", operation="read"))
    assert allowed is not None and allowed.policy_revision == revision
    for _ in range(2):
        with pytest.raises(HookError, match="deny-update"):
            journal.guard_effect(source, Action(capability="contracts", operation="update"))
    denied = [row for row in store.read_events(SCOPE) if row.kind == "hooks.denied"]
    assert len(denied) == 1 and denied[0].causation_id == source.event_id


def test_causal_limits_and_timeouts_fail_boundedly(tmp_path: Path):
    store = store_at(tmp_path)
    journal = HookJournal(store)
    configure(journal, post=[{"id": "observe", "kind": "run.planned"}], max_causation=1)
    append_event(store, "ancestor", "run.started")
    append_event(store, "intermediate", "run.started", cause="ancestor")
    append_event(store, "too-deep", "run.planned", cause="intermediate")
    result = journal.replay(SCOPE, COORDINATOR, ROSTER)
    assert result.observed == 0 and result.blocked == 1
    ticks = iter([0.0, 2.0])
    with pytest.raises(HookError, match="timed out"):
        HookJournal(store, clock=lambda: next(ticks)).replay(SCOPE, COORDINATOR, ROSTER)


def test_retry_limit_and_crash_before_checkpoint_leave_policy_cursor_replayable(
    tmp_path, monkeypatch
):
    store = store_at(tmp_path)
    journal = HookJournal(store)
    configure(journal, post=[{"id": "observe", "kind": "run.planned"}], max_retries=1)
    initial = journal.status(SCOPE).cursor
    source = append_event(store, "source", "run.planned")
    real_append = store.append
    attempts = 0

    def conflict(scope, event, *, expected_sequence=None, timeout_seconds=None):
        nonlocal attempts
        attempts += 1
        raise ConcurrentWrite("simulated concurrent append")

    with monkeypatch.context() as transient:
        transient.setattr(store, "append", conflict)
        with pytest.raises(HookError, match="retry limit"):
            journal.replay(SCOPE, COORDINATOR, ROSTER)
    assert attempts == 2 and journal.status(SCOPE).cursor == initial

    def crash_before_checkpoint(scope, event, *, expected_sequence=None, timeout_seconds=None):
        if event.kind == "hooks.checkpoint":
            raise OSError("simulated interruption")
        return real_append(
            scope, event, expected_sequence=expected_sequence, timeout_seconds=timeout_seconds
        )

    with monkeypatch.context() as transient:
        transient.setattr(store, "append", crash_before_checkpoint)
        with pytest.raises(OSError, match="interruption"):
            journal.replay(SCOPE, COORDINATOR, ROSTER)
    assert journal.status(SCOPE).cursor == initial
    reopened = HookJournal(LocalEventStore(store.location[0], create=False))
    assert reopened.replay(SCOPE, COORDINATOR, ROSTER).cursor == source.sequence
    assert len(store.read_events(SCOPE, kinds=("hooks.observed",))) == 1


def test_policy_replacement_cannot_discard_pending_observations(tmp_path: Path):
    store = store_at(tmp_path)
    journal = HookJournal(store)
    configure(journal, post=[{"id": "observe", "kind": "run.planned"}])
    source = append_event(store, "source", "run.planned")
    replacement = HookPolicy(schema_version=1)
    preview = journal.preview(SCOPE, replacement)
    with pytest.raises(HookError, match="Replay the active"):
        journal.configure(SCOPE, replacement, OWNER, ROSTER, str(preview["digest"]))
    assert journal.replay(SCOPE, COORDINATOR, ROSTER).cursor == source.sequence
    assert journal.configure(SCOPE, replacement, OWNER, ROSTER, str(preview["digest"]))


def test_real_sqlite_lock_cannot_commit_after_the_hook_deadline(tmp_path: Path):
    store = store_at(tmp_path)
    journal = HookJournal(store)
    policy = HookPolicy(schema_version=1, timeout_ms=200)
    preview = journal.preview(SCOPE, policy)
    holder = sqlite3.connect(store.location[0] / "events.sqlite3", autocommit=True)
    try:
        holder.execute("BEGIN IMMEDIATE")
        with pytest.raises(HookError, match="write timed out"):
            journal.configure(SCOPE, policy, OWNER, ROSTER, str(preview["digest"]))
        assert store.head_sequence(SCOPE) == 0
    finally:
        holder.close()
    assert journal.configure(SCOPE, policy, OWNER, ROSTER, str(preview["digest"]))


def test_request_project_hooks_observe_plan_and_cancel_through_restart(tmp_path: Path):
    store = store_at(tmp_path)
    project = tmp_path / "product"
    project.mkdir()
    manifest = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "delivery", "kind": "software", "roots": ["."]},
            "specification": {"provider": "none", "required": False},
        }
    )
    setup = compile_plan(manifest, project)
    assert apply_plan(setup, str(setup.to_dict()["digest"]))
    source = "requirements.md"
    (project / source).write_text("Private text about keyboard navigation.")
    policy = tmp_path / "hooks.json"
    policy.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "post": [
                    {"id": "planned", "kind": "run.planned"},
                    {"id": "cancelled", "kind": "run.cancelled"},
                ],
            }
        )
    )
    directory = store.location[0]
    scoped = ["--root", str(project), "--store", str(directory)]

    def invoke(group, *args):
        response = CliRunner().invoke(app, [group, *args, *scoped])
        assert response.exit_code == 0, response.output
        return json.loads(response.stdout)

    reviewed = invoke("hooks", "configure", str(policy))
    invoke("hooks", "configure", str(policy), "--approve-plan", reviewed["digest"])
    planned = invoke("run", "plan", "--request", source, "--json")
    invoke("run", "enqueue", "--request", source, "--approve-plan", planned["digest"], "--json")
    invoke("run", "cancel", planned["digest"], "--json")
    for _ in range(2):
        replay = invoke("hooks", "replay", "--limit", "1")
        assert replay["observed"] == 1
        assert invoke("hooks", "status")["cursor"] == replay["cursor"]
    assert invoke("hooks", "replay")["observed"] == 0
    observations = [
        event
        for event in store.read_events(
            ProjectScope(tenant_id="local", project_id=planned["project_scope"])
        )
        if event.kind == "hooks.observed"
    ]
    assert {json.loads(row.payload_json)["hook"] for row in observations} == {
        "planned",
        "cancelled",
    }
    assert all(
        source not in row.payload_json and "keyboard" not in row.payload_json
        for row in observations
    )
    detach = compile_detach(project)
    assert apply_detach(detach, str(detach.to_dict()["digest"]))
    setup = compile_plan(manifest, project)
    assert apply_plan(setup, str(setup.to_dict()["digest"]))
    assert invoke("hooks", "status")["policy_revision"] is None
    fresh = invoke("hooks", "configure", str(policy))
    assert fresh["digest"] != reviewed["digest"]
    invoke("hooks", "configure", str(policy), "--approve-plan", fresh["digest"])
    assert invoke("hooks", "replay")["observed"] == 0
    new_plan = invoke("run", "plan", "--request", source, "--json")
    assert new_plan["digest"] != planned["digest"]
    invoke("run", "enqueue", "--request", source, "--approve-plan", new_plan["digest"], "--json")
    assert invoke("hooks", "replay")["observed"] == 1


def test_public_cli_reviews_replays_and_reports_a_real_run_checkpoint(tmp_path: Path):
    store = store_at(tmp_path)
    project = tmp_path / "project"
    feature = "specs/001-accounts"
    for path, content in {
        ".specify/memory/constitution.md": "# Policy\n",
        f"{feature}/spec.md": "# Requirements\n",
        f"{feature}/plan.md": "# Plan\n",
        f"{feature}/tasks.md": "# Tasks\n\n- [ ] T001 Build accounts\n",
    }.items():
        output = project / path
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(content)
    manifest = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "example", "kind": "software", "roots": ["."]}}
    )
    setup = compile_plan(manifest, project)
    assert apply_plan(setup, str(setup.to_dict()["digest"]))
    settings = tmp_path / "hook-policy.json"
    settings.write_text('{"schema_version":1,"post":[{"id":"observe-run","kind":"run.planned"}]}')
    runner = CliRunner()
    scope = ["--root", str(project), "--store", str(store.location[0])]
    configure_args = ["hooks", "configure", str(settings), *scope]
    preview = runner.invoke(app, configure_args)
    assert preview.exit_code == 0, preview.output
    digest = json.loads(preview.stdout)["digest"]
    configured = runner.invoke(app, [*configure_args, "--approve-plan", digest])
    assert configured.exit_code == 0, configured.output
    reviewed = plan_run(project, feature, "T001", store.location[0])
    enqueue_run(project, feature, "T001", store.location[0], reviewed.digest)
    result = runner.invoke(app, ["hooks", "replay", *scope])
    assert result.exit_code == 0, result.output
    observed = json.loads(result.stdout)
    assert observed["observed"] == 1
    status = runner.invoke(app, ["hooks", "status", *scope])
    assert json.loads(status.stdout)["cursor"] == observed["cursor"]
    settings.write_text('{"schema_version":1}')
    pending = runner.invoke(app, configure_args)
    original_digest = json.loads(pending.stdout)["digest"]
    detach = compile_detach(project)
    assert apply_detach(detach, str(detach.to_dict()["digest"]))
    setup = compile_plan(manifest, project)
    assert apply_plan(setup, str(setup.to_dict()["digest"]))
    head = store.head_sequence(reviewed.project.scope)
    for operation in ("status", "replay"):
        fresh = runner.invoke(app, ["hooks", operation, *scope])
        assert fresh.exit_code == 0, fresh.output
        assert json.loads(fresh.stdout)["policy_revision"] is None
    assert head == store.head_sequence(reviewed.project.scope)
    rejected = runner.invoke(app, [*configure_args, "--approve-plan", original_digest])
    assert rejected.exit_code == 2 and "preview changed" in rejected.output
    settings.write_text('{"schema_version":1,"post":[{"id":"cancel","kind":"run.cancelled"}]}')
    preview = runner.invoke(app, configure_args)
    assert (
        runner.invoke(
            app, [*configure_args, "--approve-plan", json.loads(preview.stdout)["digest"]]
        ).exit_code
        == 0
    )
    cancel_run(project, store.location[0], reviewed.digest)
    result = runner.invoke(app, ["hooks", "replay", *scope])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["observed"] == 0


def test_real_scheduler_transition_filters_skip_heartbeats_cleanup_and_legacy_rows(tmp_path):
    from test_leases_and_cancel import NOW, PACKAGE, REVIEWER, _lease, _ready, _scheduler

    from alveo.orchestration.scheduler import CleanupEvidence

    store = store_at(tmp_path)
    hooks = HookJournal(store)
    names = ("task.created", "task.ready", "task.started", "task.before_complete", "task.accepted")
    configure(
        hooks,
        post=[{"id": kind.replace(".", "-").replace("_", "-"), "kind": kind} for kind in names],
    )
    scheduler = _scheduler(store.location[0])
    _ready(scheduler)
    lease = _lease(scheduler)
    scheduler.record_start(
        lease, authenticated=WORKER, live_admission_digest=PACKAGE.admission_digest, now=NOW
    )
    scheduler.heartbeat(lease, authenticated=WORKER, now=NOW)
    scheduler.submit_result(
        lease, authenticated=WORKER, result_digest="c" * 64, evidence_ref="private-ref", now=NOW
    )
    scheduler.confirm_cleanup(
        lease,
        evidence=CleanupEvidence(termination_ref="stopped", reconciliation_ref="none"),
        now=NOW,
    )
    scheduler.accept(
        PACKAGE.package_id,
        reviewer=REVIEWER,
        result_digest="c" * 64,
        review_ref="private-review",
        live_admission_digest=PACKAGE.admission_digest,
        now=NOW,
    )
    sources = store.read_events(SCOPE, kinds=("scheduler.task-state",))
    legacy = json.loads(sources[0].payload_json)
    legacy.pop("transition", None)
    store.append(
        SCOPE,
        EventInput(
            event_id="scheduler-legacy",
            actor_id="coordinator",
            kind="scheduler.task-state",
            correlation_id="scheduler-v1",
            payload=legacy,
        ),
    )
    result = hooks.replay(SCOPE, COORDINATOR, ROSTER)
    assert result.observed == len(names)
    receipts = store.read_events(SCOPE, kinds=("hooks.observed",))
    assert [json.loads(row.payload_json)["transition"] for row in receipts] == list(names)
    assert all("private-ref" not in row.payload_json for row in receipts)
    assert hooks.replay(SCOPE, COORDINATOR, ROSTER).observed == 0


def test_invalid_config_and_checkpoint_provenance_cannot_suppress_pending_hooks(tmp_path):
    store = store_at(tmp_path)
    hooks = HookJournal(store)
    revision = configure(hooks, post=[{"id": "observe", "kind": "run.planned"}])
    source = append_event(store, "reviewed-run", "run.planned")
    store.append(
        SCOPE,
        EventInput(
            event_id="incorrect-cursor",
            kind="hooks.checkpoint",
            actor_id=WORKER.actor_id,
            correlation_id=revision,
            causation_id=source.event_id,
            payload={"cursor": source.sequence},
        ),
    )
    with pytest.raises(HookError, match="checkpoint"):
        hooks.status(SCOPE)
    store.append(
        SCOPE,
        EventInput(
            event_id="incorrect-policy",
            kind="hooks.configured",
            actor_id=WORKER.actor_id,
            correlation_id="hooks-policy-v1",
            causation_id=revision,
            payload={"previous": revision, "policy": {"schema_version": 1}},
        ),
    )
    with pytest.raises(HookError, match="policy"):
        hooks.guard_effect(source, Action(capability="contracts", operation="update"))


def test_failed_agent_observation_is_bound_to_the_failed_attempt(tmp_path):
    from test_leases_and_cancel import NOW, PACKAGE, _lease, _ready, _scheduler

    from alveo.orchestration.scheduler import CleanupEvidence

    store = store_at(tmp_path)
    hooks = HookJournal(store)
    configure(hooks, post=[{"id": "observe-failure", "kind": "agent.failed"}])
    scheduler = _scheduler(store.location[0])
    _ready(scheduler)
    lease = _lease(scheduler)
    scheduler.record_start(
        lease, authenticated=WORKER, live_admission_digest=PACKAGE.admission_digest, now=NOW
    )
    scheduler.report_failure(lease, authenticated=WORKER, evidence_ref="private-proof", now=NOW)
    scheduler.confirm_cleanup(
        lease,
        evidence=CleanupEvidence(termination_ref="stopped", reconciliation_ref="none"),
        now=NOW,
    )
    assert hooks.replay(SCOPE, COORDINATOR, ROSTER).observed == 1
    row = store.read_events(SCOPE, kinds=("hooks.observed",))[0]
    failed = store.get_event(SCOPE, row.causation_id)
    assert (
        failed.actor_id == WORKER.actor_id
        and json.loads(failed.payload_json)["state"]["generation"] == 1
    )
    assert "private-proof" not in row.payload_json


def test_a_historical_policy_replays_and_a_mislabelled_scheduler_row_stops_at_prior_cursor(
    tmp_path,
):
    from test_leases_and_cancel import NOW, PACKAGE, _scheduler

    store = store_at(tmp_path)
    hooks = HookJournal(store)
    policy = HookPolicy.model_validate_json(
        '{"schema_version":1,"post":[{"id":"observe","kind":"task.accepted"}]}'
    )
    preview = hooks.preview(SCOPE, policy)
    revision = "hook-policy-" + preview["digest"]
    saved = store.append(
        SCOPE,
        EventInput(
            event_id=revision,
            actor_id=OWNER.actor_id,
            kind="hooks.configured",
            correlation_id="hooks-policy-v1",
            payload={"previous": None, "policy": policy.model_dump(mode="json")},
        ),
    )
    assert hooks.status(SCOPE).policy_revision == revision
    _scheduler(store.location[0]).plan(PACKAGE, now=NOW)
    real = store.read_events(SCOPE, kinds=("scheduler.task-state",))[0]
    body = json.loads(real.payload_json)
    body["transition"] = "task.accepted"
    store.append(
        SCOPE,
        EventInput(
            event_id="scheduler-" + "0" * 32,
            actor_id=real.actor_id,
            kind=real.kind,
            correlation_id=real.correlation_id,
            payload=body,
        ),
    )
    with pytest.raises(HookError, match="scheduler transition"):
        hooks.replay(SCOPE, COORDINATOR, ROSTER)
    assert hooks.status(SCOPE).cursor == saved.sequence
    assert not store.read_events(SCOPE, kinds=("hooks.observed",))


def test_effect_guard_keeps_registered_and_unregistered_authority_separate(tmp_path):
    store = store_at(tmp_path)
    hooks = HookJournal(store, registration_instance="a" * 64)
    revision = configure(
        hooks, pre=[{"id": "deny-update", "capability": "contracts", "operation": "update"}]
    )
    source = append_event(store, "reserved", "effect.reserved")
    action = Action(capability="contracts", operation="update")
    with pytest.raises(HookError, match="deny-update"):
        hooks.guard_effect(source, action)
    with pytest.raises(HookError, match="registration"):
        HookJournal(store).guard_effect(source, action)
    other = HookJournal(store, registration_instance="b" * 64)
    assert other.status(SCOPE).policy_revision is None
    assert configure(other) != revision


def test_unbound_legacy_policy_requires_fresh_review_for_registered_dispatch(tmp_path):
    store = store_at(tmp_path)
    unbound = HookJournal(store)
    old = configure(unbound)
    registered = HookJournal(store, registration_instance="a" * 64)
    source = append_event(store, "reserved", "effect.reserved")
    action = Action(capability="contracts", operation="read")
    with pytest.raises(HookError, match="registration"):
        registered.guard_effect(source, action)
    with pytest.raises(HookError, match="registration"):
        registered.status(SCOPE)
    assert unbound.status(SCOPE).policy_revision == old
    new = configure(registered)
    assert registered.guard_effect(source, action).policy_revision == new
    assert registered.status(SCOPE).policy_revision == new != old


def test_registered_project_attachment_is_private_once_per_registration(tmp_path):
    from alveo.orchestration.runs import _project

    store = store_at(tmp_path)
    root = tmp_path / "source"
    root.mkdir()
    manifest = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "delivery", "kind": "software", "roots": ["."]},
            "specification": {"provider": "none", "required": False},
        }
    )
    settings = tmp_path / "hooks.json"
    settings.write_text(
        json.dumps(
            {"schema_version": 1, "post": [{"id": "registered", "kind": "project.attached"}]}
        )
    )

    def invoke(*args):
        response = CliRunner().invoke(
            app, ["hooks", *args, "--root", str(root), "--store", str(store.location[0])]
        )
        assert response.exit_code == 0, (response.output, response.exception)
        return json.loads(response.stdout)

    for _ in range(2):
        setup = compile_plan(manifest, root)
        assert apply_plan(setup, str(setup.to_dict()["digest"]))
        project = _project(root, provider=None)
        head = store.head_sequence(project.scope)
        plan = invoke("configure", str(settings))
        assert store.head_sequence(project.scope) == head
        invoke("configure", str(settings), "--approve-plan", plan["digest"])
        assert invoke("replay")["observed"] == 1
        fresh = invoke("configure", str(settings))
        invoke("configure", str(settings), "--approve-plan", fresh["digest"])
        assert invoke("replay")["observed"] == 0
        detach = compile_detach(root)
        assert apply_detach(detach, str(detach.to_dict()["digest"]))
    rows = store.read_events(project.scope, kinds=("project.attached",))
    assert len(rows) == 2 and rows[0].event_id != rows[1].event_id
    assert all(str(root) not in row.payload_json for row in rows)


def test_tool_hooks_use_committed_dispatch_and_receiver_boundaries(tmp_path):
    import test_effect_crash_windows as effects

    store, binding, intent, grant, authority = effects._session(tmp_path)
    hooks = HookJournal(store)
    policy = HookPolicy.model_validate(
        {
            "schema_version": 1,
            "post": [
                {"id": "before", "kind": "tool.before_call"},
                {"id": "after", "kind": "tool.after_call"},
            ],
        }
    )
    hooks.configure(
        effects.SCOPE,
        policy,
        effects.OWNER,
        effects.ROSTER,
        hooks.preview(effects.SCOPE, policy)["digest"],
    )
    journal = effects.EffectJournal(store)
    journal.stage(intent, binding, effects.WORKER, grant, authority=authority, now=effects.NOW)

    def replay():
        return hooks.replay(effects.SCOPE, effects.COORDINATOR, effects.ROSTER).observed

    assert replay() == 0
    claim = journal.claim(
        intent, binding, effects.WORKER, grant, authority=authority, now=effects.NOW
    )
    assert replay() == 1
    journal.record_observation(
        intent,
        effects._evidence(intent, claim.claim_id),
        effects.COORDINATOR,
        authority=authority,
        now=effects.NOW,
    )
    assert replay() == 1
    assert replay() == 0


def test_requested_team_review_records_proposal_without_decision_or_dispatch(tmp_path):
    from test_advisor_inputs import _registered_project, graph, inputs

    from alveo.cli.hooks import _local_roles
    from alveo.orchestration.runs import _project

    root = tmp_path / "source"
    _registered_project(root)
    project = _project(root, provider=None)
    store = store_at(tmp_path)
    hooks = HookJournal(store, registration_instance=project.registration_instance)
    owner, coordinator, roster = _local_roles(project.scope)
    policy = HookPolicy.model_validate(
        {
            "schema_version": 1,
            "post": [
                {"id": "proposed", "kind": "team.proposal"},
                {"id": "approval", "kind": "approval.requested"},
            ],
        }
    )
    hooks.configure(
        project.scope, policy, owner, roster, hooks.preview(project.scope, policy)["digest"]
    )
    path = graph(tmp_path / "workflow.json")
    observations = tmp_path / "inputs.json"
    values = inputs() | {"project": {"root": str(root)}}
    values["policy"]["component_owners"] = {"api": "delivery", "ui": "delivery"}
    observations.write_text(json.dumps(values))
    args = [
        "workflow",
        "decision",
        str(path),
        "--inputs",
        str(observations),
        "--store",
        str(store.location[0]),
        "--json",
    ]
    runner = CliRunner()
    assert runner.invoke(app, args).exit_code == 0
    assert not store.read_events(project.scope, kinds=("team.proposal",))
    for extra in (["--step", "api"], ["--approve", "fake"], ["--action", "reject"]):
        assert runner.invoke(app, args + ["--request-review", *extra]).exit_code == 2
    for _ in range(2):
        result = runner.invoke(app, args + ["--request-review"])
        assert result.exit_code == 0, (result.output, result.exception)
        assert json.loads(result.stdout)["status"] == "pending"
    assert hooks.replay(project.scope, coordinator, roster).observed == 2
    assert hooks.replay(project.scope, coordinator, roster).observed == 0
    events = store.read_events(
        project.scope, kinds=("team.proposal", "team.decision", "scheduler.task-state")
    )
    assert len(events) == 1 and events[0].kind == "team.proposal"
    assert str(root) not in events[0].payload_json and "delivery" not in events[0].payload_json
