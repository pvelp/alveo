import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.bootstrap.project import (
    BootstrapError,
    apply_plan,
    compile_plan,
    registration_status,
)
from alveo.cli import app
from alveo.config import BootstrapManifest


def manifest() -> BootstrapManifest:
    return BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "fixture", "kind": "software", "roots": ["."]}}
    )


def attach(root: Path) -> Path:
    plan = compile_plan(manifest(), root)
    assert apply_plan(plan, str(plan.to_dict()["digest"]))
    return root / ".alveo/project.json"


def test_attach_reapply_and_detach_preserve_a_dirty_custom_checkout(tmp_path: Path) -> None:
    repo = tmp_path / "checkout"
    repo.mkdir()
    git = ["git", "-C", str(repo), "-c", "core.hooksPath=/dev/null"]
    subprocess.run([*git, "init", "-q", "--template="], check=True)
    tracked = repo / "code.py"
    tracked.write_bytes(b"answer = 1\n")
    subprocess.run([*git, "add", "code.py"], check=True)
    subprocess.run(
        [
            *git,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.com",
            "commit",
            "-qm",
            "Base",
        ],
        check=True,
    )
    tracked.write_bytes(b"answer = 2\r\n")
    feature = "requirements/custom"
    originals = {
        "code.py": tracked.read_bytes(),
        ".specify/memory/constitution.md": b"# Custom constitution\r\n",
        ".specify/feature.json": json.dumps({"feature_directory": feature}).encode(),
        ".specify/templates/spec-template.md": b"# Custom template\n",
        ".specify/extensions/custom/extension.yml": b"version: 1.0.0\n",
        ".git/hooks/pre-commit": b"# Existing user hook\n",
        "AGENTS.md": b"# User instructions\r\n",
        f"{feature}/spec.md": b"# Canonical specification\r\n",
        ".alveo/user-note.md": b"# A user file\n",
    }
    for relative, content in originals.items():
        target = repo / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    head = subprocess.check_output([*git, "rev-parse", "HEAD"])
    registered = attach(repo)
    content = registered.read_bytes()
    repeated = compile_plan(manifest(), repo)
    assert not apply_plan(repeated, "")
    cli = CliRunner()
    command = ["detach", "--root", str(repo)]
    result = cli.invoke(app, [*command, "--dry-run"])
    assert result.exit_code == 0, result.output
    preview = json.loads(result.stdout)
    assert cli.invoke(app, [*command, "--dry-run"]).stdout == result.stdout
    (change,) = preview["changes"]
    assert change["source"] == ".alveo/project.json"
    archived = repo / change["destination"]
    assert not archived.exists() and registered.read_bytes() == content
    denied = cli.invoke(app, [*command, "--approve-plan", "0" * 64])
    assert denied.exit_code == 2 and registered.exists()
    result = cli.invoke(app, [*command, "--approve-plan", preview["digest"]])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["status"] == "detached"
    assert not registered.exists() and archived.read_bytes() == content
    assert {name: (repo / name).read_bytes() for name in originals} == originals
    assert subprocess.check_output([*git, "rev-parse", "HEAD"]) == head
    assert json.loads(cli.invoke(app, [*command, "--dry-run"]).stdout)["changes"] == []
    assert attach(repo).exists()
    assert archived.read_bytes() == content


def test_detach_refuses_replaced_registration_and_preserves_a_occupied_backup(
    tmp_path: Path,
) -> None:
    from alveo.bootstrap.ownership import apply_detach, compile_detach

    registered = attach(tmp_path)
    plan = compile_detach(tmp_path)
    replacement = registered.with_name("replacement")
    replacement.write_bytes(registered.read_bytes())
    replacement.chmod(0o600)
    os.replace(replacement, registered)
    with pytest.raises(BootstrapError, match="changed"):
        apply_detach(plan, str(plan.to_dict()["digest"]))
    retry = compile_detach(tmp_path)
    backup = tmp_path / retry.to_dict()["changes"][0]["destination"]
    backup.write_bytes(b"user backup")
    with pytest.raises(BootstrapError, match="already exists"):
        apply_detach(retry, str(retry.to_dict()["digest"]))
    assert registered.exists()
    assert backup.read_bytes() == b"user backup"


def test_detach_refuses_an_edited_registration_and_replays_an_applied_plan(tmp_path: Path) -> None:
    from alveo.bootstrap.ownership import apply_detach, compile_detach

    registered = attach(tmp_path)
    original = registered.read_bytes()
    registered.write_bytes(b"\n" + original)
    with pytest.raises(BootstrapError, match="modified"):
        compile_detach(tmp_path)
    assert registered.read_bytes() == b"\n" + original
    registered.write_bytes(original)
    plan = compile_detach(tmp_path)
    digest = str(plan.to_dict()["digest"])
    with ThreadPoolExecutor(max_workers=2) as pool:
        calls = [pool.submit(apply_detach, plan, digest) for _ in range(2)]
        assert sorted(call.result() for call in calls) == [False, True]
    assert not registered.exists()


def test_detach_invalidates_an_earlier_setup_approval(tmp_path: Path) -> None:
    from alveo.bootstrap.ownership import apply_detach, compile_detach

    setup = compile_plan(manifest(), tmp_path)
    setup_digest = str(setup.to_dict()["digest"])
    assert apply_plan(setup, setup_digest)
    before = registration_status(tmp_path)
    detach = compile_detach(tmp_path)
    assert apply_detach(detach, str(detach.to_dict()["digest"]))
    with pytest.raises(BootstrapError, match="changed"):
        apply_plan(setup, setup_digest)
    assert registration_status(tmp_path)["status"] == "unregistered"
    attach(tmp_path)
    after = registration_status(tmp_path)
    assert before["registration_sha256"] == after["registration_sha256"]
    assert before["registration_instance"] != after["registration_instance"]


def test_owner_scope_refuses_registration_writable_by_others_or_linked(tmp_path: Path) -> None:
    registered = attach(tmp_path)
    registered.chmod(0o660)
    with pytest.raises(BootstrapError, match="managed project file"):
        registration_status(tmp_path)
    registered.chmod(0o600)
    os.link(registered, tmp_path / "registration-copy")
    with pytest.raises(BootstrapError, match="managed project file"):
        registration_status(tmp_path)
