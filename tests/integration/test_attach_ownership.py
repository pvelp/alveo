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


def test_adoption_scopes_review_binds_canonical_bytes_and_preserves_old_registrations(
    tmp_path: Path,
) -> None:
    import hashlib

    from alveo.bootstrap.ownership import compile_detach

    constitution = tmp_path / ".specify/memory/constitution.md"
    constitution.parent.mkdir(parents=True)
    constitution.write_bytes(b"  \r\n")
    (tmp_path / "AGENTS.md").write_bytes(b"private instructions")
    (tmp_path / "CLAUDE.md").write_bytes(b"private instructions")
    (tmp_path / "uv.lock").write_bytes(b"private lock")
    (tmp_path / "pyproject.toml").write_bytes(b"")
    nested = tmp_path / "nested"
    nested.mkdir()
    subprocess.run(["git", "init", "-q", "--template=", str(nested)], check=True)
    (nested / "AGENTS.md").write_bytes(b"other instructions")
    config = tmp_path / "setup.json"
    config.write_text(manifest().model_dump_json())
    args = ["--root", str(tmp_path), "--config", str(config), "--json"]
    runner = CliRunner()
    planned = compile_plan(manifest(), tmp_path)
    preview = json.loads(runner.invoke(app, ["attach", *args, "--dry-run"]).stdout)
    assert preview == json.loads(runner.invoke(app, ["diff", *args]).stdout)
    adoption = preview["canonical_adoption"]
    assert adoption["instructions"] == ["AGENTS.md", "CLAUDE.md"]
    assert adoption["dependency_locks"] == ["uv.lock"]
    assert adoption["components"][0]["path"] == "."
    assert "private" not in json.dumps(adoption)
    proposals = {p["kind"]: p for p in adoption["review_proposals"]}
    assert proposals["constitution"]["reason"] == "empty"
    assert proposals["specification"]["reason"] == "missing"
    assert proposals["instruction-precedence"]["status"] == "requires-owner-review"
    constitution.write_bytes(b"# Real constitution\r\n")
    with pytest.raises(BootstrapError, match="changed"):
        apply_plan(planned, preview["digest"])
    assert not (tmp_path / ".alveo").exists()
    preview = json.loads(runner.invoke(app, ["attach", *args, "--dry-run"]).stdout)
    result = runner.invoke(app, ["attach", *args, "--approve-plan", preview["digest"]])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["canonical_adoption"] == preview["canonical_adoption"]
    registration = tmp_path / ".alveo/project.json"
    assert registration.read_bytes() == preview["changes"][0]["content"].encode()
    record = json.loads(registration.read_bytes())
    lock = record.pop("adoption_lock")
    assert (
        lock["canonical_sha256"][".specify/memory/constitution.md"]
        == hashlib.sha256(constitution.read_bytes()).hexdigest()
    )
    assert (
        lock["manifest_sha256"]
        == hashlib.sha256(
            (json.dumps(record["manifest"], sort_keys=True, indent=2) + "\n").encode()
        ).hexdigest()
    )
    old = (json.dumps(record, sort_keys=True, indent=2) + "\n").encode()
    registration.write_bytes(old)
    assert not compile_plan(manifest(), tmp_path).needs_create
    assert compile_detach(tmp_path).record is not None
    assert registration.read_bytes() == old


@pytest.mark.parametrize("target", ["AGENTS.md", "CLAUDE.md"])
def test_reviewed_instruction_handoffs_round_trip_without_exposing_owner_text(
    tmp_path: Path, target: str
) -> None:
    import hashlib

    source = tmp_path / target
    original = b"\xef\xbb\xbf# Owner\r\nprivate instructions"
    source.write_bytes(original)
    attach(tmp_path)
    runner = CliRunner()
    command = ["bootstrap", "instructions", "--root", str(tmp_path), "--target", target]
    for action in ("add", "remove"):
        args = [*command, "--action", action]
        preview = runner.invoke(app, [*args, "--dry-run"])
        assert preview.exit_code == 0, preview.output
        assert "private instructions" not in preview.output
        plan = json.loads(preview.stdout)
        destination = tmp_path / plan["handoff"]
        assert not destination.exists()
        assert runner.invoke(app, args).exit_code == 2
        assert runner.invoke(app, [*args, "--approve-plan", "0" * 64]).exit_code == 2
        assert not destination.exists()
        before = source.read_bytes()
        for created in (True, False):
            applied = runner.invoke(app, [*args, "--approve-plan", plan["digest"]])
            assert applied.exit_code == 0, applied.output
            report = json.loads(applied.stdout)
            assert report["changed"] is created
            assert report["status"] == "awaiting-owner-application"
            assert source.read_bytes() == before
        saved = json.loads(destination.read_bytes())
        assert saved == plan["edit"]
        assert destination.stat().st_mode & 0o077 == 0
        assert saved["path"] == target
        assert saved["preimage_sha256"] == hashlib.sha256(before).hexdigest()
        offset = saved["byte_offset"]
        removed = saved["before"].encode()
        assert before[offset : offset + len(removed)] == removed
        after = before[:offset] + saved["after"].encode() + before[offset + len(removed) :]
        assert saved["postimage_sha256"] == hashlib.sha256(after).hexdigest()
        source.write_bytes(after)
        repeated = runner.invoke(app, [*args, "--dry-run"])
        assert repeated.exit_code == 0, repeated.output
        assert json.loads(repeated.stdout)["status"] == "unchanged"
        if action == "add":
            assert after.startswith(original) and b"alveo status" in after
            assert b"\n" not in after.replace(b"\r\n", b"")
            source.write_bytes(after + b"\r\nnew owner text")
    assert source.read_bytes() == original + b"\r\nnew owner text"


def test_instruction_handoff_refuses_stale_inputs_links_and_edited_blocks(tmp_path: Path) -> None:
    source = tmp_path / "AGENTS.md"
    source.write_bytes(b"# Intro")
    attach(tmp_path)
    runner = CliRunner()
    command = ["bootstrap", "instructions", "--root", str(tmp_path), "--target", "AGENTS.md"]
    add = [*command, "--action", "add"]
    preview = runner.invoke(app, [*add, "--dry-run"])
    assert preview.exit_code == 0, preview.output
    plan = json.loads(preview.stdout)
    source.write_bytes(b"Changed")
    assert runner.invoke(app, [*add, "--approve-plan", plan["digest"]]).exit_code == 2
    assert not (tmp_path / plan["handoff"]).exists()
    block = plan["edit"]["after"].encode()
    for dirty in (block * 2, block.replace(b"alveo status", b"edited")):
        source.write_bytes(dirty)
        assert runner.invoke(app, [*command, "--action", "remove", "--dry-run"]).exit_code == 2
        assert source.read_bytes() == dirty
    source.unlink()
    source.symlink_to(tmp_path / ".alveo/project.json")
    assert runner.invoke(app, [*add, "--dry-run"]).exit_code == 2


def test_instruction_edit_requires_exact_preimage_and_active_registration(tmp_path: Path) -> None:
    target = tmp_path / "AGENTS.md"
    original = b"# User\n"
    target.write_bytes(original)
    runner = CliRunner()
    command = [
        "bootstrap",
        "instructions",
        "--root",
        str(tmp_path),
        "--target",
        "AGENTS.md",
        "--action",
        "add",
    ]
    assert runner.invoke(app, [*command, "--dry-run"]).exit_code == 2
    registration = attach(tmp_path)
    preview = runner.invoke(app, [*command, "--dry-run"])
    assert preview.exit_code == 0, preview.output
    plan = json.loads(preview.stdout)
    from alveo.bootstrap.ownership import InstructionEdit

    edit = InstructionEdit.model_validate(plan["edit"])
    assert edit.apply_to(original).startswith(original)
    with pytest.raises(ValueError, match="preimage"):
        edit.apply_to(original + b"changed")
    replacement = registration.with_suffix(".replacement")
    replacement.write_bytes(registration.read_bytes())
    replacement.chmod(0o600)
    replacement.replace(registration)
    assert runner.invoke(app, [*command, "--approve-plan", plan["digest"]]).exit_code == 2
    assert not (tmp_path / plan["handoff"]).exists()


def test_template_review_and_unreadable_canon_have_distinct_review_actions(tmp_path: Path) -> None:
    constitution = tmp_path / ".specify/memory/constitution.md"
    constitution.parent.mkdir(parents=True)
    constitution.write_bytes(b"# [PROJECT_NAME] Constitution")
    spec = tmp_path / "specs/001-main/spec.md"
    spec.parent.mkdir(parents=True)
    spec.write_bytes(b"\xff")
    plan = compile_plan(manifest(), tmp_path)
    assert plan.proposed_artifacts == ("constitution", "specification")
    proposals = plan.to_dict()["canonical_adoption"]["review_proposals"]
    assert {(p["kind"], p["reason"]) for p in proposals} == {
        ("constitution", "template"),
        ("specification", "unverified"),
    }
    spec.write_bytes(b"# Existing spec")
    with pytest.raises(BootstrapError, match="changed"):
        apply_plan(plan, str(plan.to_dict()["digest"]))
    assert not (tmp_path / ".alveo").exists()
