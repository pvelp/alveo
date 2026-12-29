"""Owner-scoped release review using the actual coordinator and DriftJournal."""

import hashlib
import json

import pytest
from test_canonical_drift import REQ, REV
from test_canonical_drift import reviewed as reviewed
from test_canonical_task_updates import work as work
from typer.testing import CliRunner

from alveo.cli import app
from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write(root, name, data):
    raw = data if isinstance(data, bytes) else json.dumps(data).encode()
    (root / name).write_bytes(raw)
    return {"path": name, "sha256": sha(raw)}


@pytest.fixture
def candidate(reviewed):
    ed25519 = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ed25519")

    from alveo.quality.release import ReleasePlan

    root, package, _, journal, _, _, record, _ = reviewed
    decision = record("consistent")
    owner = ed25519.Ed25519PrivateKey.generate()
    policy = {
        "schema_version": 1,
        "version": "1.0.0",
        "project_scope": package.scope.project_id,
        "revision": REV,
        "owner_key": owner.public_key().public_bytes_raw().hex(),
        "artifacts": [
            {"kind": kind, **write(root, kind + ".bin", b"fixture-" + kind.encode())}
            for kind in (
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
            )
        ],
        "checks": [],
    }

    def check(name, category, outcome="pass", waivable=False, **updates):
        report = {
            "schema_version": 1,
            "id": name,
            "category": category,
            "revision": REV,
            "project_scope": package.scope.project_id,
            "review_id": decision.review_id,
            "requirement": REQ,
            "outcome": outcome,
            "tool": "pytest",
            "tool_version": "9.2.0",
            "environment": "macos-arm64",
            "command_id": "verify-package",
            "exit_code": {"pass": 0, "fail": 1}.get(outcome),
            "output": write(root, name + ".log", b"synthetic check output " + name.encode()),
            "inventory_sha256": ReleasePlan.inventory_digest(
                policy["version"],
                policy["artifacts"],
                profile=policy.get("profile"),
                candidate_sha256=policy.get("candidate_sha256"),
            ),
            **updates,
        }
        policy["checks"].append(
            {
                "id": name,
                "requirement": REQ,
                "category": category,
                "review_id": decision.review_id,
                "report": write(root, name + ".json", report),
                "waivable": waivable,
            }
        )

    check("offline", "deterministic")
    check("boundary", "security")

    def run(*, approvals=None, code=0, pinned=None, profile=None, campaign=None):
        path = root.parent / "plan.json"
        path.write_text(json.dumps(policy))
        args = [
            "audit",
            "release",
            str(path),
            "--root",
            str(root),
            "--store",
            str(journal.location[0]),
            "--policy-sha256",
            pinned or sha(path.read_bytes()),
        ]
        if campaign:
            args.extend(["--campaign", str(campaign)])
        if profile:
            args.extend(["--profile", profile])
        if approvals:
            signatures = root.parent / "signatures.json"
            signatures.write_text(json.dumps(approvals))
            args.extend(["--approvals", str(signatures)])
        result = CliRunner().invoke(app, args)
        assert result.exit_code == code, (result.output, result.exception)
        assert "synthetic check output" not in result.output
        return json.loads(result.stdout) if result.stdout else None

    return policy, owner, check, run, root, record, decision


def test_prepared_is_private_scoped_reproducible_and_requires_current_review(candidate):
    policy, _, _, run, root, record, decision = candidate
    report = run()
    assert report == run()
    assert report["status"] == "prepared" and report["published"] is False
    assert report["record"]["checks"][0]["review_id"] == decision.review_id
    trace = report["record"]["traces"][0]
    assert trace["task_id"] == "T001" and trace["generation"] == 1 and trace["code"]
    assert trace["spec_sha256"] and trace["plan_sha256"]
    assert str(root) not in json.dumps(report)
    run(pinned="a" * 64, code=2)
    record("inconsistent", decision.review_id)
    run(code=2)


@pytest.mark.parametrize(
    "file",
    [
        "wheel.bin",
        "offline.log",
        "offline.json",
        "implementation.py",
        "delivery/custom feature/plan.md",
        "delivery/custom feature/spec.md",
    ],
)
def test_changed_preimages_and_absent_evidence_cannot_be_waived(candidate, file):
    *_, run, root, _, _ = candidate
    path = root / file
    path.write_text("changed")
    run(code=2)
    path.unlink()
    run(code=2)


@pytest.mark.parametrize(
    "updates",
    [
        {"revision": "b" * 40},
        {"exit_code": 1},
        {"requirement": "FR-002-001"},
        {"project_scope": "f" * 64},
        {"inventory_sha256": "d" * 64},
        {"review_id": "consistency-" + "e" * 64},
    ],
)
def test_reviewed_report_still_needs_exact_run_and_result(candidate, updates):
    _, _, check, run, *_ = candidate
    check("integration", "protocol", **updates)
    run(code=2)


def sign(private, purpose, digest, subject, reason):
    from alveo.quality.evidence import signing_bytes

    message = signing_bytes(purpose, digest, subject, reason)
    return {
        "purpose": purpose,
        "subject": subject,
        "reason": reason,
        "signature": private.sign(message).hex(),
    }


@pytest.mark.parametrize("outcome", ["skip", "not-run"])
def test_waiver_must_be_signed_for_the_exact_reviewed_policy(candidate, outcome):
    policy, owner, check, run, *_ = candidate
    check("cosmetic", "optional", outcome, True)
    result = run(code=2)
    assert result["checks"][-1]["outcome"] == outcome and "record" not in result
    waived = sign(owner, "waive", sha(json.dumps(policy).encode()), "cosmetic", "not-applicable")
    approved = run(approvals=[waived])
    assert approved["record"]["checks"][-1]["outcome"] == outcome
    assert approved["record"]["checks"][-1]["waived"]
    assert "cosmetic" not in approved["record"]["verified_checks"]
    run(approvals=[dict(waived, reason="changed")], code=2)
    run(approvals=[waived, waived], code=2)
    policy["version"] = "1.0.1"
    run(approvals=[waived], code=2)


@pytest.mark.parametrize(
    ("category", "outcome", "allowed"),
    [
        ("security", "skip", True),
        ("live", "not-run", True),
        ("optional", "fail", True),
        ("optional", "skip", False),
        ("protocol", "skip", False),
    ],
)
def test_no_waiver_for_hard_failed_or_unapproved_gate(candidate, category, outcome, allowed):
    policy, owner, check, run, *_ = candidate
    check("extra", category, outcome, allowed)
    waiver = sign(owner, "waive", sha(json.dumps(policy).encode()), "extra", "accepted")
    run(approvals=[waiver], code=2)


def test_separate_record_of_external_intent_cannot_claim_publication(candidate):
    policy, owner, _, run, *_ = candidate
    policy["destination_sha256"] = sha(b"synthetic-destination")
    report = run()
    assert report["publication_authorized"] is False
    intent = sign(owner, "publish", report["record_sha256"], "project-github", "release")
    reviewed = run(approvals=[intent])
    assert reviewed["record"] == report["record"]
    assert reviewed["publication_intent"] == intent
    assert reviewed["published"] is False and reviewed["status"] == "prepared"
    run(approvals=[dict(intent, subject="another")], code=2)
    policy["version"] = "2.0.0"
    run(approvals=[intent], code=2)


def test_new_version_needs_fresh_validator_reports(candidate):
    policy, _, _, run, *_ = candidate
    policy["version"] = "1.0.1"
    run(code=2)


def test_external_intent_needs_exact_pinned_destination(candidate):
    _, owner, _, run, *_ = candidate
    unsigned = run()
    intent = sign(owner, "publish", unsigned["record_sha256"], "project-github", "release")
    run(approvals=[intent], code=2)


def test_skipped_required_report_and_failed_checks_keep_distinct_outcomes(candidate):
    _, _, check, run, *_ = candidate
    check("vendor", "live", "skip")
    check("contract", "protocol", "fail")
    report = run(code=2)
    assert [row["outcome"] for row in report["checks"][-2:]] == ["skip", "fail"]
    assert report["status"] == "blocked" and report["published"] is False


@pytest.mark.parametrize("filename", ["plan.json", "signatures.json"])
@pytest.mark.parametrize("link", ["symlink", "hardlink"])
def test_release_inputs_require_one_link_regular_files(candidate, filename, link):
    policy, owner, check, run, root, *_ = candidate
    check("cosmetic", "optional", "skip", True)
    waiver = sign(owner, "waive", sha(json.dumps(policy).encode()), "cosmetic", "not-applicable")
    selected = root.parent / filename
    original = root.parent / "other.json"
    original.touch()
    if link == "symlink":
        selected.symlink_to(original)
    else:
        selected.hardlink_to(original)
    run(approvals=[waiver], code=2)


def test_review_newer_than_scheduler_snapshot_blocks_release(candidate, monkeypatch):
    from alveo.quality import converge

    *_, run, _, _, _ = candidate
    project = converge._project

    def stale(*args):
        snapshot = project(*args)
        snapshot.tasks.clear()
        return snapshot

    monkeypatch.setattr(converge, "_project", stale)
    run(code=2)


def test_release_verification_hook_requires_success_and_explicit_logging(candidate, reviewed):
    from alveo.orchestration.events import HookJournal

    policy, _, _, run, root, _, decision = candidate
    _, _, _, journal, _, _, _, _ = reviewed
    result = run()
    store = journal._store
    assert not store.read_events(journal.scope, kinds=("release.verified",))
    path = root.parent / "plan.json"
    args = [
        "audit",
        "release",
        str(path),
        "--root",
        str(root),
        "--store",
        str(journal.location[0]),
        "--policy-sha256",
        sha(path.read_bytes()),
        "--record-verification",
    ]
    for _ in range(2):
        response = CliRunner().invoke(app, args)
        assert response.exit_code == 0, (response.output, response.exception)
        assert json.loads(response.stdout) == result
    rows = store.read_events(journal.scope, kinds=("release.verified",))
    assert len(rows) == 1 and rows[0].causation_id == decision.review_id
    assert result["record_sha256"] in rows[0].payload_json
    assert policy["owner_key"] not in rows[0].payload_json
    assert HookJournal(store, registration_instance=journal._instance)._current_source(rows[0])
    (root / "offline.log").write_text("edited")
    assert CliRunner().invoke(app, args).exit_code == 2
    assert store.read_events(journal.scope, kinds=("release.verified",)) == rows


def test_profile_observations_are_explicit():
    from alveo.quality.live import REQUIRED, campaign_receipts
    from alveo.quality.profiles import live_profiles

    assert not live_profiles("core")
    assert live_profiles("core-codex") == {"codex", "speckit-codex", "skill-codex", "work-codex"}
    assert live_profiles("full") == REQUIRED.keys()
    with pytest.raises(ValueError):
        live_profiles("other")
    with pytest.raises(ValueError):
        campaign_receipts(None, None, profile="core")


@pytest.fixture
def core_plan(candidate):
    from alveo.quality.scenarios import JOURNEYS, candidate_digest

    policy, _, check, run, root, *_ = candidate
    for folder in (
        "src/alveo",
        "tests",
        "scripts",
        "schemas",
        "examples",
        ".github/workflows",
        ".specify/templates",
        ".agents/skills",
        "docs",
    ):
        (root / folder).mkdir(exist_ok=True, parents=True)
    for path in (
        "uv.lock",
        "pyproject.toml",
        ".specify/tooling/uv.lock",
        ".specify/memory/constitution.md",
        ".gitlab-ci.yml",
        "LICENSE",
        "README.md",
        "README.ru.md",
        "CONTRIBUTING.md",
        "SECURITY.md",
        "specs/008-knowledge/evidence/context-benchmark.json",
        "specs/008-knowledge/evidence/context-rot.json",
        "integrations/README.md",
        "integrations/codex/.agents/plugins/marketplace.json",
        "integrations/codex/plugins/alveo/.codex-plugin/plugin.json",
        "integrations/codex/plugins/alveo/skills/alveo-start/SKILL.md",
        "integrations/codex/setup.py",
        "integrations/codex/mcp.example.json",
        "integrations/openclaw/mcp.example.json",
        "integrations/lobster/status.lobster",
        "specs/014-universal-integration/measurements.md",
        "specs/014-universal-integration/evidence/startup.json",
        "specs/014-universal-integration/evidence/startup-default.json",
        "specs/037-business-portfolio/contracts/application-export.md",
        "specs/037-business-portfolio/contracts/example_export.py",
    ):
        file = root / path
        file.parent.mkdir(exist_ok=True, parents=True)
        if not file.exists():
            file.write_text("test")
    for folder in (root / "specs").glob("[0-9][0-9][0-9]-*"):
        for name in ("spec.md", "plan.md", "tasks.md"):
            if not (folder / name).exists():
                (folder / name).write_text("test")
    digest = candidate_digest(root)
    policy["version"] = "0.1.0.dev0"
    policy.update(profile="core", candidate_sha256=digest, checks=[])
    inventory = policy["artifacts"]
    names = {
        "wheel": "alveo_cli-0.1.0.dev0-py3-none-any.whl",
        "sdist": "alveo_cli-0.1.0.dev0.tar.gz",
        "sbom": "sbom.cdx.json",
        "constraints": "constraints.txt",
    }
    inventory[:] = [a for a in inventory if a["kind"] not in names]
    files = [{"kind": kind, **write(root, name, kind.encode())} for kind, name in names.items()]
    inventory.extend(files)
    manifest = "".join(
        f"{a['sha256']}  {a['path']}\n" for a in sorted(files, key=lambda a: a["path"])
    )
    inventory.append({"kind": "checksums", **write(root, "SHA256SUMS", manifest.encode())})
    report = dict(
        schema_version=1,
        candidate=digest,
        after=digest,
        profile="core",
        local_journeys_complete=True,
        partial_collection=False,
        excluded_tests={},
        pytest_exit=0,
        required_observations=[],
        campaign_status="not-run",
        observations={},
        files={f: {"pass": 1} for group in JOURNEYS.values() for f in group},
        journeys=[
            dict(
                candidate=digest,
                scenario=i,
                local="pass",
                passed=len(group),
                failed=0,
                skipped=0,
                missing=[],
            )
            for i, group in JOURNEYS.items()
        ],
    )
    check("local-suite", "deterministic", output=write(root, "journeys.json", report))
    for name in ("security-suite", "dependency-scan", "secret-scan", "artifact-attestation"):
        check(name, "security")
    for name, system, machine in (
        ("macos-arm64", "Darwin", "arm64"),
        ("linux-arm64", "Linux", "aarch64"),
        ("linux-x86-64", "Linux", "x86_64"),
    ):
        data = b"".join(
            json.dumps(
                dict(
                    profile="core",
                    artifact=a["path"],
                    artifact_sha256=a["sha256"],
                    version="alveo 0.1.0.dev0",
                    platform=dict(system=system, machine=machine),
                    sqlite=dict(concurrent_wal_version_check="pass"),
                    scoped_commands="pass",
                    workspace_portability="pass",
                    definition_authoring="pass",
                    standalone_ledger="pass",
                    project_references="pass",
                )
            ).encode()
            + b"\n"
            for a in files[:2]
        )
        check(name, "platform", environment=name, output=write(root, name + ".jsonl", data))
    return policy, run, root


def test_core_client_changes_invalidate_candidate_but_local_config_is_private(core_plan):
    from alveo.quality.scenarios import candidate_digest

    policy, _, root = core_plan
    before = policy["candidate_sha256"]
    (root / "integrations/codex/plugins/alveo/.mcp.json").write_text("private")
    assert candidate_digest(root) == before
    for path in (root / "integrations").rglob("*"):
        if path.is_file() and path.name != ".mcp.json":
            path.write_text("changed")
            assert candidate_digest(root) != before, path
            path.write_text("test")
    assert candidate_digest(root) == before


@pytest.mark.parametrize("filename", ["application-export.md", "example_export.py"])
def test_core_binds_the_application_contract_and_example(core_plan, filename):
    from alveo.quality.scenarios import candidate_digest

    policy, _, root = core_plan
    before = policy["candidate_sha256"]
    path = root / "specs/037-business-portfolio/contracts" / filename
    original = path.read_bytes()
    path.write_bytes(original + b"\n")
    assert candidate_digest(root) != before
    path.write_bytes(original)
    assert candidate_digest(root) == before
    path.unlink()
    with pytest.raises(FileNotFoundError):
        candidate_digest(root)


def test_core_does_not_authorize_managed_or_full_release(core_plan):
    policy, run, _ = core_plan
    result = run(profile="core")
    assert result["record"]["scope"] == "core" and result["publication_authorized"] is False
    run(profile="core-codex", code=2)
    run(profile="full", code=2)
    policy["candidate_sha256"] = "f" * 64
    run(profile="core", code=2)


def test_generic_inventory_cannot_be_substituted_for_core(candidate):
    candidate[3](profile="core", code=2)


@pytest.mark.parametrize(
    "bad",
    [
        "omitted",
        "category",
        "skipped",
        "host",
        "wheel",
        "duplicate",
        "wal",
        "version",
        "changed",
        "partial",
        "other-profile",
        "suite-skip",
        "file-skip",
        "excluded",
        "partial-collection",
        "source-drift",
    ],
)
def test_scoped_plan_rejects_re_pinned_incomplete_evidence(core_plan, bad):
    policy, run, root = core_plan
    gate = policy["checks"][-1]
    if bad == "source-drift":
        (root / "scripts" / "edited.py").write_text("drift")
    elif bad == "omitted":
        policy["checks"].pop(2)
    elif bad == "category":
        gate["category"] = "optional"
    else:
        if bad in (
            "changed",
            "partial",
            "other-profile",
            "suite-skip",
            "file-skip",
            "excluded",
            "partial-collection",
        ):
            gate = policy["checks"][0]
        path = gate["report"]["path"]
        report = json.loads((root / path).read_bytes())
        out = report["output"]["path"]
        rows = [json.loads(line) for line in (root / out).read_bytes().splitlines()]
        if bad == "skipped":
            report.update(outcome="skip", exit_code=None)
        elif bad == "host":
            rows[0]["platform"]["machine"] = "arm64"
        elif bad == "wheel":
            rows[0]["artifact_sha256"] = "a" * 64
        elif bad == "duplicate":
            rows[0] = rows[1]
        elif bad == "wal":
            rows[1]["sqlite"]["concurrent_wal_version_check"] = "fail"
        elif bad == "version":
            rows[1]["version"] = "alveo 0.9.9"
        elif bad == "changed":
            rows[0]["after"] = "a" * 64
        elif bad == "partial":
            rows[0]["journeys"].pop()
        elif bad == "other-profile":
            rows[0]["profile"] = "full"
        elif bad == "partial-collection":
            rows[0]["partial_collection"] = True
        elif bad == "file-skip":
            rows[0]["files"]["tests/unmapped.py"] = {"skip": 1}
        elif bad == "excluded":
            rows[0]["excluded_tests"]["tests/security/test_policy.py::test_check"] = "optional"
        elif bad == "suite-skip":
            rows[0]["journeys"][0]["skipped"] = 1
        report["output"] = write(root, out, b"\n".join(json.dumps(row).encode() for row in rows))
        gate["report"] = write(root, path, report)
    run(profile="core", code=2)


def test_managed_release_rechecks_real_signatures_at_preparation(core_plan, candidate, monkeypatch):
    from pathlib import Path

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from alveo.quality.profiles import live_profiles
    from alveo.quality.release import ReleasePlan

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from live.test_runtime_acceptance import signed

    policy, run, root = core_plan
    campaign = root.parent / "observations"
    campaign.mkdir()
    keys = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    policy["profile"] = "core-codex"
    names = sorted(live_profiles("core-codex"))
    observations = {}
    for name in names:
        plan, record, sign = signed(campaign, name, identities=keys)
        plan = plan.model_copy(update={"candidate": policy["candidate_sha256"]})
        record = record.model_copy(update={"campaign": plan.digest})
        (campaign / f"{name}.json").write_bytes(sign(record))
        observations[name] = {"status": "pass", "receipt": sha(record.message())}
        candidate[2]("live-" + name, "live")
    policy["campaign_sha256"] = write(campaign, "campaign.json", plan.model_dump_json().encode())[
        "sha256"
    ]
    suite = json.loads((root / "journeys.json").read_bytes())
    suite.update(
        profile="core-codex",
        required_observations=names,
        observations=observations,
        campaign_status="verified",
    )
    for gate in policy["checks"]:
        path = gate["report"]["path"]
        report = json.loads((root / path).read_bytes())
        report["inventory_sha256"] = ReleasePlan.inventory_digest(
            policy["version"],
            policy["artifacts"],
            profile="core-codex",
            candidate_sha256=policy["candidate_sha256"],
        )
        if gate["id"] == "local-suite":
            report["output"] = write(root, "journeys.json", suite)
        gate["report"] = write(root, path, report)
    run(profile="core-codex", code=2)
    result = run(profile="core-codex", campaign=campaign)
    assert result["record"]["scope"] == "core-codex"
    (campaign / "codex-invocation").write_text("different")
    run(profile="core-codex", campaign=campaign, code=2)


def test_full_requires_separate_protected_host_evidence():
    from alveo.quality.profiles import WSL_CASES, required_checks, verify_wsl_receipt

    full = required_checks("full")
    assert set(full) >= {"wsl2", "compose", "oci-scan", "live-claude-code", "live-openbot"}
    assert set(required_checks("core-codex")) < set(full)
    packages = {"pkg.whl": "a" * 64, "pkg.tar.gz": "b" * 64}
    report = dict(
        schema_version=1,
        candidate="d" * 64,
        kernel="6.6-microsoft-standard-WSL2",
        base_revision=REV,
        packages=packages,
        passed=sorted(WSL_CASES),
    )

    def verify(data):
        verify_wsl_receipt(json.dumps(data).encode(), "d" * 64, REV, packages)

    verify(report)
    for fields in (
        {"kernel": "Linux"},
        {"candidate": "e" * 64},
        {"passed": []},
        {"packages": {}},
        {"base_revision": "f" * 40},
    ):
        with pytest.raises(ValueError):
            verify({**report, **fields})


def test_dispatch_ticket_rechecks_private_ledger_and_inventory(
    core_plan, candidate, reviewed, monkeypatch
):
    from pathlib import Path
    from types import SimpleNamespace

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    import core_publication as release

    policy, run, root = core_plan
    digest = sha((root / "SHA256SUMS").read_bytes())
    fields = ("github", policy["version"], REV, digest, "1234")
    subject = release.subject(*fields)
    policy["destination_sha256"] = sha(subject.encode())
    report = run(profile="core")
    intent = sign(candidate[1], "publish", report["record_sha256"], subject, "reviewed")
    plan = root.parent / "plan.json"
    args = SimpleNamespace(
        plan=plan,
        store=reviewed[3].location[0],
        policy_sha256=sha(plan.read_bytes()),
        intent=root.parent / "intent.json",
    )
    args.intent.write_text(json.dumps(intent))
    dispatch = release.ticket(root, args, fields)
    assert dispatch == dict(
        destination="github",
        candidate_run="1234",
        record_sha256=report["record_sha256"],
        reason="reviewed",
        signature=intent["signature"],
    )
    with pytest.raises(ValueError):
        release.ticket(root, args, (*fields[:-1], "1235"))
    (root / "SHA256SUMS").write_bytes(b"changed")
    with pytest.raises(ValueError):
        release.ticket(root, args, fields)
