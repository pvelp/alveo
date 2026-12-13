import hashlib
import json
from pathlib import Path

from typer.testing import CliRunner

from alveo.cli import app


def run(*args: str, ok: bool = True):
    result = CliRunner().invoke(app, ["workspace", *args, "--json"])
    assert result.exit_code == (0 if ok else 2), result.output
    assert "FAKEVALUE" not in result.output
    if ok:
        return json.loads(result.stdout)


def workspace(tmp_path: Path) -> tuple[Path, list[str]]:
    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    vault = tmp_path / "vault"
    (vault / ".obsidian/plugins/dataview").mkdir(parents=True)
    (vault / ".obsidian/plugins/dataview/data.json").write_text("FAKEVALUE")
    args = ["bind", "studio", "--store", str(store), "--vault", str(vault)]
    run(*args, "--approve", run(*args)["digest"])
    return vault, ["studio", "--store", str(store), "--root", "notes", "--project", "studio"]


def test_owner_scope_and_incremental_inventory(tmp_path: Path) -> None:
    vault, args = workspace(tmp_path)
    (vault / "AGENTS.md").write_text("owner guidance")
    (vault / "token-FAKEVALUE.md").write_text("private")
    (vault / "suspicious.md").write_text("password=FAKEVALUE")
    (vault / "unsafe").symlink_to(tmp_path)
    (vault / "secret.env").write_text("FAKEVALUE")
    git = vault / "child/.git"
    git.mkdir(parents=True)
    (git / "HEAD").write_text("ref: refs/heads/main\n")
    (git / "config").write_text(
        '[remote "origin"]\n url = https://owner:FAKEVALUE@host.example/p?q=FAKEVALUE\n'
    )
    for name in ("a.md", "b.md", "c.md"):
        (vault / name).write_text(("Title" if name != "c.md" else "TITLE") + " [[missing]]")
    base = ["inventory", *args]
    metadata = run(*base)
    assert "sha256" not in metadata["items"]["a.md"]
    reads = [
        item for name in ("a.md", "b.md", "c.md", "suspicious.md") for item in ("--read", name)
    ]
    report = run(*base, *reads)
    assert report["items"]["AGENTS.md"]["kind"] == "instruction"
    assert report["items"]["suspicious.md"]["state"] == "sensitive"
    assert report["items"]["unsafe"]["state"] == "linked"
    assert report["items"]["a.md"]["broken_links"] == 1
    assert report["plugins"] == ["dataview"]
    assert report["repositories"][0]["branch"] == "main"
    assert report["repositories"][0]["remote_host"] == "host.example"
    assert report["duplicates"] == [["a.md", "b.md"]]
    assert report["possible_duplicates"] == [["a.md", "b.md", "c.md"]]
    assert report["sensitive_names"] >= 2
    previous = tmp_path / "prior.json"
    previous.write_text(json.dumps(report))
    (vault / "b.md").write_text("Different")
    (vault / "c.md").unlink()
    current = run(*base, *reads, "--previous", str(previous))
    assert current["delta"]["changed"] == ["b.md"]
    assert current["delta"]["missing"] == ["c.md"]
    assert current["unknown_reads"] == 2
    run("inventory", *args[:-1], "unauthorized", ok=False)
    vault.rename(tmp_path / "moved")
    (vault / ".obsidian").mkdir(parents=True)
    run(*base, ok=False)


def test_migration_verified_restore_and_interrupted_rollback(tmp_path: Path, monkeypatch) -> None:
    vault, args = workspace(tmp_path)
    document = vault / "vision.md"
    document.write_text("Vision")
    ignored = vault / "other.md"
    ignored.write_text("dirty")
    binding = tmp_path / "store/workspace-studio.binding"
    original = binding.read_bytes()
    cli = ["migrate", *args, "--artifact", "vision", "--path", "vision.md"]
    run(*cli, ok=False)
    plan = run(*cli, "--backup")
    assert binding.read_bytes() == original
    assert not (tmp_path / "store" / plan["archive"]).exists()
    run(*cli, "--backup", "--approve-plan", plan["digest"])
    archive = tmp_path / "store" / plan["archive"]
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == plan["archive_sha256"]
    preview = run(*cli)
    assert preview["restore_verified"] and preview["operation"] == "attach"
    run(*cli, "--approve-plan", plan["digest"], ok=False)
    document.write_text("edited")
    run(*cli, "--approve-plan", preview["digest"], ok=False)
    document.write_text("Vision")
    approved = [*cli, "--approve-plan", preview["digest"]]
    assert run(*approved)["changed"]
    assert not run(*approved)["changed"]
    assert binding.read_bytes() != original
    assert (
        run("show", "studio", "--store", str(tmp_path / "store"))["manifest"]["projects"]["studio"][
            "canonical_sources"
        ]["vision"]["path"]
        == "vision.md"
    )
    rollback = run(*cli, "--rollback")
    undo = [*cli, "--rollback", "--approve-plan", rollback["digest"]]
    document.write_text("changed after backup")
    run(*undo, ok=False)
    assert binding.read_bytes() != original
    document.write_text("Vision")
    import os

    replace = os.replace

    def interrupt(*args, **kwargs):
        replace(*args, **kwargs)
        raise OSError("interruption")

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", interrupt)
        run(*undo, ok=False)
    assert not run(*undo)["changed"]
    assert binding.read_bytes() == original
    assert ignored.read_text() == "dirty" and document.read_text() == "Vision"
    (tmp_path / "store" / plan["archive"]).write_bytes(b"damaged")
    run(*approved, ok=False)


def test_migration_refuses_unknown_ownership_links_and_low_space(
    tmp_path: Path, monkeypatch
) -> None:
    vault, args = workspace(tmp_path)
    path = vault / "vision.md"
    path.write_text("[[missing]]")
    cli = ["migrate", *args, "--artifact", "vision", "--path", "vision.md", "--backup"]
    run(*cli, ok=False)
    path.write_text("Vision")
    run(*cli, "--project", "unknown", ok=False)
    import shutil

    space = shutil.disk_usage(tmp_path)
    with monkeypatch.context() as patch:
        patch.setattr(shutil, "disk_usage", lambda _: space._replace(free=0))
        run(*cli, ok=False)
    assert run(*cli)["operation"] == "backup"


def test_inventory_ignores_git_includes_and_blocks_untrusted_prior_keys(tmp_path: Path) -> None:
    vault, args = workspace(tmp_path)
    git = vault / ".git"
    git.mkdir()
    (git / "HEAD").write_text("ref: refs/heads/main")
    outside = tmp_path / "outside"
    outside.write_text('[remote "origin"]\n url = https://unselected.example/repo\n')
    (git / "config").write_text(f"[include]\n path = {outside}\n")
    (vault / "a.md").write_text("Document the full annual report for the audit")
    (vault / "b.md").write_text("Document the annual report for the audit")
    report = run("inventory", *args, "--read", "a.md", "--read", "b.md")
    assert report["repositories"][0]["remote_host"] is None
    assert report["possible_duplicates"] == [["a.md", "b.md"]]
    report["items"]["../token-FAKEVALUE"] = {}
    previous = tmp_path / "previous.json"
    previous.write_text(json.dumps(report))
    run("inventory", *args, "--previous", str(previous), ok=False)


def test_migration_pins_dirty_git_and_refuses_other_classifications(tmp_path: Path) -> None:
    vault, args = workspace(tmp_path)
    git = vault / ".git"
    git.mkdir()
    head = git / "HEAD"
    head.write_text("ref: refs/heads/main\n")
    doc = vault / "draft.md"
    doc.write_text("classification: internal\n")
    cli = ["migrate", *args, "--artifact", "vision", "--path", "draft.md"]
    run(*cli, "--backup", ok=False)
    doc.write_text("classification: private\n")
    backup = run(*cli, "--backup")
    assert backup["git"]["status"] == "dirty"
    run(*cli, "--backup", "--approve-plan", backup["digest"])
    attach = run(*cli)
    head.write_text("ref: refs/heads/changed\n")
    run(*cli, "--approve-plan", attach["digest"], ok=False)
    assert doc.read_text() == "classification: private\n"


def test_shared_root_has_no_implicit_document_owner(tmp_path: Path) -> None:
    vault, args = workspace(tmp_path)
    doc = vault / "draft.md"
    doc.write_text("private draft")
    store = tmp_path / "store"
    manifest = run("export", "studio", "--store", str(store))
    manifest["projects"]["other"] = manifest["projects"]["studio"]
    config = tmp_path / "config.json"
    config.write_text(json.dumps(manifest))
    bind = ["bind", "--config", str(config), "--root", f"notes={vault}", "--store", str(store)]
    run(*bind, "--approve", run(*bind)["digest"])
    report = run("inventory", *args)
    assert report["policy_conflicts"] == ["shared-root"]
    run("inventory", *args, "--read", "draft.md", ok=False)
    run("migrate", *args, "--artifact", "vision", "--path", "draft.md", "--backup", ok=False)
    assert not list(store.glob("*.backup"))


def test_migration_refuses_nested_repo_outside_report_limit(tmp_path: Path) -> None:
    vault, args = workspace(tmp_path)
    for index in range(34):
        (vault / f"repo-{index}" / ".git").mkdir(parents=True)
    visible = {row["path"] for row in run("inventory", *args)["repositories"]}
    hidden = next(f"repo-{i}" for i in range(34) if f"repo-{i}" not in visible)
    doc = vault / hidden / "vision.md"
    doc.write_text("Vision")
    run(
        "migrate",
        *args,
        "--artifact",
        "vision",
        "--path",
        f"{hidden}/vision.md",
        "--backup",
        ok=False,
    )
