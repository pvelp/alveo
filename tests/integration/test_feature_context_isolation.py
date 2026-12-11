import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.cli import app
from alveo.config import BootstrapManifest
from alveo.orchestration.runs import check_run, enqueue_run, plan_run
from alveo.storage import EventInput, LocalEventStore, supports_fixed_wal


def git(root: Path, *args: str) -> str:
    result = subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "-c",
            "core.hooksPath=/dev/null",
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=test@example.com",
            *args,
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def fixture(root: Path, feature: str, *, git_root: bool = True) -> Path:
    directory = root / feature
    directory.mkdir(parents=True)
    for name in ("spec.md", "plan.md", "tasks.md"):
        data = "- [ ] T001 Verify canonical scope\n" if name == "tasks.md" else f"# {root.name}\n"
        (directory / name).write_text(data)
    constitution = root / ".specify/memory/constitution.md"
    constitution.parent.mkdir(parents=True)
    constitution.write_text("# Rules\n")
    (root / ".specify/integration.json").write_text('{"version":"1.5.0","integration":"codex"}')
    if git_root:
        git(root, "init", "-q", "--template=")
        git(root, "add", ".")
        git(root, "commit", "-qm", "Initial")
    setup = compile_plan(
        BootstrapManifest.model_validate(
            {
                "schema_version": 1,
                "project": {"id": "scope-demo", "kind": "software", "roots": ["."]},
            }
        ),
        root,
    )
    assert apply_plan(setup, str(setup.to_dict()["digest"]))
    return directory


@pytest.mark.skipif(not supports_fixed_wal(), reason="SQLite runtime needs the concurrent WAL fix")
def test_parallel_plans_pin_working_copies_and_each_canonical_preimage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = tmp_path / "state"
    store.mkdir(mode=0o700)
    checkouts = [(tmp_path / "one", "requirements/custom one"), (tmp_path / "two", "different/two")]
    for root, feature in checkouts:
        fixture(root, feature)
        (root / ".specify/feature.json").write_text('{"feature_directory":"other/path"}')
    monkeypatch.setenv("SPECIFY_FEATURE_DIRECTORY", "ambient/other")

    def enqueue(item: tuple[Path, str]) -> tuple[str, dict]:
        root, feature = item
        preview = plan_run(root, feature, "T001", store)
        event = enqueue_run(root, feature, "T001", store, preview.digest)
        return preview.digest, event

    with ThreadPoolExecutor(2) as pool:
        left, right = tuple(pool.map(enqueue, checkouts))
    for (root, feature), (run_id, event) in zip(checkouts, (left, right), strict=True):
        binding = event["feature_binding"]
        assert binding["cwd"] == str(root)
        assert binding["base_revision"] == git(root, "rev-parse", "HEAD")
        assert binding["feature"] == feature
        assert (binding["provider_version"], binding["integration"]) == ("1.5.0", "codex")
        assert check_run(root, store, run_id)["freshness"] == "current"
        assert json.loads((root / ".specify/feature.json").read_text()) == {
            "feature_directory": "other/path"
        }
    assert (
        left[1]["feature_binding"]["canonical_sha256"]
        != right[1]["feature_binding"]["canonical_sha256"]
    )
    left_root, left_feature = checkouts[0]
    (left_root / left_feature / "spec.md").write_text("# Mid-run edit\n")
    assert check_run(left_root, store, left[0])["freshness"] == "stale"
    assert check_run(checkouts[1][0], store, right[0])["freshness"] == "current"


@pytest.mark.skipif(not supports_fixed_wal(), reason="SQLite runtime needs the concurrent WAL fix")
def test_git_revision_and_provider_metadata_changes_invalidate_cli_plan(tmp_path: Path) -> None:
    root = tmp_path / "work"
    feature = "specs/001-work"
    fixture(root, feature)
    store = tmp_path / "state"
    store.mkdir(mode=0o700)
    runner = CliRunner()
    args = ["--root", str(root), "--store", str(store), "--json"]
    preview_args = [*args, "--feature", feature, "--task", "T001"]
    result = runner.invoke(app, ["run", "plan", *preview_args])
    assert result.exit_code == 0, result.output
    first = json.loads(result.stdout)
    assert first["feature_binding"]["revision_state"] == "git"
    assert (
        runner.invoke(
            app, ["run", "enqueue", *preview_args, "--approve-plan", first["digest"]]
        ).exit_code
        == 0
    )
    git(root, "commit", "--allow-empty", "-qm", "Move HEAD only")
    stale = runner.invoke(app, ["run", "check", first["digest"], *args])
    assert stale.exit_code == 2 and json.loads(stale.stdout)["freshness"] == "stale"
    revised = plan_run(root, feature, "T001", store)
    assert enqueue_run(root, feature, "T001", store, revised.digest)["state"] == "planned"
    (root / ".specify/integration.json").write_text('{"version":"1.5.0","integration":"claude"}')
    assert check_run(root, store, revised.digest)["freshness"] == "stale"


def test_unversioned_workspace_reports_no_assumed_git_revision(tmp_path: Path) -> None:
    feature = "specs/001-work"
    root = tmp_path / "source"
    fixture(root, feature, git_root=False)
    store = tmp_path / "state"
    store.mkdir(mode=0o700)
    binding = plan_run(root, feature, "T001", store).to_dict()["feature_binding"]
    assert binding["revision_state"] == "unversioned" and binding["base_revision"] is None


@pytest.mark.skipif(not supports_fixed_wal(), reason="SQLite runtime needs the concurrent WAL fix")
def test_registration_generation_is_bound_and_pre_binding_history_requires_review(
    tmp_path: Path,
) -> None:
    root = tmp_path / "work"
    feature = "specs/001-work"
    fixture(root, feature, git_root=False)
    store = tmp_path / "state"
    store.mkdir(mode=0o700)
    plan = plan_run(root, feature, "T001", store)
    payload = plan.payload()
    payload.pop("feature_binding")
    legacy_id = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    ).hexdigest()
    LocalEventStore(store).append(
        plan.project.scope,
        EventInput(
            event_id=legacy_id,
            actor_id="local-cli",
            kind="run.planned",
            correlation_id=legacy_id,
            payload=payload,
        ),
    )
    assert check_run(root, store, legacy_id)["freshness"] == "requires-review"
    enqueue_run(root, feature, "T001", store, plan.digest)
    registration = root / ".alveo/project.json"
    original = registration.read_bytes()
    replacement = registration.with_name("replacement.json")
    replacement.touch(mode=0o600)
    replacement.write_bytes(original)
    replacement.replace(registration)
    assert registration.read_bytes() == original
    assert check_run(root, store, plan.digest)["freshness"] == "stale"
