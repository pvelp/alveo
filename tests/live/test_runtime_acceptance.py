"""Negative and positive protocol checks. Synthetic signatures never attest a live run."""

import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from alveo.quality.live import REQUIRED, Campaign, Observation, inspect_local, verify_observation


def signed(tmp_path, case="codex", *, identities=None):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    witness, review = identities or (Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate())
    plan = Campaign(
        schema_version=1,
        candidate="1" * 64,
        scope="2" * 64,
        nonce="3" * 64,
        witness=witness.public_key().public_bytes_raw().hex(),
        reviewer=review.public_key().public_bytes_raw().hex(),
    )
    version, required = REQUIRED[case]
    now = datetime.now(UTC)
    outputs = {}
    for name in sorted(required):
        data = json.dumps({"case": case, "check": name, "result": "synthetic"}).encode()
        path = f"{case}-{name}"
        (tmp_path / path).write_bytes(data)
        outputs[name] = {"path": path, "sha256": hashlib.sha256(data).hexdigest()}
    record = Observation.model_validate(
        {
            "schema_version": 1,
            "campaign": plan.digest,
            "profile": case,
            "version": version,
            "observed_at": int(now.timestamp()),
            "expires_at": int((now + timedelta(hours=1)).timestamp()),
            "environment": "macos-arm64",
            "checks": outputs,
        }
    )

    def sign(observation):
        first = witness.sign(observation.message()).hex()
        second = review.sign(observation.message() + bytes.fromhex(first)).hex()
        return json.dumps(
            {
                "observation": observation.model_dump(mode="json"),
                "witness": first,
                "reviewer": second,
            }
        ).encode()

    return plan, record, sign


@pytest.mark.parametrize("case", sorted(REQUIRED))
def test_distinct_operators_and_exact_outputs_required(tmp_path, case):
    plan, record, sign = signed(tmp_path, case)
    result = verify_observation(tmp_path, plan, case, sign(record))
    assert result.profile == case and result.campaign == plan.digest
    first = next(iter(record.checks.values()))
    (tmp_path / first.path).write_bytes(b"drift")
    with pytest.raises(ValueError):
        verify_observation(tmp_path, plan, case, sign(record))


@pytest.mark.parametrize(
    "bad",
    [
        "scope",
        "campaign",
        "candidate",
        "reviewer",
        "expired",
        "version",
        "swapped",
        "duplicate",
        "unreviewed",
        "missing",
        "reused",
        "future",
    ],
)
def test_changed_or_partial_live_evidence_is_not_a_pass(tmp_path, bad):
    plan, record, sign = signed(tmp_path)
    raw = sign(record)
    case = "codex"
    if bad == "scope":
        plan = plan.model_copy(update={"scope": "8" * 64})
    if bad == "campaign":
        plan = plan.model_copy(update={"nonce": "8" * 64})
    if bad == "candidate":
        plan = plan.model_copy(update={"candidate": "8" * 64})
    if bad == "reviewer":
        plan = plan.model_copy(update={"reviewer": plan.witness})
    if bad == "expired":
        raw = sign(record.model_copy(update={"expires_at": 1}))
    if bad == "future":
        raw = sign(record.model_copy(update={"observed_at": record.observed_at + 3600}))
    if bad == "version":
        raw = sign(record.model_copy(update={"version": "0.46.0"}))
    if bad == "swapped":
        case = "claude-code"
    if bad == "duplicate":
        raw = b'{"reviewer":"invalid",' + raw[1:]
    if bad == "unreviewed":
        envelope = json.loads(raw)
        envelope["reviewer"] = envelope["witness"]
        raw = json.dumps(envelope).encode()
    if bad == "missing":
        del record.checks["scope-denial"]
        raw = sign(record)
    if bad == "reused":
        record.checks["scope-denial"] = record.checks["invocation"]
        raw = sign(record)
    with pytest.raises(ValueError):
        verify_observation(tmp_path, plan, case, raw)


def test_no_host_is_qualified_by_path_or_inventory():
    report = inspect_local(search_path="")
    assert set(report) == set(REQUIRED)
    assert all(row["status"] == "not-run" for row in report.values())
    assert report["codex"]["installed"] is None


def test_claude_requires_separate_shell_and_other_tool_observations():
    assert {"shell-denial", "non-shell-denial"} <= REQUIRED["claude-code"][1]


def test_complete_campaign_includes_licensed_deployment_and_current_readback(tmp_path):
    from alveo.quality.live import campaign_receipts

    # A single valid signature pair cannot qualify an incomplete campaign.
    plan, record, sign = signed(tmp_path, "codex")
    (tmp_path / "codex.json").write_bytes(sign(record))
    with pytest.raises((OSError, ValueError)):
        campaign_receipts(tmp_path, plan)


def test_local_runtime_journey_requires_compose_and_cannot_ignore_direct_failure():
    from alveo.quality.scenarios import JOURNEYS, complete_run

    assert "tests/integration/sidecar/test_compose.py" in JOURNEYS[9]
    ok = {"tests/live/sidecar/test_openbot.py": ("pass", "skip")}
    assert complete_run(ok, exit_status=0, partial=False, before="x", after="x")
    for result in ("fail", "not-run"):
        bad = {"tests/live/sidecar/test_openbot.py": ("pass", result)}
        assert not complete_run(bad, exit_status=0, partial=False, before="x", after="x")
    assert not complete_run(ok, exit_status=1, partial=False, before="x", after="x")
    assert not complete_run(ok, exit_status=0, partial=True, before="x", after="x")
    assert not complete_run(ok, exit_status=0, partial=False, before="x", after="y")


def test_full_campaign_rechecks_every_output(tmp_path):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from alveo.quality.live import campaign_receipts

    keys = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    for profile in REQUIRED:
        plan, record, sign = signed(tmp_path, profile, identities=keys)
        (tmp_path / f"{profile}.json").write_bytes(sign(record))
    assert campaign_receipts(tmp_path, plan).keys() == REQUIRED.keys()
    (tmp_path / "openbot-registration").write_bytes(b"changed")
    with pytest.raises(ValueError):
        campaign_receipts(tmp_path, plan)


@pytest.mark.parametrize("copy", [False, True])
def test_campaign_rejects_reused_outputs_across_profiles(tmp_path, copy):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from alveo.quality.live import campaign_receipts

    keys = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    for profile in ("codex", "speckit-codex", "work-codex"):
        _, other, sign_other = signed(tmp_path, profile, identities=keys)
        (tmp_path / f"{profile}.json").write_bytes(sign_other(other))
    plan, record, sign = signed(tmp_path, "skill-codex", identities=keys)
    envelope = tmp_path / "skill-codex.json"
    envelope.write_bytes(sign(record))
    assert len(campaign_receipts(tmp_path, plan, profile="core-codex")) == 4
    source = tmp_path / "codex-scope-denial"
    output = tmp_path / "skill-codex-scope-denial" if copy else source
    if copy:
        output.write_bytes(source.read_bytes())
    record.checks["scope-denial"] = record.checks["scope-denial"].model_copy(
        update={"path": output.name, "sha256": hashlib.sha256(output.read_bytes()).hexdigest()}
    )
    envelope.write_bytes(sign(record))
    with pytest.raises(ValueError, match="distinct"):
        campaign_receipts(tmp_path, plan, profile="core-codex")
    (tmp_path / "campaign.json").write_text(plan.model_dump_json())
    result = readiness(tmp_path, plan)
    assert result.exit_code == 1
    rows = json.loads(result.stdout)["observations"]
    assert rows["codex"]["evidence"] == rows["skill-codex"]["evidence"] == "reused"


@pytest.mark.parametrize("metadata", ["campaign.json", "skill-codex.json"])
def test_campaign_metadata_cannot_substitute_for_observed_output(tmp_path, metadata):
    plan, record, sign = signed(tmp_path)
    data = plan.model_dump_json().encode()
    (tmp_path / metadata).write_bytes(data)
    record.checks["artifact"] = record.checks["artifact"].model_copy(
        update={"path": metadata, "sha256": hashlib.sha256(data).hexdigest()}
    )
    with pytest.raises(ValueError):
        verify_observation(tmp_path, plan, "codex", sign(record))


@pytest.mark.parametrize("profile", ["core", "core-codex"])
@pytest.mark.parametrize(
    "claim",
    [
        {"status": "pass"},
        {"status": "not-run", "receipt": "d" * 64},
    ],
)
def test_scenario_verifier_rejects_live_claims_outside_selected_profile(profile, claim):
    from alveo.quality.profiles import live_profiles, verify_suite
    from alveo.quality.scenarios import JOURNEYS, summarize

    candidate = "a" * 64
    outcomes = {path: ("pass",) for files in JOURNEYS.values() for path in files}
    observations = inspect_local(search_path="")
    receipts = {name: hashlib.sha256(name.encode()).hexdigest() for name in live_profiles(profile)}
    for name, digest in receipts.items():
        observations[name].update(status="pass", receipt=digest)
    report = {
        "schema_version": 1,
        "candidate": candidate,
        "after": candidate,
        "profile": profile,
        "local_journeys_complete": True,
        "partial_collection": False,
        "excluded_tests": {},
        "pytest_exit": 0,
        "required_observations": sorted(receipts),
        "campaign_status": "verified" if receipts else "not-run",
        "observations": observations,
        "files": {path: {"pass": 1} for path in outcomes},
        "journeys": [
            summarize(index, outcomes, before=candidate, after=candidate).model_dump(mode="json")
            for index in JOURNEYS
        ],
    }
    verify_suite(json.dumps(report).encode(), profile, candidate, receipts)
    observations["claude-code"].update(claim)
    with pytest.raises(ValueError):
        verify_suite(json.dumps(report).encode(), profile, candidate, receipts)


def test_incomplete_campaign_reports_missing_and_invalid_without_disclosure(
    tmp_path, monkeypatch, capsys
):
    import os
    import subprocess
    import sys
    from pathlib import Path

    from alveo.quality.scenarios import candidate_digest

    root = Path(__file__).resolve().parents[2]
    monkeypatch.syspath_prepend(str(root / "scripts"))
    import verify_scenarios

    monkeypatch.chdir(root)
    plan, record, sign = signed(tmp_path)
    plan = plan.model_copy(update={"candidate": candidate_digest(root)})
    campaign = plan.model_dump_json().encode()
    (tmp_path / "campaign.json").write_bytes(campaign)
    (tmp_path / "codex.json").write_bytes(sign(record.model_copy(update={"campaign": plan.digest})))
    private = "private-observation-must-not-leak"
    (tmp_path / "openbot.json").write_text(json.dumps({private: "invalid"}))
    output = tmp_path / "report.json"
    environment = {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp_path),
        "ALVEO_LIVE_EVIDENCE": str(tmp_path.resolve()),
        "ALVEO_LIVE_CAMPAIGN_SHA256": hashlib.sha256(campaign).hexdigest(),
    }
    monkeypatch.setattr(os, "environ", environment)
    monkeypatch.setattr(pytest, "main", lambda *a, **kw: pytest.fail("Unexpected test run"))
    assert verify_scenarios.main([str(output)]) == 1
    report = json.loads(output.read_text())
    captured = capsys.readouterr()
    assert private not in output.read_text() + captured.out + captured.err
    assert report["profile"] == "full" and set(report["required_observations"]) == set(REQUIRED)
    assert report["pytest_exit"] is None and not report["local_journeys_complete"]
    assert report["campaign_status"] == "incomplete"
    checks = report["observations"]
    assert checks["openbot"]["status"] == "fail"
    assert checks["claude-code"]["status"] == "not-run"
    assert checks["codex"]["status"] == "not-run"
    assert checks["codex"]["evidence"] == "verified"
    assert all("receipt" not in check for check in checks.values())
    focused = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--tb=short",
            "tests/live/sidecar/test_openbot.py::test_signed_openbot_campaign",
        ],
        cwd=root,
        env=environment,
        timeout=30,
        capture_output=True,
        text=True,
    )
    assert focused.returncode == 1
    assert "Cannot verify the selected live observation" in focused.stdout
    assert private not in focused.stdout + focused.stderr


@pytest.fixture
def managed_set(tmp_path):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from alveo.quality.profiles import live_profiles

    keys = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    for case in sorted(live_profiles("core-codex")):
        plan, record, sign = signed(tmp_path, case, identities=keys)
        (tmp_path / f"{case}.json").write_bytes(sign(record))
    (tmp_path / "campaign.json").write_text(plan.model_dump_json())
    return plan


def readiness(directory, plan, *, profile="core-codex", candidate=None, pin=None):
    from typer.testing import CliRunner

    from alveo.cli import app

    result = CliRunner().invoke(
        app,
        [
            "audit",
            "readiness",
            "--json",
            "--profile",
            profile,
            "--candidate",
            candidate or plan.candidate,
            "--campaign",
            str(directory.resolve()),
            "--campaign-sha256",
            pin or hashlib.sha256(plan.model_dump_json().encode()).hexdigest(),
        ],
    )
    assert str(directory) not in result.output and plan.witness not in result.output
    assert "private-detail" not in result.output and "receipt" not in result.output
    return result


def test_readiness_only_qualifies_the_selected_evidence(tmp_path, managed_set):
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    result = readiness(tmp_path, managed_set)
    assert result.exit_code == 0, result.output
    report = json.loads(result.stdout)
    assert report["verified"] == 4 and report["evidence_status"] == "verified"
    assert report["expires_at"] == json.loads(before["codex.json"])["observation"]["expires_at"]
    assert report["release_authorized"] is False
    full = readiness(tmp_path, managed_set, profile="full")
    assert full.exit_code == 1
    assert json.loads(full.stdout)["observations"]["openbot"]["evidence"] == "absent"
    for kwargs in ({"pin": "0" * 64}, {"candidate": "0" * 64}):
        bad = readiness(tmp_path, managed_set, **kwargs)
        assert bad.exit_code == 1 and json.loads(bad.stdout)["verified"] == 0
    assert readiness(tmp_path, managed_set, profile="core").exit_code == 2
    assert before == {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    (tmp_path / "codex.json").write_text('{"private-detail":true}')
    bad = readiness(tmp_path, managed_set)
    assert bad.exit_code == 1 and json.loads(bad.stdout)["verified"] == 3


@pytest.mark.parametrize("target", ["codex-artifact", "campaign.json"])
def test_group_revalidates_earlier_files(tmp_path, managed_set, monkeypatch, target):
    from alveo.quality import live

    original = live.read_observation

    def changed(directory, plan, case):
        observation = original(directory, plan, case)
        if case == "work-codex":
            (tmp_path / target).write_text("private-detail")
        return observation

    monkeypatch.setattr(live, "read_observation", changed)
    if target == "codex-artifact":
        original_bytes = (tmp_path / target).read_bytes()
        with pytest.raises(ValueError):
            live.campaign_receipts(tmp_path, managed_set, profile="core-codex")
        (tmp_path / target).write_bytes(original_bytes)
    result = readiness(tmp_path, managed_set)
    assert result.exit_code == 1 and json.loads(result.stdout)["evidence_status"] != "verified"


def test_expiry_during_final_plan_read_blocks_readiness(tmp_path, managed_set, monkeypatch):
    from types import SimpleNamespace

    from alveo.quality import live

    clock = SimpleNamespace(time=live.time.time)
    monkeypatch.setattr(live, "time", clock)
    read = live.load_campaign
    reads = 0

    def advance(*args):
        nonlocal reads
        result = read(*args)
        reads += 1
        if reads == 2:
            clock.time = lambda: float("inf")
        return result

    monkeypatch.setattr(live, "load_campaign", advance)
    result = readiness(tmp_path, managed_set)
    assert result.exit_code == 1
    assert json.loads(result.stdout)["verified"] == 0
