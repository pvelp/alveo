"""Inspect fictional beta.1 upgrade receipts against frozen Core constraints."""

import hashlib
import json
import os
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest
import yaml

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
HOSTS = {
    "macos-15": ("Darwin", "arm64"),
    "ubuntu-24.04-arm": ("Linux", "aarch64"),
    "ubuntu-24.04": ("Linux", "x86_64"),
}
BETA = "c20853199bf4000fc0a2e08ff41745a17cb4ce68824e442264a0d67be295af78"
WHEEL = "alveo_cli-1.0.0-py3-none-any.whl"
SDIST = "alveo_cli-1.0.0.tar.gz"


def sha(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def inspector(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    import check_core_recovery

    return check_core_recovery


@pytest.fixture(scope="session")
def constraints():
    # Use the same frozen export as the real Core upgrade probe. No package resolution.
    return subprocess.check_output(
        [
            "uv",
            "export",
            "--offline",
            "--no-cache",
            "--frozen",
            "--no-dev",
            "--no-emit-project",
            "--no-hashes",
            "--no-header",
        ],
        cwd=SCRIPTS.parent,
        timeout=15,
    )


@pytest.fixture
def supplied(tmp_path, constraints):
    root = tmp_path.resolve()
    core = root / "core"
    core.mkdir()
    artifacts = {
        WHEEL: b"first",
        SDIST: b"second",
        "constraints.txt": constraints,
        "sbom.cdx.json": b"{}",
    }
    for k, data in artifacts.items():
        (core / k).write_bytes(data)
    manifest = "".join(f"{sha(v)}  {k}\n" for k, v in sorted(artifacts.items())).encode()
    (core / "SHA256SUMS").write_bytes(manifest)
    installed = dict(
        line.split("==")
        for line in constraints.decode().splitlines()
        if line and not line.startswith((" ", "colorama==", "#"))
    )
    for i, (host, (system, arch)) in enumerate(HOSTS.items()):
        install = root / ("installation-" + host)
        install.mkdir()
        entries = [
            dict(
                artifact=name,
                artifact_sha256=sha(artifacts[name]),
                profile="core",
                version="alveo 1.0.0",
                platform=dict(system=system, machine=arch),
                uv="uv 0.13.14",
                python={"version": "3.13.18"},
                sqlite=dict(version="3.54.1", concurrent_wal_version_check="pass"),
                scoped_commands="pass",
                workspace_portability="pass",
                definition_authoring="pass",
                standalone_ledger="pass",
                project_references="pass",
            )
            for name in (SDIST, WHEEL)
        ]
        (install / "installation.jsonl").write_text("".join(json.dumps(r) + "\n" for r in entries))
        folder = root / ("upgrade-" + host)
        folder.mkdir()
        timing = {k: dict(preview_ms=1.0, ready_ms=4.0 + i) for k in ("release", "checkout")}
        upgrade = dict(
            dependencies=installed,
            release=BETA,
            baseline="0.1.0b1",
            checkout_version="1.0.0",
            checkout=sha(artifacts[WHEEL]),
            restored=True,
            team_preserved=True,
            modes=dict(individual="resumed", company="resumed"),
            observations=[dict(existing=e, pair=0, **timing) for e in (False, True)],
            medians_ms=dict(empty=timing, existing=timing),
        )
        (folder / "upgrade.json").write_text(json.dumps(upgrade))
    return root, sha(manifest)


def test_matrix_matches_workflow_without_issuing_authority(inspector, supplied):
    doc = yaml.safe_load((SCRIPTS.parent / ".github/workflows/core-candidate.yml").read_text())
    assert set(doc["jobs"]["install"]["strategy"]["matrix"]["host"]) == set(HOSTS)
    steps = doc["jobs"]["install"]["steps"]
    assert any(step.get("with", {}).get("version") == inspector.WORKFLOW_UV for step in steps)
    assert any(
        f"VERIFY_PYTHON={inspector.WORKFLOW_PYTHON} " in step.get("run", "") for step in steps
    )
    assert (
        inspector.CONSTRAINTS
        in (SCRIPTS.parent / "tests/acceptance/benchmark_upgrade.py").read_text()
    )
    result = inspector.inspect(*supplied)
    assert set(result["checks"]) == set(HOSTS)
    assert result["scope"] == "offline-matrix" and result["manifest_sha256"] == supplied[1]
    assert result["provenance"] == "not-verified" and result["publication_authorized"] is False
    for host in HOSTS:
        check = result["checks"][host]
        assert check["upgrade_sha256"] == sha(
            (supplied[0] / ("upgrade-" + host) / "upgrade.json").read_bytes()
        )
        assert check["install_sha256"] == sha(
            (supplied[0] / ("installation-" + host) / "installation.jsonl").read_bytes()
        )
    assert str(supplied[0]) not in str(result)


@pytest.mark.parametrize(
    "file",
    [
        "upgrade-ubuntu-24.04/upgrade.json",
        "installation-ubuntu-24.04-arm/installation.jsonl",
        "core/SHA256SUMS",
        "core/constraints.txt",
        "core/" + SDIST,
        "core/" + WHEEL,
    ],
)
def test_substitution_incomplete_and_links_stop_review(inspector, supplied, file):
    root, pin = supplied
    path = root / file
    data = path.read_bytes()
    path.write_bytes(b"{}")
    with pytest.raises(ValueError):
        inspector.inspect(root, pin)
    path.unlink()
    with pytest.raises(ValueError):
        inspector.inspect(root, pin)
    foreign = root / "outside"
    foreign.write_bytes(data)
    path.symlink_to(foreign)
    with pytest.raises(ValueError):
        inspector.inspect(root, pin)
    path.unlink()
    os.link(foreign, path)
    with pytest.raises(ValueError):
        inspector.inspect(root, pin)


def test_one_partial_host_and_missing_other_receipts(inspector, supplied):
    root, pin = supplied
    (root / "upgrade-ubuntu-24.04" / "upgrade.json").unlink()
    result = inspector.inspect(root, pin, rehearsal="macos-15")
    assert result["scope"] == "single-host-rehearsal" and list(result["checks"]) == ["macos-15"]
    for kw in ({}, {"rehearsal": "unknown"}):
        with pytest.raises(ValueError):
            inspector.inspect(root, pin, **kw)
    with pytest.raises(ValueError):
        inspector.inspect(root, "0" * 64, rehearsal="macos-15")


@pytest.mark.parametrize(
    "revision",
    [
        {"release": "b" * 64},
        {"baseline": "0.1.0a4"},
        {"checkout_version": "0.1.0b1"},
        {"checkout": "c" * 64},
        {"restored": False},
        {"restored": 1},
        {"team_preserved": 1},
        {"team_preserved": False},
        {"modes": {"individual": "resumed"}},
        {"observations": []},
        {"medians_ms": {}},
        {"dependencies": {}},
        {"dependencies": {"demo-lib": "3.2"}},
        {"dependencies": {"Demo_lib": "3.1", "demo-lib": "3.1"}},
        {"untrusted": "never print this"},
    ],
)
def test_changed_recovery_result(inspector, supplied, revision):
    root, pin = supplied
    path = root / "upgrade-ubuntu-24.04/upgrade.json"
    old = json.loads(path.read_bytes())
    path.write_text(json.dumps({**old, **revision}))
    with pytest.raises(ValueError):
        inspector.inspect(root, pin)


@pytest.mark.parametrize(
    "field,value",
    [
        ("platform", {"system": "Darwin", "machine": "arm64"}),
        ("version", "alveo 1.0.0rc1"),
        ("python", {"version": "3.12.0"}),
        ("profile", "full"),
        ("scoped_commands", "failure"),
        ("standalone_ledger", "not-run"),
        ("artifact_sha256", "f" * 64),
        ("sqlite", {"version": "3.46.1", "concurrent_wal_version_check": "pass"}),
    ],
)
def test_installation_receipts_are_bound_to_matching_platform(inspector, supplied, field, value):
    root, pin = supplied
    path = root / "installation-ubuntu-24.04/installation.jsonl"
    rows = list(map(json.loads, path.read_bytes().splitlines()))
    rows[0][field] = value
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    with pytest.raises(ValueError):
        inspector.inspect(root, pin)


def test_detect_inconsistent_timing_replays_and_parse_errors(inspector, supplied):
    root, pin = supplied
    path = root / "upgrade-ubuntu-24.04/upgrade.json"
    other = root / "upgrade-macos-15/upgrade.json"
    data = json.loads(path.read_bytes())
    for change in (
        dict(pair=False),
        dict(existing=0),
        dict(existing=True),
        dict(checkout={}),
        dict(checkout=dict(preview_ms=0, ready_ms=1.0)),
    ):
        bad = deepcopy(data)
        bad["observations"][0].update(change)
        path.write_text(json.dumps(bad))
        with pytest.raises(ValueError):
            inspector.inspect(root, pin)
    for content in [
        other.read_bytes(),
        b'{"a":1,"a":2}',
        b'{"irrelevant":Infinity}',
        b"[]",
        b"\x00" * (1024 * 1024 + 1),
    ]:
        path.write_bytes(content)
        with pytest.raises(ValueError):
            inspector.inspect(root, pin)


def test_unsafe_cli_evidence_has_no_private_output(supplied):
    root, pin = supplied
    (root / "upgrade-macos-15/upgrade.json").write_text('{"private":"customer-name"}')
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS / "check_core_recovery.py"),
            str(root),
            "--manifest-sha256",
            pin,
        ],
        capture_output=True,
        timeout=10,
    )
    assert result.returncode and not result.stdout
    assert b"macos-15" in result.stderr
    assert b"customer-name" not in result.stderr and bytes(root) not in result.stderr


@pytest.mark.parametrize("change", ["dependency-alias", "number-format"])
def test_disguised_timing_replays_stop_review(inspector, supplied, change):
    root, pin = supplied
    raw = (root / "upgrade-macos-15/upgrade.json").read_text()
    if change == "dependency-alias":
        changed = raw.replace('"pydantic-core"', '"Pydantic_Core"')
    else:
        changed = raw.replace('"preview_ms": 1.0', '"preview_ms": 1')
    assert changed != raw
    (root / "upgrade-ubuntu-24.04/upgrade.json").write_text(changed)
    with pytest.raises(ValueError, match="ubuntu-24.04 recovery"):
        inspector.inspect(root, pin)


@pytest.mark.parametrize(
    "change",
    [
        {"python": {"version": "3.12.0"}},
        {"uv": "uv 0.1.0"},
        {"uv": "uv 0.13.140 (other)"},
        {"status": "failure"},
        {"python": {"version": "3.13.18", "status": "failed"}},
        {
            "sqlite": {
                "version": "3.54.1",
                "concurrent_wal_version_check": "pass",
                "status": "failed",
            }
        },
    ],
)
def test_matching_but_ineligible_installs_stop_matrix(inspector, supplied, change):
    root, pin = supplied
    path = root / "installation-ubuntu-24.04/installation.jsonl"
    rows = (json.loads(row) for row in path.read_bytes().splitlines())
    path.write_text("".join(json.dumps({**row, **change}) + "\n" for row in rows))
    with pytest.raises(ValueError, match="ubuntu-24.04 installation"):
        inspector.inspect(root, pin)


def test_matching_non_ci_versions_can_rehearse(inspector, supplied):
    root, pin = supplied
    path = root / "installation-macos-15/installation.jsonl"
    path.write_text(
        path.read_text().replace("3.13.18", "3.13.8").replace("uv 0.13.14", "uv 0.11.7 (local)")
    )
    assert inspector.inspect(root, pin, rehearsal="macos-15")["scope"] == "single-host-rehearsal"
    with pytest.raises(ValueError, match="macos-15 installation"):
        inspector.inspect(root, pin)


def test_regenerated_constraints_rejected_even_with_matching_inventory(inspector, supplied):
    root, _pin = supplied
    core = root / "core"
    constraints = core / "constraints.txt"
    constraints.write_bytes(constraints.read_bytes() + b"# changed\n")
    data = "".join(
        f"{sha(path.read_bytes())}  {path.name}\n"
        for path in sorted(core.iterdir())
        if path.name != "SHA256SUMS"
    ).encode()
    (core / "SHA256SUMS").write_bytes(data)
    with pytest.raises(ValueError, match="Core inventory"):
        inspector.inspect(root, sha(data))


def test_correct_dependency_set_with_one_different_version_stops_review(inspector, supplied):
    root, pin = supplied
    path = root / "upgrade-ubuntu-24.04/upgrade.json"
    row = json.loads(path.read_bytes())
    assert "pydantic-core" in row["dependencies"]
    row["dependencies"]["pydantic-core"] = "0.1.0"
    path.write_text(json.dumps(row))
    with pytest.raises(ValueError, match="ubuntu-24.04 recovery"):
        inspector.inspect(root, pin)
