"""AWS Labs AI-DLC 2.12.0 interface contracts and explicit offline binary probe."""

import hashlib
import json
import os
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.config import BootstrapManifest
from alveo.storage import LocalEventStore, supports_fixed_wal

FIXTURES = Path(__file__).parents[1] / "fixtures/aidlc"
INTENT = "019a5fb0-bf12-7730-90cb-500b1369bd41"
OUTPUT = "aidlc/spaces/default/intents/261212-widget/ideation/intent-capture/intent-statement.md"
VERSION = b"aidlc 2.12.0 (runtime 2.12.0)\n"
PLUGIN = b'{"valid":true,"errors":[],"warnings":[]}'
requires_store = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


@pytest.fixture
def adapter():
    from alveo.providers.workflows import aidlc

    return aidlc


@pytest.fixture
def pins(adapter):
    return adapter.Release(
        "5f281d11ca4e008bbecc43de65fd8ec72f28e025d09a55a86a4367e567f8554f",
        "8d860e5e4bc367d13590442e9a615a2e42016a21eff68d25e5f759c5e34ff2cc",
    )


def test_qualification_requires_both_reviewed_digests_and_exact_runtime(adapter, pins):
    assert adapter.qualify(pins, pins, 0, VERSION).release == pins
    for observed, code, version in (
        (replace(pins, binary="c" * 64), 0, VERSION),
        (replace(pins, distribution="c" * 64), 0, VERSION),
        (pins, 0, VERSION.replace(b"runtime 2.12.0", b"runtime 2.11.0")),
        (pins, 1, VERSION),
    ):
        with pytest.raises(ValueError):
            adapter.qualify(pins, observed, code, version)


@pytest.mark.parametrize(
    ("code", "result", "note", "status"),
    [
        (0, "passed", None, "success"),
        (0, "failed", None, "failure"),
        (0, "budget-override", None, "skipped"),
        (0, "could-not-run", "bad-output", "not-run"),
        (0, "passed", "tool-unavailable", "not-run"),
        (0, "passed", "", "blocked"),
        (0, "unknown", None, "blocked"),
        (1, "passed", None, "blocked"),
    ],
)
def test_sensor_checks_exact_verdict_and_staged_bytes(
    tmp_path, adapter, pins, code, result, note, status
):
    profile = adapter.qualify(pins, pins, 0, VERSION)
    artifact = tmp_path / OUTPUT
    artifact.parent.mkdir(parents=True)
    artifact.write_bytes(b"Reviewed")
    request = adapter.Sensor(
        "f00255f3",
        "required-sections",
        "intent-capture",
        OUTPUT,
        hashlib.sha256(b"Reviewed").hexdigest(),
    )
    verdict = dict(
        fire_id="f00255f3",
        sensor_id="required-sections",
        stage="intent-capture",
        output_path=OUTPUT,
        result=result,
        detail_path=".aidlc-engine/sensors/required-sections-f00255f3.md"
        if result == "failed"
        else None,
    )
    if note is not None:
        verdict["note"] = note
    raw = json.dumps(verdict).encode()
    report = adapter.sensor_evidence(profile, tmp_path, request, code, raw)
    assert report.status == status and report.upstream == result
    assert not report.approves_gate
    if status == "success":
        for bad in (
            raw.replace(b"f00255f3", b"12345678"),
            raw.replace(b"intent-capture", b"bad"),
            raw.replace(b"required-sections", b"other"),
            raw.replace(b"widget", b"other"),
            raw[:-1] + b', "result":"passed"}',
            b"{}",
            raw + b"\n{}",
            b"null",
        ):
            assert adapter.sensor_evidence(profile, tmp_path, request, 0, bad).status == "blocked"
        artifact.write_bytes(b"changed")
        assert adapter.sensor_evidence(profile, tmp_path, request, 0, raw).status == "blocked"


def test_plugin_validator_checks_invalid_and_contradictory_findings(adapter, pins):
    profile = adapter.qualify(pins, pins, 0, VERSION)
    error = {"file": "plugin.json", "rule": "manifest-name", "message": "bad", "fix": "rename"}
    invalid = json.dumps(dict(valid=False, errors=[error], warnings=[])).encode()
    assert adapter.plugin_evidence(profile, "c" * 64, 1, invalid).status == "failure"
    assert adapter.plugin_evidence(profile, "c" * 64, 0, PLUGIN).status == "success"
    for bad in (invalid.replace(b"false", b"true"), b'{"valid":true}', b"oops"):
        assert adapter.plugin_evidence(profile, "c" * 64, 0, bad).status == "blocked"


def project(tmp_path, *, provider="none"):
    root = tmp_path.resolve() / "native"
    root.mkdir()
    manifest = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "widget", "kind": "software", "roots": ["."]},
            "specification": {"provider": provider, "required": provider != "none"},
        }
    )
    plan = compile_plan(manifest, root)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    base = root / "aidlc/spaces/default/intents"
    record = base / "261212-widget"
    record.mkdir(parents=True)
    (base / "intents.json").write_text(
        json.dumps(
            [
                dict(
                    uuid=INTENT,
                    slug="widget",
                    dirName=record.name,
                    scope="feature",
                    status="in-flight",
                )
            ]
        )
    )
    (base / "active-intent").write_text(record.name)
    (record / "aidlc-state.md").write_bytes((FIXTURES / "state-construction.md").read_bytes())
    directory = tmp_path.resolve() / "journal"
    directory.mkdir(mode=0o700)
    return root, LocalEventStore(directory), record


class FixtureHost:
    """An isolated harness fixture, separate from the opt-in binary qualification."""

    def __init__(self, record, pins):
        self.record = record
        self.pins = pins

    def authorize(self, request):
        return request.profile.release == self.pins and request.intent == INTENT

    def invoke(self, request):
        assert request.command == "/aidlc"
        state = self.record / "aidlc-state.md"
        data = state.read_bytes()
        if b"second attempt" in data:
            raise OSError("lost response")
        state.write_bytes(data + b"\nsecond attempt\n")
        return hashlib.sha256(state.read_bytes()).hexdigest()


@requires_store
def test_native_scope_resumes_only_from_observed_checkpoint_and_holds_unknown_outcome(
    tmp_path, adapter, pins
):
    root, store, record = project(tmp_path)
    host = FixtureHost(record, pins)
    profile = adapter.qualify(pins, pins, 0, VERSION)
    request = adapter.preview_native(root, store, profile, "default", INTENT, "delivery")
    with pytest.raises(ValueError):
        adapter.resume_native(store, host, request, approval="no")
    first = adapter.resume_native(store, host, request, approval=request.digest)
    assert first != request.state_sha256
    reopened = LocalEventStore(store.location[0], create=False)
    next_step = adapter.preview_native(root, reopened, profile, "default", INTENT, "delivery")
    assert next_step.state_sha256 == first
    with pytest.raises(ValueError):
        adapter.preview_native(root, reopened, profile, "default", INTENT, "other")
    with pytest.raises(ValueError):
        adapter.resume_native(reopened, host, request, approval=request.digest)
    with pytest.raises(OSError, match="lost response"):
        adapter.resume_native(reopened, host, next_step, approval=next_step.digest)
    with pytest.raises(ValueError, match="reconciliation"):
        adapter.resume_native(reopened, host, next_step, approval=next_step.digest)


@requires_store
def test_no_native_owner_for_speckit_or_changed_active_intent(tmp_path, adapter, pins):
    profile = adapter.qualify(pins, pins, 0, VERSION)
    root, store, _ = project(tmp_path, provider="spec-kit")
    with pytest.raises(ValueError):
        adapter.preview_native(root, store, profile, "default", INTENT, "delivery")
    standalone = tmp_path / "separate"
    standalone.mkdir()
    root, store, record = project(standalone)
    request = adapter.preview_native(root, store, profile, "default", INTENT, "delivery")
    (record.parent / "active-intent").write_text("261212-other")
    with pytest.raises(ValueError):
        adapter.resume_native(store, FixtureHost(record, pins), request, approval=request.digest)


def test_real_approved_local_cli(tmp_path, adapter):
    binary = os.environ.get("ALVEO_TEST_AIDLC_BINARY")
    if not binary:
        pytest.skip("No explicitly approved local AI-DLC 2.12.0 CLI")
    path = Path(binary)
    archive = Path(os.environ["ALVEO_TEST_AIDLC_RUNTIME"])
    assert path.is_absolute() and archive.is_absolute()
    measured = adapter.Release(
        hashlib.sha256(path.read_bytes()).hexdigest(),
        hashlib.sha256(archive.read_bytes()).hexdigest(),
    )
    expected = adapter.Profile(measured)
    inventory = (path.parent / "runtime-integrity.json").read_bytes()
    assert hashlib.sha256(inventory).hexdigest() == (
        "3c34ba701812611546ce9a97d2870da3dba6111eeec65626d7a278e001c2c5c6"
    )
    for row in json.loads(inventory)["files"]:
        content = (path.parent / "runtime" / row["path"]).read_bytes()
        assert "sha256:" + hashlib.sha256(content).hexdigest() == row["sha256"]
    root = tmp_path.resolve()
    environment = {"HOME": str(root), "PATH": "/usr/bin:/bin", "TMPDIR": str(root)}

    def run(*args):
        return subprocess.run(
            [path, *args],
            cwd=root,
            env=environment,
            timeout=15,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            check=False,
        )

    result = run("version")
    profile = adapter.qualify(expected.release, measured, result.returncode, result.stdout)
    plugin = root / "contract-check"
    manifest = plugin / ".aidlc-plugin/plugin.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(
        json.dumps({"name": plugin.name, "version": "1.0.0", "aidlc": {"contributes": {}}})
    )
    for outcome in ("success", "failure"):
        if outcome == "failure":
            manifest.write_text("{}")
        digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
        result = run("plugin", "validate", str(plugin), "--json")
        report = adapter.plugin_evidence(profile, digest, result.returncode, result.stdout)
        assert report.status == outcome, result.stderr
        assert hashlib.sha256(manifest.read_bytes()).hexdigest() == digest


@requires_store
def test_native_rejects_mismatched_pin_and_incomplete_stage_map(tmp_path, adapter, pins):
    root, store, record = project(tmp_path)
    profile = adapter.qualify(pins, pins, 0, VERSION)
    (root / ".aidlc-version").write_text("2.11.0\n")
    with pytest.raises(ValueError):
        adapter.preview_native(root, store, profile, "default", INTENT, "delivery")
    (root / ".aidlc-version").write_text("2.12.0\n")
    state = record / "aidlc-state.md"
    state.write_text(state.read_text().replace("- [x] state-init — EXECUTE", ""))
    with pytest.raises(ValueError):
        adapter.preview_native(root, store, profile, "default", INTENT, "delivery")


@requires_store
def test_native_completion_is_terminal_and_cannot_restart(tmp_path, adapter, pins):
    root, store, record = project(tmp_path)
    profile = adapter.qualify(pins, pins, 0, VERSION)

    class CompletionHost(FixtureHost):
        def invoke(self, request):
            state = (FIXTURES / "state-completed.md").read_bytes()
            (record / "aidlc-state.md").write_bytes(state)
            registry = record.parent / "intents.json"
            registry.write_text(registry.read_text().replace("in-flight", "complete"))
            return hashlib.sha256(state).hexdigest()

    request = adapter.preview_native(root, store, profile, "default", INTENT, "delivery")
    result = adapter.resume_native(
        store, CompletionHost(record, pins), request, approval=request.digest
    )
    assert result == hashlib.sha256((record / "aidlc-state.md").read_bytes()).hexdigest()
    with pytest.raises(ValueError):
        adapter.preview_native(root, store, profile, "default", INTENT, "delivery")


@requires_store
def test_new_provider_after_approval_blocks_resume(tmp_path, adapter, pins):
    root, store, record = project(tmp_path)
    profile = adapter.qualify(pins, pins, 0, VERSION)
    request = adapter.preview_native(root, store, profile, "default", INTENT, "delivery")
    source = root / ".specify/memory/constitution.md"
    source.parent.mkdir(parents=True)
    source.write_text("New canonical owner")
    with pytest.raises(ValueError):
        adapter.resume_native(store, FixtureHost(record, pins), request, approval=request.digest)
    assert (record / "aidlc-state.md").read_bytes() == (
        FIXTURES / "state-construction.md"
    ).read_bytes()
