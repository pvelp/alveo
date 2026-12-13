"""One registered Spec Kit feature reaches a retained private Evolution observation."""

from pathlib import Path

import pytest

from alveo.providers.specs.aidlc_bridge import bind_speckit_lifecycle
from alveo.quality.scenarios import evolution_witness, upstream_assets


def test_delivery_retains_one_owner_and_rejects_stale_evidence(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "integration"))
    from test_evolution_capture import prepare, provision

    journal, grant = prepare(tmp_path, "native")
    pin = provision(journal, grant)
    feature = grant["feature"]
    initial = bind_speckit_lifecycle(tmp_path, feature, "T001")
    paths = [tmp_path / feature / file for file in ("spec.md", "plan.md", "tasks.md")]
    before = {p: p.read_bytes() for p in paths}
    reviewed = journal.preview(pin)
    with pytest.raises(ValueError):
        evolution_witness(journal, pin, reviewed.digest, initial)
    journal.feed.capture(grant["accepted_event"])
    journal.capture(pin, approve=reviewed.digest)
    result = evolution_witness(journal, pin, reviewed.digest, initial)
    assert result["source"] == grant["accepted_sha256"]
    assert result["upstream"] == grant["commit"]
    assert result["binding"] == initial.digest
    assert result["capture"] == reviewed.digest
    assert all(list(tmp_path.rglob(p.name)) == [p] and p.read_bytes() == before[p] for p in paths)
    paths[0].write_text("Different requirements")
    with pytest.raises(ValueError):
        evolution_witness(journal, pin, reviewed.digest, initial)


def test_native_stage_bytes_must_match_catalog(tmp_path):
    with pytest.raises(ValueError):
        upstream_assets(tmp_path)


def test_new_binding_cannot_mask_a_stale_accepted_package(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "integration"))
    from test_evolution_capture import prepare, provision

    journal, grant = prepare(tmp_path, "native")
    pin = provision(journal, grant)
    reviewed = journal.preview(pin)
    journal.feed.capture(grant["accepted_event"])
    journal.capture(pin, approve=reviewed.digest)
    (tmp_path / "criteria.md").write_text("New acceptance criteria")
    current = bind_speckit_lifecycle(tmp_path, grant["feature"], "T001")
    with pytest.raises(ValueError):
        evolution_witness(journal, pin, reviewed.digest, current)


def test_wrong_depth_does_not_inherit_the_accepted_capture(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "integration"))
    from test_evolution_capture import prepare, provision

    journal, grant = prepare(tmp_path, "native")
    pin = provision(journal, grant)
    reviewed = journal.preview(pin)
    journal.feed.capture(grant["accepted_event"])
    journal.capture(pin, approve=reviewed.digest)
    changed = bind_speckit_lifecycle(tmp_path, grant["feature"], "T001", depth="mission")
    with pytest.raises(ValueError):
        evolution_witness(journal, pin, reviewed.digest, changed)


def test_real_sensor_zero_exit_is_not_acceptance(tmp_path):
    import hashlib
    import os
    import subprocess

    from alveo.providers.workflows.aidlc import Profile, Release, Sensor, sensor_evidence

    binary = os.environ.get("ALVEO_TEST_AIDLC_BINARY")
    if not binary:
        pytest.skip("Approved native Sensor environment not provisioned.")
    archive = Path(os.environ["ALVEO_TEST_AIDLC_RUNTIME"])
    executable = Path(binary)
    assert executable.is_absolute() and archive.is_absolute()
    profile = Profile(
        Release(
            hashlib.sha256(executable.read_bytes()).hexdigest(),
            hashlib.sha256(archive.read_bytes()).hexdigest(),
        )
    )
    root = tmp_path.resolve() / "project"
    templates = root / "templates"
    templates.mkdir(parents=True)
    (templates / "intent-statement.md").write_text("## Verification\n")
    output = (
        "aidlc/spaces/default/intents/261212-widget/ideation/intent-capture/intent-statement.md"
    )
    artifact = root / output
    artifact.parent.mkdir(parents=True)
    for identifier, content, expected in (
        ("0123abcd", "# Incomplete\n", "failure"),
        ("0123abce", "## Verification\n", "success"),
    ):
        artifact.write_text(content)
        request = Sensor(
            identifier,
            "required-sections",
            "intent-capture",
            output,
            hashlib.sha256(artifact.read_bytes()).hexdigest(),
        )
        process = subprocess.run(
            [binary, *request.argv],
            capture_output=True,
            timeout=15,
            stdin=subprocess.DEVNULL,
            cwd=root,
            env={
                "HOME": str(tmp_path.resolve()),
                "PATH": "/usr/bin:/bin",
                "TMPDIR": str(tmp_path.resolve()),
                "AIDLC_TEMPLATES_DIR": str(templates),
            },
        )
        assert process.returncode == 0
        observed = sensor_evidence(profile, root, request, process.returncode, process.stdout)
        assert observed.status == expected and not observed.approves_gate
