import fcntl
import json
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.bootstrap.ownership import apply_detach, compile_detach
from alveo.bootstrap.project import apply_plan, compile_plan, registration_status
from alveo.cli import app
from alveo.config import BootstrapManifest
from alveo.learning.experience import (
    ExperienceError,
    ExperienceJournal,
    project_experience_scope,
)
from alveo.orchestration.budget import BudgetLimits, DispatchBounds
from alveo.orchestration.packages import PackageRequest
from alveo.orchestration.runs import enqueue_run, plan_work_package
from alveo.orchestration.scheduler import (
    CleanupEvidence,
    DurableScheduler,
    SchedulerLimits,
)
from alveo.security.authority import (
    AuthorityAssignment,
    AuthorityRole,
    AuthorityRoster,
    IdentityKind,
)
from alveo.security.policy import Principal
from alveo.storage import (
    EventInput,
    LocalEventStore,
    ProjectScope,
    StoredEvent,
    supports_fixed_wal,
)

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")

NOW = datetime(2026, 12, 11, 12, tzinfo=UTC)
PRIVATE = "test-marker/private-transcript-and-credential"
FEATURE = "specs/001-experience"


def _manifest(*, enabled: bool) -> BootstrapManifest:
    return BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "test-experience", "kind": "software", "roots": ["."]},
            "learning": {"enabled": enabled},
        }
    )


def _register(root: Path, *, enabled: bool) -> None:
    plan = compile_plan(_manifest(enabled=enabled), root)
    assert apply_plan(plan, str(plan.to_dict()["digest"]))


def _project(root: Path, *, enabled: bool = True) -> tuple[Path, ProjectScope]:
    root.mkdir(exist_ok=True)
    for path, content in (
        (".specify/memory/constitution.md", "# Rules\n"),
        (f"{FEATURE}/spec.md", "# Work\n"),
        (f"{FEATURE}/plan.md", "# Plan\n"),
        (f"{FEATURE}/tasks.md", "- [ ] T001 Verify private outcomes\n"),
        ("policy.json", "{}"),
        ("skills.json", "{}"),
        ("criteria.md", "Reviewed evidence"),
    ):
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
    _register(root, enabled=enabled)
    store = root / "state"
    store.mkdir(mode=0o700)
    return store, project_experience_scope(root)


def _outcomes(
    root: Path, *, registered: bool = False, journal: Path | None = None
) -> tuple[Path, str, str]:
    directory, scope = (
        (root / "state", project_experience_scope(root)) if registered else _project(root)
    )
    if journal is not None:
        directory = journal
    store = LocalEventStore(directory)
    coordinator = Principal(
        actor_id="owner", tenant_id=scope.tenant_id, project_id=scope.project_id
    )
    worker = Principal(actor_id="worker", tenant_id=scope.tenant_id, project_id=scope.project_id)
    reviewer = Principal(
        actor_id="reviewer", tenant_id=scope.tenant_id, project_id=scope.project_id
    )
    roster = AuthorityRoster(
        tenant_id=scope.tenant_id,
        project_id=scope.project_id,
        assignments=(
            AuthorityAssignment(coordinator, AuthorityRole.COORDINATOR, IdentityKind.SERVICE),
            AuthorityAssignment(worker, AuthorityRole.EXECUTOR, IdentityKind.SERVICE),
            AuthorityAssignment(reviewer, AuthorityRole.REVIEWER, IdentityKind.HUMAN),
        ),
    )
    scheduler = DurableScheduler(
        store,
        coordinator,
        roster,
        SchedulerLimits(
            max_leases=1,
            max_reserved_units=1,
            heartbeat_seconds=30,
            max_lease_seconds=60,
            dispatch_budget=BudgetLimits(max_steps=4),
        ),
    )
    package = plan_work_package(
        root,
        FEATURE,
        "T001",
        directory,
        PackageRequest(
            policy_lock="policy.json",
            skill_lock="skills.json",
            criteria=("criteria.md",),
            resources=(),
            budget_units=1,
            timeout_seconds=30,
            dispatch_bounds=DispatchBounds(),
        ),
    )
    enqueue_run(root, FEATURE, "T001", directory, package.run_id)
    scheduler.plan(package, now=NOW)
    ready = scheduler.admit(
        package.package_id,
        reviewed_digest=package.digest,
        live_admission_digest=package.admission_digest,
        now=NOW,
    )
    lease = scheduler.acquire(
        package.package_id,
        worker,
        expected_revision=ready.revision,
        live_admission_digest=package.admission_digest,
        deadline=NOW + timedelta(seconds=30),
        now=NOW,
    )
    scheduler.record_start(
        lease, authenticated=worker, live_admission_digest=package.admission_digest, now=NOW
    )
    scheduler.submit_result(
        lease, authenticated=worker, result_digest="c" * 64, evidence_ref=PRIVATE, now=NOW
    )
    reviewed = store.read_events(scope)[-1].event_id
    scheduler.confirm_cleanup(
        lease,
        evidence=CleanupEvidence(termination_ref="stopped", reconciliation_ref="none"),
        now=NOW,
    )
    scheduler.accept(
        package.package_id,
        reviewer=reviewer,
        result_digest="c" * 64,
        review_ref=PRIVATE,
        live_admission_digest=package.admission_digest,
        now=NOW,
    )
    accepted = store.read_events(scope)[-1].event_id
    return directory, reviewed, accepted


def test_private_capture_is_exact_and_idempotent_across_reopen(tmp_path: Path) -> None:
    directory, reviewed, accepted = _outcomes(tmp_path)
    feed = ExperienceJournal(tmp_path, directory)
    first = feed.capture(reviewed)
    assert first.assessment == "hypothesis"
    assert first.source_event_id == reviewed
    assert first.outcome == "submitted-for-review"
    initial = LocalEventStore(directory, create=False).read_events(
        feed.scope, correlation_id="scheduler-v1"
    )[0]
    with pytest.raises(ExperienceError, match="no supported"):
        feed.capture(initial.event_id)

    def capture(_: int):
        return ExperienceJournal(tmp_path, directory).capture(accepted)

    with ThreadPoolExecutor(max_workers=4) as pool:
        copies = list(pool.map(capture, range(8)))
    assert all(record == copies[0] for record in copies)
    assert copies[0].assessment == "reviewed"
    assert copies[0].outcome == "accepted"
    records = ExperienceJournal(tmp_path, directory).records()
    assert len(records) == 2
    assert all(PRIVATE not in record.model_dump_json() for record in records)
    persisted = LocalEventStore(directory, create=False).read_events(
        feed.scope, correlation_id=f"experience-v1-{first.registration_instance}"
    )
    assert len(persisted) == 2
    assert all(PRIVATE not in event.payload_json for event in persisted)


def test_wrong_scope_and_disabled_capture_fail_closed(tmp_path: Path) -> None:
    directory, _, accepted = _outcomes(tmp_path / "source")
    _project(tmp_path / "other")
    with pytest.raises(ExperienceError, match="project journal"):
        ExperienceJournal(tmp_path / "other", directory).capture(accepted)
    disabled_dir, _ = _project(tmp_path / "disabled", enabled=False)
    with pytest.raises(ExperienceError, match="disabled"):
        ExperienceJournal(tmp_path / "disabled", directory).capture(accepted)
    with pytest.raises(ExperienceError, match="disabled"):
        ExperienceJournal(tmp_path / "disabled", disabled_dir, create=True)
    assert not list(disabled_dir.iterdir())
    assert not ExperienceJournal(tmp_path / "source", directory).records()


def test_daily_capture_recovers_a_partial_tick_and_deduplicates_interactive_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory, reviewed, accepted = _outcomes(tmp_path)
    feed = ExperienceJournal(tmp_path, directory)
    feed.register_schedule(
        time_zone="UTC",
        local_time="12:00",
        start_date=NOW.date(),
        request_id="first-schedule",
        now=NOW - timedelta(hours=1),
    )
    started = feed.capture

    def interrupted(event_id: str):
        if event_id == accepted:
            raise OSError("fixture stopped after the first capture")
        return started(event_id)

    monkeypatch.setattr(feed, "capture", interrupted)
    with pytest.raises(OSError, match="fixture stopped"):
        feed.tick(request_id="scheduled-run", now=NOW)
    reopened = ExperienceJournal(tmp_path, directory)
    assert [item.source_event_id for item in reopened.records()] == [reviewed]
    completed = reopened.tick(request_id="scheduled-run", now=NOW)
    assert {item.source_event_id for item in completed.records} == {reviewed, accepted}
    assert reopened.tick(request_id="scheduled-run", now=NOW) == completed
    assert reopened.tick(request_id="scheduled-run") == completed
    assert reopened.capture(accepted) == reopened.records()[-1]
    later = reopened.tick(request_id="next-day", now=NOW + timedelta(days=1))
    assert later.records == ()
    assert len(reopened.records()) == 2


def test_public_cli_lists_sources_captures_one_and_pages_private_records(tmp_path: Path) -> None:
    directory, reviewed, accepted = _outcomes(tmp_path)
    runner = CliRunner()
    scope = ["--root", str(tmp_path), "--store", str(directory)]
    available = runner.invoke(app, ["learning", "sources", *scope])
    assert available.exit_code == 0, available.output
    sources = json.loads(available.stdout)["sources"]
    assert [item["event_id"] for item in sources] == [reviewed, accepted]
    assert PRIVATE not in available.output

    for event_id in (reviewed, accepted):
        captured = runner.invoke(app, ["learning", "capture", event_id, *scope])
        assert captured.exit_code == 0, captured.output
        assert PRIVATE not in captured.output

    first = runner.invoke(app, ["learning", "records", "--limit", "1", *scope])
    assert first.exit_code == 0, first.output
    page = json.loads(first.stdout)
    assert [item["source_event_id"] for item in page["records"]] == [reviewed]
    second = runner.invoke(
        app, ["learning", "records", "--after-sequence", str(page["after_sequence"]), *scope]
    )
    assert second.exit_code == 0, second.output
    assert [item["source_event_id"] for item in json.loads(second.stdout)["records"]] == [accepted]


def test_public_cli_runs_an_opted_in_daily_capture_and_replays_its_receipt(tmp_path: Path) -> None:
    directory, reviewed, accepted = _outcomes(tmp_path)
    runner = CliRunner()
    scope = ["--root", str(tmp_path), "--store", str(directory)]
    scheduled = runner.invoke(
        app,
        [
            "learning",
            "schedule",
            "--request-id",
            "register-once",
            "--start-date",
            NOW.date().isoformat(),
            "--time-zone",
            "UTC",
            "--local-time",
            "12:00",
            "--as-of",
            (NOW - timedelta(hours=1)).isoformat(),
            *scope,
        ],
    )
    assert scheduled.exit_code == 0, scheduled.output
    args = ["learning", "tick", "--request-id", "due-scan", *scope]
    ticked = runner.invoke(app, [*args, "--as-of", NOW.isoformat()])
    assert ticked.exit_code == 0, ticked.output
    receipt = json.loads(ticked.stdout)
    assert {item["source_event_id"] for item in receipt["records"]} == {reviewed, accepted}
    retry = runner.invoke(app, args)
    assert retry.exit_code == 0, retry.output
    assert json.loads(retry.stdout) == receipt
    assert PRIVATE not in retry.output


def test_private_structured_observations_are_bound_and_idempotent(tmp_path: Path) -> None:
    directory, reviewed, accepted = _outcomes(tmp_path)
    feed = ExperienceJournal(tmp_path, directory)
    test = feed.observe(reviewed, kind="test-outcome", label="failed")
    assert test.assessment == "hypothesis"
    assert test.source_outcome == "submitted-for-review"
    assert test.source_event_id == reviewed
    with pytest.raises(ExperienceError, match="independently reviewed"):
        feed.observe(reviewed, kind="reviewer-feedback", label="follow-up")
    feedback = feed.observe(accepted, kind="reviewer-feedback", label="follow-up")
    assert feedback.assessment == "hypothesis"
    assert feedback.source_outcome == "accepted"
    with pytest.raises(ExperienceError, match="classification"):
        feed.observe(accepted, kind="retrospective", label=PRIVATE)

    def replay(_: int):
        return ExperienceJournal(tmp_path, directory).observe(
            accepted, kind="retrospective", label="worked"
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        repeated = list(pool.map(replay, range(8)))
    assert all(item == repeated[0] for item in repeated)
    observed, _ = ExperienceJournal(tmp_path, directory).read_observations()
    assert observed == (test, feedback, repeated[0])
    assert not feed.records()
    persisted = LocalEventStore(directory, create=False).read_events(
        feed.scope, correlation_id=f"experience-observations-v1-{test.registration_instance}"
    )
    assert len(persisted) == 3
    assert all(PRIVATE not in event.payload_json for event in persisted)


def test_observations_cli_refuses_cross_scope_and_free_text(tmp_path: Path) -> None:
    source = tmp_path / "source"
    directory, _, accepted = _outcomes(source)
    other = tmp_path / "other"
    _project(other)
    disabled = tmp_path / "disabled"
    _project(disabled, enabled=False)
    runner = CliRunner()
    observe = [
        "learning",
        "observe",
        accepted,
        "--kind",
        "retrospective",
        "--store",
        str(directory),
    ]
    for root in (other, disabled):
        refusal = runner.invoke(app, [*observe, "--label", "worked", "--root", str(root)])
        assert refusal.exit_code == 2, refusal.output
    unsafe = runner.invoke(app, [*observe, "--label", PRIVATE, "--root", str(source)])
    assert unsafe.exit_code == 2
    assert PRIVATE not in unsafe.output
    success = runner.invoke(app, [*observe, "--label", "worked", "--root", str(source)])
    assert success.exit_code == 0, success.output
    listed = runner.invoke(
        app, ["learning", "observations", "--store", str(directory), "--root", str(source)]
    )
    assert listed.exit_code == 0, listed.output
    assert json.loads(listed.stdout)["observations"] == [json.loads(success.stdout)]


def _detach(root: Path) -> None:
    plan = compile_detach(root)
    assert apply_detach(plan, str(plan.to_dict()["digest"]))


def test_reattachment_does_not_inherit_history_sources_or_schedule(tmp_path: Path) -> None:
    directory, reviewed, accepted = _outcomes(tmp_path)
    old_binding = registration_status(tmp_path)["registration_instance"]
    old = ExperienceJournal(tmp_path, directory)
    old.capture(reviewed)
    old.observe(accepted, kind="retrospective", label="worked")
    schedule = {
        "time_zone": "UTC",
        "local_time": "12:00",
        "start_date": NOW.date(),
        "request_id": "register-once",
        "now": NOW - timedelta(hours=1),
    }
    original = old.register_schedule(**schedule)
    old.tick(request_id="old-collection", now=NOW)
    _detach(tmp_path)
    _register(tmp_path, enabled=True)
    assert registration_status(tmp_path)["registration_instance"] != old_binding
    with pytest.raises(ExperienceError, match="registration changed"):
        old.capture(accepted)

    current = ExperienceJournal(tmp_path, directory)
    assert not current.records()
    assert not current.read_observations()[0]
    assert not current.sources()[0]
    with pytest.raises(ExperienceError, match="registration"):
        current.capture(accepted)
    fresh = current.register_schedule(**schedule)
    assert fresh.schedule.id != original.schedule.id
    assert current.tick(request_id="old-collection", now=NOW).records == ()
    _, _, new_accepted = _outcomes(tmp_path, registered=True)
    assert current.capture(new_accepted).source_event_id == new_accepted


def test_capture_serializes_the_final_consent_check_and_write_with_detach(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory, _, accepted = _outcomes(tmp_path)
    feed = ExperienceJournal(tmp_path, directory)
    original = feed._store.append
    plan = compile_detach(tmp_path)
    approved = str(plan.to_dict()["digest"])
    with ThreadPoolExecutor(max_workers=1) as pool:
        futures = []

        def append(
            scope: ProjectScope, event: EventInput, *, expected_sequence: int | None = None
        ) -> StoredEvent:
            if event.kind == "experience.recorded":
                _assert_bootstrap_lock(tmp_path)
                futures.append(pool.submit(apply_detach, plan, approved))
            return original(scope, event, expected_sequence=expected_sequence)

        monkeypatch.setattr(feed._store, "append", append)
        assert feed.capture(accepted).source_event_id == accepted
        assert futures[0].result(timeout=5)


def _assert_bootstrap_lock(root: Path) -> None:
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        with pytest.raises(BlockingIOError):
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    finally:
        os.close(fd)


def test_schedule_and_observation_writes_hold_the_bootstrap_consent_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory, _, accepted = _outcomes(tmp_path)
    feed = ExperienceJournal(tmp_path, directory)
    append = feed._store.append
    observed = set()

    def checked(
        scope: ProjectScope, event: EventInput, *, expected_sequence: int | None = None
    ) -> StoredEvent:
        _assert_bootstrap_lock(tmp_path)
        observed.add(event.kind)
        return append(scope, event, expected_sequence=expected_sequence)

    monkeypatch.setattr(feed._store, "append", checked)
    feed.register_schedule(
        time_zone="UTC",
        local_time="12:00",
        start_date=NOW.date(),
        request_id="opt-in",
        now=NOW - timedelta(hours=1),
    )
    feed.observe(accepted, kind="retrospective", label="worked")
    feed.tick(request_id="run-scan", now=NOW)
    assert observed == {
        "schedule.registered",
        "schedule.ticked",
        "memory.before_write",
        "experience.recorded",
        "experience.observation-recorded",
        "experience.scan-completed",
    }


@pytest.mark.parametrize(
    "updates",
    (
        {"source_sha256": "e" * 64},
        {"source_sequence": 1},
        {"result_sha256": "e" * 64},
        {"package_sha256": "e" * 64},
        {
            "assessment": "hypothesis",
            "outcome": "submitted-for-review",
            "independent_review_recorded": False,
        },
    ),
)
def test_capture_reads_reject_records_that_disagree_with_durable_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, updates: dict
) -> None:
    directory, _, accepted = _outcomes(tmp_path)
    feed = ExperienceJournal(tmp_path, directory)
    original = feed._store.append

    def append(
        scope: ProjectScope, event: EventInput, *, expected_sequence: int | None = None
    ) -> StoredEvent:
        if event.kind == "experience.recorded":
            event = replace(event, payload={**event.payload, **updates})
        return original(scope, event, expected_sequence=expected_sequence)

    monkeypatch.setattr(feed._store, "append", append)
    feed.capture(accepted)
    with pytest.raises(ExperienceError, match="durable task outcome"):
        ExperienceJournal(tmp_path, directory).records()


@pytest.mark.parametrize("observe", [False, True])
def test_memory_before_write_guard_blocks_capture_and_observations(tmp_path, observe):
    from alveo.cli.hooks import _local_roles
    from alveo.orchestration.events import HookError, HookJournal, HookPolicy

    directory, _, accepted = _outcomes(tmp_path)
    feed = ExperienceJournal(tmp_path, directory)
    journal = HookJournal(feed._store, registration_instance=feed._instance)
    owner, coordinator, roster = _local_roles(feed.scope)
    policy = HookPolicy.model_validate(
        {
            "schema_version": 1,
            "pre": [{"id": "freeze", "capability": "memory", "operation": "write"}],
            "post": [{"id": "audit", "kind": "memory.before_write"}],
        }
    )
    journal.configure(
        feed.scope, policy, owner, roster, journal.preview(feed.scope, policy)["digest"]
    )

    def attempt():
        if observe:
            return feed.observe(accepted, kind="retrospective", label="worked")
        return feed.capture(accepted)

    for _ in range(2):
        with pytest.raises(HookError, match="freeze"):
            attempt()
    assert not feed.records()
    assert not feed.read_observations()[0]
    receipts = feed._store.read_events(feed.scope, kinds=("memory.before_write",))
    assert len(receipts) == 1 and receipts[0].causation_id == accepted
    assert "worked" not in receipts[0].payload_json and PRIVATE not in receipts[0].payload_json
    assert journal.replay(feed.scope, coordinator, roster).observed == 1
    assert journal.replay(feed.scope, coordinator, roster).observed == 0
    replacement = HookPolicy(schema_version=1)
    journal.configure(
        feed.scope, replacement, owner, roster, journal.preview(feed.scope, replacement)["digest"]
    )
    assert attempt() == attempt()


def test_new_memory_veto_before_commit_forces_revalidation(tmp_path, monkeypatch):
    from alveo.cli.hooks import _local_roles
    from alveo.orchestration.events import HookError, HookJournal, HookPolicy

    directory, _, accepted = _outcomes(tmp_path)
    feed = ExperienceJournal(tmp_path, directory)
    journal = HookJournal(feed._store, registration_instance=feed._instance)
    owner, _, roster = _local_roles(feed.scope)
    policy = HookPolicy.model_validate(
        {
            "schema_version": 1,
            "pre": [{"id": "freeze", "capability": "memory", "operation": "write"}],
        }
    )
    append = feed._store.append
    installed = False

    def change_policy(scope, event, **options):
        nonlocal installed
        if not installed and event.kind == "experience.recorded":
            installed = True
            journal.configure(
                scope, policy, owner, roster, journal.preview(scope, policy)["digest"]
            )
        return append(scope, event, **options)

    monkeypatch.setattr(feed._store, "append", change_policy)
    with pytest.raises(HookError, match="freeze"):
        feed.capture(accepted)
    assert installed and not feed.records()
    assert len(feed._store.read_events(feed.scope, kinds=("memory.before_write",))) == 1


def test_memory_hook_rejects_relabelled_parent_registration(tmp_path):
    from alveo.orchestration.hook_lifecycle import current_receipt, receipt

    directory, _, accepted = _outcomes(tmp_path)
    feed = ExperienceJournal(tmp_path, directory)
    other = "b" * 64
    row = feed._store.append(
        feed.scope, receipt(feed.scope, other, "memory.before_write", "c" * 64, accepted)
    )
    assert not current_receipt(feed._store, other, row)
