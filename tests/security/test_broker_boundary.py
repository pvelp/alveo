"""Broker claims use a disposable scheduler and test-only identities."""

import asyncio
import hashlib
import json
import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from alveo.domain.runtime import (
    CapabilityEvidence,
    CapabilityReport,
    CapabilityUnavailable,
    ContextRef,
    ExecutableIdentity,
    Invocation,
    PreparedContext,
    ProfileBinding,
    RoleRef,
    RuntimeScope,
)
from alveo.orchestration.effects import DispatchBinding, EffectError, EffectJournal, EffectPhase
from alveo.orchestration.scheduler import DurableScheduler, SchedulerLimits, WorkPackage
from alveo.security import isolation
from alveo.security.approvals import ApprovalLedger, EffectAuthority
from alveo.security.authority import (
    AuthorityAssignment,
    AuthorityRole,
    AuthorityRoster,
    IdentityKind,
)
from alveo.security.policy import (
    Action,
    Disposition,
    PolicyContext,
    PolicyLayer,
    PolicyRule,
    PolicyScope,
    Principal,
)
from alveo.storage import LocalEventStore, ProjectScope, supports_fixed_wal

SCOPE = ProjectScope(tenant_id="tenant", project_id="project")
WORKER = Principal(actor_id="worker", tenant_id=SCOPE.tenant_id, project_id=SCOPE.project_id)
OWNER = replace(WORKER, actor_id="owner")
COORDINATOR = replace(WORKER, actor_id="coordinator")
ROSTER = AuthorityRoster(
    tenant_id=SCOPE.tenant_id,
    project_id=SCOPE.project_id,
    assignments=(
        AuthorityAssignment(WORKER, AuthorityRole.EXECUTOR, IdentityKind.SERVICE),
        AuthorityAssignment(OWNER, AuthorityRole.HUMAN_APPROVER, IdentityKind.HUMAN),
        AuthorityAssignment(COORDINATOR, AuthorityRole.COORDINATOR, IdentityKind.SERVICE),
    ),
)
NONCE = "e" * 32
WAL = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


def authorize(directory, resource_id, make_intent):
    from alveo.security.broker import BrokerAuthority

    now = datetime.now(UTC)
    directory.mkdir(mode=0o700)
    store = LocalEventStore(directory)
    limits = SchedulerLimits(
        max_leases=1, max_reserved_units=1, heartbeat_seconds=30, max_lease_seconds=60
    )
    scheduler = DurableScheduler(store, COORDINATOR, ROSTER, limits, allow_legacy_admission=True)
    package = WorkPackage(
        scope=SCOPE,
        package_id="package",
        run_id="run",
        input_digest="a" * 64,
        admission_digest="b" * 64,
        resources=(resource_id,),
        budget_units=1,
    )
    scheduler.plan(package, now=now)
    ready = scheduler.admit(
        "package",
        reviewed_digest=package.digest,
        live_admission_digest=package.admission_digest,
        now=now,
    )
    lease = scheduler.acquire(
        "package",
        WORKER,
        expected_revision=ready.revision,
        live_admission_digest=package.admission_digest,
        deadline=now + timedelta(seconds=50),
        now=now,
    )
    scheduler.record_start(
        lease, authenticated=WORKER, live_admission_digest=package.admission_digest, now=now
    )
    binding = DispatchBinding(lease=lease, admission_digest=package.admission_digest)
    intent = make_intent(binding)
    resource = intent.scope.resource
    rules = (
        PolicyRule("effect", intent.scope, Disposition.NEEDS_APPROVAL, ()),
        *(
            PolicyRule(
                operation,
                PolicyScope(actor, resource, Action(capability=cap, operation=operation)),
                Disposition.ALLOW,
            )
            for actor, cap, operation in (
                (OWNER, "approval", "issue"),
                (OWNER, "approval", "revoke"),
                (COORDINATOR, "approval", "consume"),
                (COORDINATOR, "effect", "reconcile"),
            )
        ),
    )
    authority = EffectAuthority(
        roster=ROSTER,
        policy=PolicyContext(revision="p1", **{layer.value: rules for layer in PolicyLayer}),
        resource=resource,
        action=intent.scope.action,
        target_account=intent.target_account,
        context_revision=binding.context_revision,
    )
    grant = ApprovalLedger(store).issue(
        intent,
        presented=intent,
        issuer=OWNER,
        authority=authority,
        issued_at=now,
        expires_at=now + timedelta(seconds=50),
        nonce=NONCE,
    )
    EffectJournal(store).stage(intent, binding, WORKER, grant, authority=authority, now=now)
    return BrokerAuthority(store, binding, WORKER, grant, COORDINATOR, lambda: authority)


@pytest.fixture
def root(tmp_path):
    from alveo.security.broker import BrokerRoot

    folder = tmp_path.resolve() / "worker"
    folder.mkdir(mode=0o700)
    return BrokerRoot.capture(folder)


@pytest.mark.parametrize(
    "name",
    [
        "../escape",
        "/tmp/escape",
        "work//name",
        "./name",
        "x\\y",
        ".GiT/config",
        ".alveo/project",
        "work/.codex/config",
        "hooks/post-checkout",
        "a/../b",
        "x.",
        "events.sqlite3",
        "work/id_rsa",
        "work/auth.json",
        "work/credentials.json",
    ],
)
def test_control_state_and_ambiguous_names_fail_before_preview(root, name):
    for folder in ("work", "hooks", "a"):
        (root.path / folder).mkdir()
    with pytest.raises(CapabilityUnavailable):
        root.file_plan(SCOPE, name, b"data")


def test_root_aliases_linked_files_and_substituted_directories_are_denied(root, tmp_path):
    outside = tmp_path.resolve() / "sibling"
    outside.mkdir(mode=0o700)
    (outside / "private").write_bytes(b"private")
    (root.path / "link").symlink_to(outside, target_is_directory=True)
    with pytest.raises(CapabilityUnavailable):
        type(root).capture(root.path / "link")
    (root.path / "hard").hardlink_to(outside / "private")
    (root.path / "soft").symlink_to(outside / "private")
    for name in ("link/leak", "soft", "hard"):
        with pytest.raises(CapabilityUnavailable):
            root.file_plan(SCOPE, name, b"data")
    root.path.rename(tmp_path / "original")
    outside.rename(root.path)
    with pytest.raises(CapabilityUnavailable):
        root.file_plan(SCOPE, "leak", b"data")


@WAL
def test_rooted_publication_checks_authority_and_exact_bytes_then_consumes_once(root, tmp_path):
    plan = root.file_plan(SCOPE, "result.txt", b"reviewed")
    auth = authorize(
        tmp_path / "journal",
        plan.resource_id,
        lambda binding: plan.intent("effect-file", binding, audience="local", policy_revision="p1"),
    )
    for wrong in (
        replace(auth, authenticated=OWNER),
        replace(
            auth,
            resolve=lambda: replace(
                auth.resolve(), policy=replace(auth.resolve().policy, platform=())
            ),
        ),
    ):
        with pytest.raises(EffectError):
            root.publish(plan, b"reviewed", wrong)
    with pytest.raises(EffectError):
        root.publish(plan, b"changed", auth)
    assert not (root.path / "result.txt").exists()
    root.publish(plan, b"reviewed", auth)
    file = root.path / "result.txt"
    assert file.read_bytes() == b"reviewed" and file.stat().st_mode & 0o777 == 0o600
    assert EffectJournal(auth.store).inspect(auth.grant.intent).phase == EffectPhase.APPLIED
    with pytest.raises((EffectError, CapabilityUnavailable)):
        root.publish(plan, b"reviewed", auth)
    with pytest.raises(CapabilityUnavailable):
        root.file_plan(SCOPE, "result.txt", b"replacement")


@WAL
def test_parent_substitution_before_publication_preserves_sibling(root, tmp_path):
    (root.path / "work").mkdir()
    plan = root.file_plan(SCOPE, "work/out", b"data")
    auth = authorize(
        tmp_path / "journal",
        plan.resource_id,
        lambda binding: plan.intent("effect", binding, audience="local", policy_revision="p1"),
    )
    (root.path / "work").rmdir()
    (root.path / "work").symlink_to(tmp_path)
    with pytest.raises((CapabilityUnavailable, EffectError)):
        root.publish(plan, b"data", auth)
    assert not (tmp_path / "out").exists()


@WAL
@pytest.mark.parametrize("success", [True, False, "drift", "cancel", "helper"])
def test_process_claim_is_scoped_durable_and_not_replayed(root, tmp_path, monkeypatch, success):
    """Only the disposable Python interpreter. Inject a private test-only verifier inventory."""
    from alveo.providers.runtimes.claude import parse_claude_stream
    from alveo.providers.runtimes.process import ProcessPlan, run_process

    binary = Path(sys.executable).resolve()
    info = binary.stat()
    executable = ExecutableIdentity(
        str(binary), info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns
    )
    binding = ProfileBinding(executable, "1.0.0", "c" * 64, "d" * 64)
    report = CapabilityReport(
        "test-only",
        "test",
        "headless",
        "1.0.0",
        "none",
        (CapabilityEvidence("sandbox", "unverified", "test-only"),),
        binding,
    )
    monkeypatch.setattr(isolation, "runtime_profiles", lambda: (report,))
    profile = isolation.WorkerProfile(
        report, isolation.HostPlatform.current(), isolation.Boundary.ISOLATED_WORKER
    )
    scope = RuntimeScope("tenant", "project", "role", "worker", "workspace", "context", NONCE)
    invocation = Invocation(
        "invocation",
        "package",
        scope,
        PreparedContext(scope, "projection"),
        RoleRef("role", "v1"),
        "input",
        "task",
        frozenset(),
    )
    session = "01234567-1234-1234-1234-123456789abc"
    start = '{"type":"system","subtype":"init","session_id":"' + session + '"}'
    end = '{"type":"result","subtype":"success","is_error":false,"session_id":"' + session + '"}'
    home = tmp_path.resolve() / "home"
    home.mkdir(mode=0o700)
    code = (
        f"import os; assert os.environ['HOME']=={str(home)!r}; open('ran','a').write('x'); "
        f"print({start!r}); print({end!r})"
        if success
        else "open('ran','a').write('x')"
    )
    plan = ProcessPlan(executable, ("-I", "-S", "-c", code), b"PRIVATE-INPUT")
    if success == "helper":
        plan = replace(plan, args=(*plan.args, "--settings", "{}"))
    broker = process_fixture(root, tmp_path, profile, invocation, home, plan)
    auth = broker.authorization
    if success == "helper":
        unsupported = replace(
            broker,
            verify=lambda p: replace(
                broker.verify(p), passed=broker.verify(p).passed - {"native-api-helper"}
            ),
        )
        with pytest.raises(CapabilityUnavailable):
            run_process(plan, broker=unsupported, parse=parse_claude_stream)
        assert not (root.path / "ran").exists()
        return
    for wrong in (
        replace(broker, verify=None),
        replace(broker, qualify=None),
        replace(broker, home=root),
        replace(broker, current=lambda: None),
        replace(broker, invocation=replace(invocation, work_package_id="other")),
    ):
        with pytest.raises((EffectError, CapabilityUnavailable)):
            run_process(plan, broker=wrong, parse=parse_claude_stream)
    with pytest.raises((EffectError, CapabilityUnavailable)):
        run_process(replace(plan, stdin=b"changed"), broker=broker, parse=parse_claude_stream)
    assert not (root.path / "ran").exists()
    if success == "drift":
        selected = binding

        def drift(chunks):
            nonlocal selected
            parsed = parse_claude_stream(chunks)
            selected = replace(binding, configuration_digest="f" * 64)
            return parsed

        result = run_process(plan, broker=replace(broker, current=lambda: selected), parse=drift)
        assert result.termination == "unknown" and not result.events
    elif success == "cancel":
        from threading import Event

        stop = Event()
        stop.set()
        result = run_process(plan, broker=broker, parse=parse_claude_stream, cancel=stop)
        assert result.termination == "cancelled" and not result.events
    else:
        result = run_process(plan, broker=broker, parse=parse_claude_stream)
        assert result.termination == ("succeeded" if success else "failed")
    reopened = LocalEventStore(tmp_path / "journal", create=False)
    state = EffectJournal(reopened).inspect(auth.grant.intent)
    assert state.phase == (EffectPhase.APPLIED if success is True else EffectPhase.UNKNOWN)
    assert "PRIVATE-INPUT" not in repr(reopened.read_events(SCOPE))
    with pytest.raises(EffectError):
        run_process(plan, broker=broker, parse=parse_claude_stream)
    if success == "cancel":
        assert not (root.path / "ran").exists()
    else:
        assert (root.path / "ran").read_text() == "x"


def process_fixture(root, tmp_path, profile, invocation, home, plan):
    from alveo.security.broker import ProcessBroker, ProcessTarget

    binding = profile.report.observation
    work = isolation.Workload.VALIDATOR
    target = ProcessTarget(root, profile, work, invocation, type(root).capture(home))
    auth = authorize(
        tmp_path / "journal",
        target.resource_id,
        lambda lease: target.intent(plan, lease, audience="local", policy_revision="p1"),
    )
    now = datetime.now(UTC)
    until = now + timedelta(minutes=1)
    controls = frozenset(isolation.admit(profile, work, current=binding).unverified_controls) | {
        "native-auth-home",
        "immutable-executable",
        "process-limits",
        "private-cwd",
    }
    if "--settings" in plan.flags:
        controls |= {"native-api-helper"}
    broker = ProcessBroker(
        authorization=auth,
        root=root,
        profile=profile,
        workload=work,
        invocation=invocation,
        current=lambda: binding,
        home=target.home,
        verify=lambda probe: isolation.ControlReceipt(probe, controls, "e" * 64, now, until),
        qualify=lambda probe: isolation.RuntimeReceipt(
            probe, plan.flags, invocation.required_capabilities | {"sandbox"}, "f" * 64, now, until
        ),
    )
    return broker


@WAL
@pytest.mark.parametrize("provider", ["codex", "claude-code"])
@pytest.mark.parametrize("status", [0, 7])
@pytest.mark.parametrize("routing", ["default", "verified", "stale", "wrong-package", "expired"])
def test_fixture_adapter_uses_private_home_and_collects_only_after_exit(
    root, tmp_path, provider, status, routing
):
    """Scripted wire format and synthetic receipts, no provider software or accounts."""
    from alveo.providers.runtimes.claude import ClaudeAdapter
    from alveo.providers.runtimes.codex import CodexAdapter
    from alveo.providers.runtimes.headless import RESULT_SCHEMA, HeadlessGrant
    from alveo.providers.runtimes.profiles import runtime_profiles

    prompt = b"Review the selected project summary."
    sid = "01234567-1234-1234-1234-123456789abc"
    answer = {"status": "proposed", "summary": "Review complete."}
    home = tmp_path.resolve() / "private-home"
    home.mkdir(mode=0o700)
    if provider == "codex":
        adapter_type = CodexAdapter
        auth_mode = "native-openai"
        (root.path / "alveo-result.schema.json").write_text(RESULT_SCHEMA)
        rows = [
            {"type": "thread.started", "thread_id": sid},
            {
                "type": "item.completed",
                "item": {"type": "agent_message", "text": json.dumps(answer)},
            },
            {
                "type": "turn.completed",
                "usage": {
                    "input_tokens": 11,
                    "output_tokens": 5,
                    "cached_input_tokens": 1,
                    "reasoning_output_tokens": 0,
                },
            },
        ]
    else:
        adapter_type = ClaudeAdapter
        auth_mode = "anthropic-api"
        rows = [
            {
                "type": "system",
                "subtype": "init",
                "session_id": sid,
                "tools": [],
                "mcp_servers": [],
            },
            {
                "type": "result",
                "subtype": "success",
                "session_id": sid,
                "is_error": False,
                "structured_output": answer,
                "usage": {"input_tokens": 11, "output_tokens": 5},
            },
        ]
    binary = tmp_path.resolve() / "wire-fixture"
    binary.write_text(
        f"#!{Path(sys.executable).resolve()} -I\n"
        "import os,sys\n"
        f"assert os.environ['HOME']=={str(home)!r}\n"
        f"assert sys.stdin.buffer.read()=={prompt!r}\n"
        f"assert ('--model' in sys.argv) == {routing != 'default'}\n"
        "if '--model' in sys.argv: assert sys.argv[sys.argv.index('--model')+1]=='engineer'\n"
        "open('invoked','a').write('x')\n"
        f"print({json.dumps(rows[0])!r}, flush=True)\n"
        "import time\n"
        "for _ in range(150):\n"
        "    if os.path.exists('observed-start'): break\n"
        "    time.sleep(.01)\n"
        "else: sys.exit(41)\n"
        + "".join(f"print({json.dumps(row)!r})\n" for row in rows[1:])
        + f"sys.exit({status})\n"
    )
    binary.chmod(0o700)
    stat = binary.stat()
    executable = ExecutableIdentity(
        str(binary), stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns
    )
    report = next(p for p in runtime_profiles() if p.profile_id == provider + "-headless")
    binding = ProfileBinding(executable, report.candidate_version, "a" * 64, "b" * 64)
    profile = isolation.WorkerProfile(
        replace(report, observation=binding),
        isolation.HostPlatform.current(),
        isolation.Boundary.ISOLATED_WORKER,
    )
    scope = RuntimeScope(
        "tenant", "project", "role", "worker", "workspace", "context", "assignment"
    )
    invocation = Invocation(
        "invocation",
        "package",
        scope,
        PreparedContext(scope, "projection"),
        RoleRef("role", "v1"),
        "input",
        "task",
        frozenset({"structured-output", "worker-workspaces"}),
    )
    source = ContextRef(scope, ("input",))
    grant = HeadlessGrant(
        invocation, source, report.profile_id, auth_mode, hashlib.sha256(prompt).hexdigest()
    )
    from alveo.orchestration.advisor import ModelReceipt, ModelRoute, VerifiedModel
    from alveo.orchestration.teams import WorkerAssignment

    route = None
    if routing != "default":
        route = ModelRoute(
            name="engineer", role="role", runtime=provider, skills=(), evidence_sha256="f" * 64
        )
    plan = adapter_type.assignment_plan(executable, prompt, None, route)
    broker = process_fixture(root, tmp_path, profile, invocation, home, plan)
    if route:
        lease = broker.authorization.binding.lease
        assignment = WorkerAssignment(
            "api",
            "automatic",
            "a" * 64,
            None,
            lease.package_id,
            "a" * 64 if routing == "wrong-package" else lease.package_digest,
            broker.authorization.binding.admission_digest,
            WORKER,
            1,
            datetime.now(UTC) if routing == "expired" else broker.authorization.grant.expires_at,
            route,
        )
        grant = replace(grant, assignment=assignment)
        original = broker.qualify

        def qualified(probe):
            observed = original(probe)
            model = VerifiedModel(name="engineer", roles=("role",))
            return ModelReceipt(
                probe,
                observed.flags,
                observed.capabilities | {"model-selection"},
                observed.evidence_sha256,
                observed.observed_at,
                observed.expires_at,
                models=() if routing == "stale" else (model,),
            )

        broker = replace(broker, qualify=qualified)
    adapter = adapter_type(grant, current=lambda: grant, broker=broker, prompt=prompt)
    prepared = adapter.prepare_context(source, scope)
    assert adapter.provision_role(invocation.role, prepared) == invocation.role
    ref = adapter.invoke(invocation)

    async def consume():
        kinds = []
        async for event in adapter.stream(ref):
            kinds.append(event.kind)
            if event.kind == "started":
                with pytest.raises(CapabilityUnavailable):
                    adapter.collect(ref)
                (root.path / "observed-start").touch()
        assert kinds[0] == "started"
        return kinds

    if routing in ("stale", "wrong-package", "expired"):
        with pytest.raises(CapabilityUnavailable):
            asyncio.run(consume())
        assert not (root.path / "invoked").exists()
        return
    kinds = asyncio.run(consume())
    assert (root.path / "invoked").read_text() == "x"
    evidence = adapter.collect(ref)
    if status == 0:
        assert kinds[-1] == "completed" and evidence.termination == "succeeded"
        assert evidence.usage.output_tokens == 5 and evidence.session.provider_id == sid
        assert adapter.artifact(ref).summary == "Review complete."
        assert evidence.artifact_ids == (adapter.artifact(ref).artifact_id,)
    else:
        assert kinds[-1] == "failed" and "completed" not in kinds
        assert evidence.termination == "failed"
        assert not evidence.artifact_ids and evidence.session is None
        with pytest.raises(CapabilityUnavailable):
            adapter.artifact(ref)
    assert adapter.cleanup(ref).disposition == "confirmed"
    with pytest.raises(CapabilityUnavailable):
        adapter.collect(ref)


def test_private_root_excludes_native_home_and_bare_git_subdirectories(root, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(root.path))
    with pytest.raises(CapabilityUnavailable):
        type(root).capture(root.path)
    monkeypatch.setenv("HOME", str(tmp_path / "native"))
    parent = root.path / "bare"
    parent.mkdir()
    (parent / "HEAD").write_text("ref: refs/heads/main")
    (parent / "objects").mkdir()
    with pytest.raises(CapabilityUnavailable):
        root.file_plan(SCOPE, "bare/description", b"data")


def test_unknown_nested_parent_permissions_rejected_before_preview(root):
    folder = root.path / "shared"
    folder.mkdir()
    folder.chmod(0o777)
    with pytest.raises(CapabilityUnavailable):
        root.file_plan(SCOPE, "shared/output", b"data")
