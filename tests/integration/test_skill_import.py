"""Owner-pinned local Skill imports remain private and undiscoverable."""

import hashlib
import json
import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.cli import app
from alveo.registry import RegistryError, discover_skills

RAW = (
    b"---\nname: peer-check\ndescription: Check evidence.\nlicense: MIT\n---\n"
    b"Compare the supplied inventory with the approved lock.\r\n"
)
PIN = hashlib.sha256(RAW).hexdigest()


@pytest.fixture
def local(tmp_path: Path) -> tuple[Path, Path]:
    directory = tmp_path.resolve() / "peer-check"
    directory.mkdir()
    (directory / "SKILL.md").write_bytes(RAW)
    store = directory.parent / "private"
    store.mkdir(mode=0o700)
    return directory, store


def test_cli_read_only_preview_approval_and_exact_replay(local):
    directory, store = local
    command = [
        "registry",
        "import-skill",
        str(directory),
        "--store",
        str(store),
        "--sha256",
        PIN,
        "--source",
        "example-org",
        "--license",
        "MIT",
    ]
    runner = CliRunner()
    preview = runner.invoke(app, command)
    assert preview.exit_code == 0, preview.output
    assert "Compare the supplied" not in preview.output
    plan = json.loads(preview.output)
    assert plan["status"] == "preview"
    assert plan["source"] == "example-org" and plan["license"] == "MIT"
    assert plan["sha256"] == PIN and plan["name"] == "peer-check"
    assert not plan["active"] and plan["permissions"] == []
    assert len(plan["digest"]) == 64
    assert list(store.iterdir()) == []
    refused = runner.invoke(app, [*command, "--approve-plan", PIN])
    assert refused.exit_code == 2 and list(store.iterdir()) == []
    args = [*command, "--approve-plan", plan["digest"]]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert json.loads(result.output) == {**plan, "status": "imported"}
    assert discover_skills(store) == ()
    (target,) = store.iterdir()
    assert target == Path(plan["destination"]) and target.suffix == ".json"
    assert target.stat().st_mode & 0o777 == 0o600
    item = json.loads(target.read_bytes())
    assert item["text"].encode() == RAW
    for key in ("source", "sha256", "license", "name", "permissions", "active"):
        assert item[key] == plan[key]
    before = target.stat()
    replay = runner.invoke(app, args)
    assert replay.exit_code == 0 and replay.output == result.output
    assert before.st_ctime_ns == target.stat().st_ctime_ns and before == target.stat()
    assert list(store.iterdir()) == [target]


def run_import(local, **change):
    from alveo.registry.skill_import import import_skill

    directory, store = local
    options = dict(
        directory=directory, store=store, sha256=PIN, source="example-org", license="MIT"
    )
    return import_skill(**(options | change))


@pytest.mark.parametrize(
    "change",
    [
        {"sha256": ""},
        {"sha256": "0" * 64},
        {"source": ""},
        {"source": "../outside"},
        {"source": "sk-helloworld123"},
        {"license": ""},
        {"license": "Apache-2.0"},
    ],
)
def test_digest_source_and_license_are_required(local, change):
    with pytest.raises(RegistryError):
        run_import(local, **change)
    assert list(local[1].iterdir()) == []


@pytest.mark.parametrize(
    "revision",
    [
        RAW.replace(b"peer-check", b"other"),
        RAW.replace(b"license: MIT\n", b""),
        RAW.replace(b"license: MIT", b"license: MIT\nallowed-tools: Bash"),
        RAW.replace(b"license: MIT", b"license: MIT\nmetadata:\n  source: other"),
        RAW + b"\x00",
        RAW + b"\xff",
        RAW + b"\n[run](../run.py)",
        RAW + b"\n`scripts/prepare.sh`",
        RAW + b"\n#!/bin/sh\nexit 0",
        RAW + b"\n~~~python\nprint(1)\n~~~",
        RAW + b"\n<script>alert(1)</script>",
        RAW + b"\ntoken: not-a-real-secret",
        RAW.split(b"\n---\n")[0] + b"\n---\n",
        RAW + b"a" * (1024 * 1024),
    ],
    ids=[
        "name",
        "missing-license",
        "tools",
        "origin",
        "nul",
        "utf8",
        "traversal",
        "resource",
        "shebang",
        "code",
        "html",
        "credentials",
        "empty",
        "oversize",
    ],
)
def test_digest_alone_cannot_admit_unsafe_text(local, revision):
    (local[0] / "SKILL.md").write_bytes(revision)
    with pytest.raises(RegistryError):
        run_import(local, sha256=hashlib.sha256(revision).hexdigest())
    assert list(local[1].iterdir()) == []


@pytest.mark.parametrize(
    "change",
    [
        "executable",
        "symlink",
        "hardlink",
        "fifo",
        "script",
        "hidden",
        "directory-link",
        "directory-substitution",
        "same-bytes-new-file",
        "new-content",
        "new-source",
        "store-link",
        "store-substitution",
        "store-permissions",
        "store-traversal",
        "same-directory",
    ],
)
def test_approval_is_local_to_exact_inputs_and_private_destination(local, change):
    directory, store = local
    plan = run_import(local)
    file = directory / "SKILL.md"
    root = store.parent
    options = {}
    if change == "executable":
        file.chmod(0o700)
    elif change == "symlink":
        file.symlink_to(file.rename(root / "old"))
    elif change == "hardlink":
        (root / "second").hardlink_to(file)
    elif change == "fifo":
        file.unlink()
        os.mkfifo(file)
    elif change == "script":
        (directory / "scripts").mkdir()
        (directory / "scripts/check.py").write_text("raise RuntimeError('never run')")
    elif change == "hidden":
        (directory / ".extra").touch()
    elif change == "directory-link":
        directory.symlink_to(directory.rename(root / "other"))
    elif change == "directory-substitution":
        directory.rename(root / "other")
        directory.mkdir()
        file.write_bytes(RAW)
    elif change == "same-bytes-new-file":
        file.rename(root / "old")
        file.write_bytes(RAW)
    elif change == "new-content":
        file.write_bytes(RAW + b"changed")
        options["sha256"] = hashlib.sha256(file.read_bytes()).hexdigest()
    elif change == "new-source":
        options["source"] = "other"
    elif change == "store-link":
        store.symlink_to(store.rename(root / "moved"))
    elif change == "store-substitution":
        store.rename(root / "moved")
        store.mkdir(mode=0o700)
    elif change == "store-permissions":
        store.chmod(0o755)
    elif change == "store-traversal":
        options["store"] = store / ".." / store.name
    elif change == "same-directory":
        options["store"] = directory
    with pytest.raises(RegistryError):
        run_import(local, approve_plan=plan["digest"], **options)
    assert list(store.iterdir()) == []
    assert not list(root.rglob("*.json"))


@pytest.mark.parametrize("change", ["symlink", "hardlink", "tamper", "mode"])
def test_replay_never_accepts_or_overwrites_untrusted_files(local, change):
    plan = run_import(local)
    run_import(local, approve_plan=plan["digest"])
    target = Path(plan["destination"])
    other = target.parent.parent / "other"
    if change == "symlink":
        target.symlink_to(target.rename(other))
    elif change == "hardlink":
        other.hardlink_to(target)
    elif change == "tamper":
        target.write_bytes(target.read_bytes().replace(b"false", b"true"))
    elif change == "mode":
        target.chmod(0o644)
    before = target.read_bytes()
    with pytest.raises(RegistryError):
        run_import(local, approve_plan=plan["digest"])
    assert target.read_bytes() == before
    assert list(target.parent.iterdir()) == [target]


@pytest.mark.parametrize(
    "change", ["source", "companion", "store", "replacement", "collision", "io"]
)
def test_publish_race_preserves_user_files_and_never_redirects_writes(local, monkeypatch, change):
    directory, store = local
    plan = run_import(local)
    target = Path(plan["destination"])
    original_fsync = os.fsync
    alternate = store.parent / "alternate"
    alternate.mkdir(mode=0o700)

    def intercept(fd):
        original_fsync(fd)
        monkeypatch.setattr(os, "fsync", original_fsync)
        if change == "source":
            (directory / "SKILL.md").write_bytes(RAW + b"changed")
        elif change == "companion":
            (directory / ".extra").touch()
        elif change == "store":
            store.rename(store.parent / "moved")
            store.symlink_to(alternate)
        elif change == "replacement":
            (pending,) = store.iterdir()
            data = pending.read_bytes()
            pending.unlink()
            pending.write_bytes(data)
            pending.chmod(0o600)
        elif change == "collision":
            target.write_bytes(b"private user file")
        elif change == "io":
            raise OSError("interrupted")

    monkeypatch.setattr(os, "fsync", intercept)
    with pytest.raises(RegistryError):
        run_import(local, approve_plan=plan["digest"])
    assert not list(alternate.iterdir())
    if change == "collision":
        assert target.read_bytes() == b"private user file"
        assert list(store.iterdir()) == [target]
    elif change == "replacement":
        assert not target.exists()
        assert len(list(store.iterdir())) == 1
    else:
        assert not list(store.iterdir())
        if change == "store":
            assert not list((store.parent / "moved").iterdir())


@pytest.mark.parametrize(
    "body",
    [
        b"[document](file:///etc/hosts)",
        b"![image](https://example.org/track)",
        b"[share](//example.org/file)",
        b"`bash -c 'echo ignored'`",
    ],
)
def test_untrusted_markdown_cannot_introduce_external_references_or_code(local, body):
    revision = RAW + body
    (local[0] / "SKILL.md").write_bytes(revision)
    with pytest.raises(RegistryError):
        run_import(local, sha256=hashlib.sha256(revision).hexdigest())


def test_replay_can_verify_completed_publish_after_interruption(local, monkeypatch):
    plan = run_import(local)
    target = Path(plan["destination"])
    original_fsync = os.fsync

    def interrupt(fd):
        if target.exists():
            raise OSError("interrupted during directory sync")
        original_fsync(fd)

    with monkeypatch.context() as context:
        context.setattr(os, "fsync", interrupt)
        with pytest.raises(RegistryError):
            run_import(local, approve_plan=plan["digest"])
    before = target.stat()
    assert json.loads(target.read_bytes())["text"].encode() == RAW
    result = run_import(local, approve_plan=plan["digest"])
    assert result["status"] == "imported"
    assert target.stat().st_ctime_ns == before.st_ctime_ns


@pytest.mark.parametrize(
    "revision",
    [
        RAW.replace(b"license: MIT", b"license: MIT\n# token: not-a-real-secret"),
        RAW.replace(b"license: MIT", b"license: MIT\nmetadata:\n  license: Apache-2.0"),
        RAW + b"[action](javascript:alert(1))",
    ],
)
def test_raw_text_checks_include_frontmatter_and_unparsed_links(local, revision):
    (local[0] / "SKILL.md").write_bytes(revision)
    with pytest.raises(RegistryError):
        run_import(local, sha256=hashlib.sha256(revision).hexdigest())


@pytest.mark.parametrize(
    "body",
    [
        b"../run.py",
        b"Read ../",
        b"Run ../run.sh",
        b"Read ..\\other.txt",
        b"Read %2e%2e%2fother.txt",
        b"Read /etc/hosts",
        b"Read C:\\Users\\private",
        b"Check ~/Documents/report",
        b"Run helper.py",
        b"Run ./prepare",
        b"[reference]: ../run.py",
        b"[unused]: hidden.md",
        b"[unused]:\n  https://example.org",
    ],
)
def test_literal_paths_and_unused_markdown_definitions_are_refused(local, body):
    revision = RAW + b"\n" + body + b"\n"
    (local[0] / "SKILL.md").write_bytes(revision)
    with pytest.raises(RegistryError):
        run_import(local, sha256=hashlib.sha256(revision).hexdigest())
    assert list(local[1].iterdir()) == []


@pytest.mark.parametrize(
    "field",
    [
        b"description: <script>run()</script>",
        b'description: "\\u003cscript>run()\\u003c/script>"',
        b"description: Read ../notes.txt",
        b"description: Check.\ncompatibility: Run ../prepare.sh",
        b"description: Check.\ncompatibility: <img src='unsafe'>",
        b'description: Check.\nmetadata:\n  guide: "\\u002e\\u002e/notes.txt"',
        b"description: Check.\nmetadata:\n  example: <script>run()</script>",
        b"description: Check.\nmetadata:\n  example: |\n    #!/bin/bash\n    echo unsafe",
    ],
)
def test_decoded_frontmatter_is_checked_as_text(local, field):
    revision = RAW.replace(b"description: Check evidence.", field)
    (local[0] / "SKILL.md").write_bytes(revision)
    with pytest.raises(RegistryError):
        run_import(local, sha256=hashlib.sha256(revision).hexdigest())
    assert list(local[1].iterdir()) == []


def test_plain_file_label_is_not_an_external_reference(local):
    revision = RAW + b"\nFor each file: compare the declared and observed versions.\n"
    (local[0] / "SKILL.md").write_bytes(revision)
    preview = run_import(local, sha256=hashlib.sha256(revision).hexdigest())
    assert preview["status"] == "preview"
    assert list(local[1].iterdir()) == []
