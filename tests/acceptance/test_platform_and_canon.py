"""A checkout and the collection used to evaluate it must stay identifiable."""

import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.config import BootstrapManifest
from alveo.orchestration.runs import check_run, enqueue_run, plan_run
from alveo.providers.specs import read_speckit_capabilities
from alveo.quality.scenarios import JOURNEYS, candidate_digest, summarize
from alveo.storage import supports_fixed_wal


@pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
@pytest.mark.parametrize(("host", "prefix"), [("codex", "$"), ("claude", "/")])
def test_native_speckit_setup_and_parallel_feature_preflight(tmp_path, host, prefix):
    """Exercise installed scripts and ALVEO on their files. No agent authorization is implied."""
    specify = Path(__file__).resolve().parents[2] / ".specify/tooling/.venv/bin/specify"
    if not specify.is_file():
        pytest.skip("Requires the pinned Spec Kit tooling environment")
    root = tmp_path.resolve() / "two features"
    root.mkdir()
    features = ("specs/001-export", "specs/002-import")

    def invoke(feature, *argv):
        return subprocess.run(
            argv,
            cwd=root,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
            env={
                "HOME": str(tmp_path),
                "PATH": os.environ["PATH"],
                "SPECIFY_FEATURE_DIRECTORY": feature,
                "SPECIFY_FEATURE_NO_PERSIST": "1",
            },
        ).stdout

    assert invoke(features[0], specify, "--version").strip() == "specify 1.5.0"
    invoke(
        features[0],
        specify,
        "init",
        "--here",
        "--non-interactive",
        "--ignore-agent-tools",
        "--script",
        "sh",
        "--integration",
        host,
        *(["--integration-options=--skills"] if host == "codex" else []),
    )
    capabilities = read_speckit_capabilities(root)
    assert capabilities.selected_integration == host
    assert capabilities.execution == "unverified"
    stages = "constitution specify clarify plan checklist tasks analyze implement converge".split()
    assert {stage.invocation for stage in capabilities.stages} == {
        f"{prefix}speckit-{name}" for name in stages
    }
    assert all(stage.integrity == "matches-manifest" for stage in capabilities.stages)
    marker = root / ".specify/feature.json"
    prior = b'{"feature_directory":"specs/009-unrelated"}\r\n'
    unrelated = root / "specs/009-unrelated"
    unrelated.mkdir(parents=True)
    (unrelated / "spec.md").write_text("# Existing feature\n")
    marker.write_bytes(prior)
    overrides = root / ".specify/templates/overrides"
    overrides.mkdir(exist_ok=True)
    template = "- [ ] T001 [US1] Verify FEATURE\n"
    (overrides / "tasks-template.md").write_text(template)
    (root / ".specify/memory/constitution.md").write_text("# Keep data local\n")

    def prepare(feature):
        def script(name, *args):
            return json.loads(invoke(feature, f".specify/scripts/bash/{name}.sh", "--json", *args))

        number, name = Path(feature).name.split("-")
        created = script("create-new-feature", "--number", number, "--short-name", name, name)
        directory = root / feature
        assert Path(created["SPEC_FILE"]) == directory / "spec.md"
        plan = script("setup-plan")
        assert Path(plan["IMPL_PLAN"]) == directory / "plan.md"
        assert Path(plan["FEATURE_SPEC"]) == directory / "spec.md"
        tasks = script("setup-tasks")
        assert Path(tasks["FEATURE_DIR"]) == directory
        assert tasks["TASKS_TEMPLATE_CONTENT"] == template
        flags = ("--require-spec", "--require-tasks", "--include-tasks")
        with pytest.raises(subprocess.CalledProcessError) as missing:
            script("check-prerequisites", *flags)
        assert f"tasks.md not found in {directory}" in missing.value.stderr
        # The upstream setup returns a template. Supply the project's own task explicitly.
        (directory / "tasks.md").write_text(
            tasks["TASKS_TEMPLATE_CONTENT"].replace("FEATURE", name)
        )
        checked = script("check-prerequisites", *flags)
        assert Path(checked["FEATURE_DIR"]) == directory
        assert "tasks.md" in checked["AVAILABLE_DOCS"]

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(prepare, features))
    manifest = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "delivery", "kind": "software", "roots": ["."]}}
    )
    setup = compile_plan(manifest, root)
    assert setup.provider == "spec-kit"
    assert apply_plan(setup, str(setup.to_dict()["digest"]))
    journal = tmp_path / "journal"
    journal.mkdir(mode=0o700)
    runs = []
    for feature in features:
        run = plan_run(root, feature, "T001", journal)
        event = enqueue_run(root, feature, run.task_id, journal, run.digest)
        binding = event["feature_binding"]
        assert binding["provider_version"] == "1.5.0"
        assert binding["integration"] == host
        assert binding["feature"] == feature
        assert check_run(root, journal, run.digest)["freshness"] == "current"
        runs.append(run.digest)
    (root / features[0] / "spec.md").write_text("# Changed export scope\n")
    assert [check_run(root, journal, run)["freshness"] for run in runs] == ["stale", "current"]
    assert marker.read_bytes() == prior
    assert list(unrelated.iterdir()) == [unrelated / "spec.md"]
    assert (unrelated / "spec.md").read_text() == "# Existing feature\n"


def test_candidate_binds_dirty_code_tests_and_spec_inputs_and_refuses_links(tmp_path):
    root = Path(__file__).resolve().parents[2]
    original = candidate_digest(root)
    assert original == candidate_digest(root)
    from alveo.quality.scenarios import fingerprint

    paths = ("src/main.py", "specs/001/spec.md", "tests/test_main.py")
    for path in paths:
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text("first")
    before = fingerprint(tmp_path, paths)
    for path in paths:
        p = tmp_path / path
        p.write_text("changed")
        assert fingerprint(tmp_path, paths) != before
        p.write_text("first")
    (tmp_path / paths[0]).unlink()
    (tmp_path / paths[0]).symlink_to(tmp_path / paths[1])
    with pytest.raises((OSError, ValueError)):
        fingerprint(tmp_path, paths)


@pytest.mark.parametrize("index", [1, 2, 3, 4])
def test_partial_or_stale_preconditions_never_complete_a_journey(index):
    files = JOURNEYS[index]
    outcomes = {path: ("pass",) for path in files}
    digest = "c" * 64
    report = summarize(index, outcomes, before=digest, after=digest)
    assert report.local == "pass"
    assert summarize(index, outcomes, before=digest, after="b" * 64).local == "fail"
    assert summarize(index, {}, before=digest, after=digest).local == "not-run"
    outcomes[files[0]] = ()
    assert summarize(index, outcomes, before=digest, after=digest).local == "not-run"
    outcomes[files[0]] = ("pass", "skip")
    assert summarize(index, outcomes, before=digest, after=digest).local == "skip"
    outcomes[files[0]] = ("pass", "fail")
    assert summarize(index, outcomes, before=digest, after=digest).local == "fail"


def test_incomplete_or_repeated_cases_never_mask_a_failure():
    from alveo.quality.scenarios import Collection

    journal = Collection()
    first = "tests/integration/test_discovery.py::test_clean"
    second = "tests/integration/test_discovery.py::test_partial"
    journal.collect([first, second])
    journal.record(first, "setup", "passed")
    journal.record(first, "call", "passed")
    journal.record(first, "teardown", "passed")
    journal.record(second, "setup", "passed")
    assert journal.outcomes() == {"tests/integration/test_discovery.py": ("pass", "not-run")}
    journal.record(second, "call", "passed")
    journal.record(second, "teardown", "failed")
    assert journal.outcomes()["tests/integration/test_discovery.py"] == ("pass", "fail")
    with pytest.raises(ValueError):
        journal.record(second, "teardown", "passed")
    with pytest.raises(ValueError):
        journal.record("unknown", "call", "passed")
