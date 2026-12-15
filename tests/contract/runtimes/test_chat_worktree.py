"""Disposable linked Git worktrees for approved chat proposals."""

import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from alveo.providers.runtimes import chat_worktree
from alveo.providers.runtimes.code_contract import make_patch
from alveo.storage import owner_storage_location

FILES = {"src/app.py": "value = 1\r\n", "tests/test_app.py": "assert True\n"}
CHANGES = {"src/app.py": "value = 2\r\n", "lib/new.py": "# π"}
KEY = "a" * 64


def _git(cwd: Path, *args: str, data: bytes = b"") -> bytes:
    return subprocess.run(
        ["/usr/bin/git", *args],
        cwd=cwd,
        env={"PATH": "/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"},
        input=data,
        capture_output=True,
        check=True,
        timeout=10,
    ).stdout


@pytest.fixture
def store(tmp_path: Path) -> Path:
    path = tmp_path.resolve() / "private store"
    path.mkdir(mode=0o700)
    return path


def test_parallel_proposals_use_independent_git_bases_and_exact_patches(store: Path) -> None:
    second = {"src/app.py": "value = 3"}
    preview = chat_worktree.path_for(store, KEY)
    assert preview.is_absolute() and preview.is_relative_to(store) and not list(store.iterdir())
    with ThreadPoolExecutor(max_workers=2) as pool:
        one = pool.submit(chat_worktree.materialize, store, KEY, FILES, CHANGES)
        two = pool.submit(chat_worktree.materialize, store, "b" * 64, FILES, second)
        first, other = one.result(), two.result()
    assert first == preview
    bases = set()
    for tree, changes in ((first, CHANGES), (other, second)):
        assert (tree / ".git").is_file()
        assert not tree.stat().st_mode & 0o077
        assert _git(tree, "rev-parse", "--show-toplevel").decode().strip() == str(tree)
        base = Path(_git(tree, "rev-parse", "--git-common-dir").decode().strip())
        assert base.is_relative_to(store)
        bases.add(base)
        assert _git(tree, "remote") == b""
        assert _git(tree, "ls-tree", "-r", "--name-only", "HEAD").decode().splitlines() == sorted(
            FILES
        )
        for path, content in FILES.items():
            assert _git(tree, "show", f"HEAD:{path}") == content.encode()
        for path, content in (FILES | changes).items():
            assert (tree / path).read_bytes() == content.encode()
        _git(tree, "apply", "--reverse", "--check", "-", data=make_patch(FILES, changes))
        chat_worktree.verify(tree, FILES | changes)
    assert len(bases) == 2


def test_git_ignores_source_home_path_hooks_and_templates(
    tmp_path: Path, store: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    _git(source, "init", "--template=")
    original = source / "unselected.py"
    original.write_bytes(b"untouched")
    marker = tmp_path / "unexpected"
    hooks = source / "hooks"
    hooks.mkdir()
    for path in (source / "git", hooks / "post-checkout", hooks / "pre-commit"):
        path.write_text(f"#!/bin/sh\ntouch '{marker}'\nexit 1\n")
        path.chmod(0o700)
    (source / ".gitconfig").write_text(f"[core]\n\thooksPath = {hooks}\n\tautocrlf = input\n")
    monkeypatch.chdir(source)
    monkeypatch.setenv("PATH", f"{source}:/usr/bin:/bin")
    monkeypatch.setenv("HOME", str(source))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(source / ".gitconfig"))
    monkeypatch.setenv("GIT_TEMPLATE_DIR", str(source))
    monkeypatch.setenv("GIT_DIR", str(source / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(source))
    monkeypatch.setenv("GIT_TRACE", str(marker))
    tree = chat_worktree.materialize(store, KEY, FILES, CHANGES)
    assert _git(tree, "show", "HEAD:src/app.py") == b"value = 1\r\n"
    assert _git(source, "ls-files") == b""
    assert original.read_bytes() == b"untouched"
    assert not list(store.rglob("unselected.py"))
    assert not marker.exists()


def test_all_new_files_get_an_empty_git_base_and_replay_cannot_replace_them(store: Path) -> None:
    tree = chat_worktree.materialize(store, KEY, {}, CHANGES)
    assert _git(tree, "ls-tree", "-r", "HEAD") == b""
    with pytest.raises(ValueError):
        chat_worktree.materialize(store, KEY, FILES, CHANGES)
    assert _git(tree, "ls-tree", "-r", "HEAD") == b""
    chat_worktree.verify(tree, CHANGES)


def test_originals_cannot_change_during_git_setup(
    store: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = FILES.copy()
    git = chat_worktree._git

    def run(root: Path, *args: str) -> None:
        source["late.py"] = "unreviewed"
        git(root, *args)

    monkeypatch.setattr(chat_worktree, "_git", run)
    tree = chat_worktree.materialize(store, KEY, source, CHANGES)
    assert _git(tree, "ls-tree", "-r", "--name-only", "HEAD").decode().splitlines() == sorted(FILES)


def test_unsafe_stores_and_reserved_paths_are_never_reused(tmp_path: Path, store: Path) -> None:
    link = tmp_path / "link"
    link.symlink_to(store)
    shared = tmp_path / "shared"
    shared.mkdir()
    shared.chmod(0o755)
    for invalid in (link, shared, tmp_path / "missing"):
        with pytest.raises(ValueError):
            chat_worktree.materialize(invalid, KEY, FILES, CHANGES)
    assert not (tmp_path / "missing").exists()
    assert not list(shared.iterdir())
    assert not list(store.iterdir())
    reserved = chat_worktree.path_for(store, KEY).parent
    reserved.symlink_to(shared)
    with pytest.raises(ValueError):
        chat_worktree.materialize(store, KEY, FILES, CHANGES)
    assert reserved.is_symlink() and not list(shared.iterdir())


def test_store_substitution_after_approval_cannot_receive_any_data(store: Path) -> None:
    approved = owner_storage_location(store)
    original = store.rename(store.with_name("original"))
    store.mkdir(mode=0o700)
    with pytest.raises(ValueError):
        chat_worktree.materialize(store, KEY, FILES, CHANGES, expected_location=approved)
    assert not list(store.iterdir()) and not list(original.iterdir())


@pytest.mark.parametrize("target", ["store", "area", "base", "checkout"])
def test_substitution_during_setup_stops_before_writing_files(
    store: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    tree = chat_worktree.path_for(store, KEY)
    area = tree.parent
    directory = {"store": store, "area": area, "base": area / "base", "checkout": tree}[target]
    git = chat_worktree._git

    def run(root: Path, *args: str) -> None:
        git(root, *args)
        if args[0] == ("read-tree" if target == "checkout" else "init"):
            directory.rename(directory.with_name("original"))
            directory.mkdir(mode=0o700)
            if target == "store":
                area.mkdir(mode=0o700)
            if target in {"store", "area"}:
                root.mkdir(mode=0o700)

    monkeypatch.setattr(chat_worktree, "_git", run)
    with pytest.raises(ValueError):
        chat_worktree.materialize(store, KEY, FILES, CHANGES)
    assert not list(directory.rglob("*.py"))


def test_screen_every_input_before_creating_any_files(store: Path) -> None:
    for key in ("../escape", "", "a" * 63, "A" * 64, "z" * 64, KEY + "\n"):
        with pytest.raises(ValueError):
            chat_worktree.path_for(store, key)
        with pytest.raises(ValueError):
            chat_worktree.materialize(store, key, FILES, CHANGES)
    for bad in (
        {"../escape.py": "x"},
        {"hooks/post.py": "x"},
        {"lib/.git/other.py": "x"},
        {"settings.py": "password = 'unsafe'"},
        {"too_big.py": "x" * 24001},
        {"src/App.py": "x"},
    ):
        for originals, changes in ((FILES, bad), (bad, CHANGES)):
            with pytest.raises(ValueError):
                chat_worktree.materialize(store, KEY, originals, changes)
    assert not list(store.iterdir())


def test_verification_rejects_additions_even_in_nested_directories(store: Path) -> None:
    tree = chat_worktree.materialize(store, KEY, FILES, CHANGES)
    for extra in ("unrelated.py", "src/other.py", "lib/.hidden", "tests/.git"):
        (tree / extra).touch()
        with pytest.raises(ValueError):
            chat_worktree.verify(tree, FILES | CHANGES)
        (tree / extra).unlink()
    (tree / "empty").mkdir()
    with pytest.raises(ValueError):
        chat_worktree.verify(tree, FILES | CHANGES)


def test_verification_rejects_changed_missing_or_linked_files(store: Path) -> None:
    tree = chat_worktree.materialize(store, KEY, FILES, CHANGES)
    expected = FILES | CHANGES
    app = tree / "src/app.py"
    app.write_bytes(b"value = 2\n")
    with pytest.raises(ValueError):
        chat_worktree.verify(tree, expected)
    app.unlink()
    with pytest.raises(ValueError):
        chat_worktree.verify(tree, expected)
    outside = store / "app.py"
    outside.write_bytes(b"value = 2\r\n")
    app.symlink_to(outside)
    with pytest.raises(ValueError):
        chat_worktree.verify(tree, expected)
    app.unlink()
    app.hardlink_to(outside)
    with pytest.raises(ValueError):
        chat_worktree.verify(tree, expected)
    app.unlink()
    app.parent.rmdir()
    app.parent.symlink_to(store)
    with pytest.raises(ValueError):
        chat_worktree.verify(tree, expected)


def test_git_control_entry_cannot_hide_a_directory_or_link(store: Path) -> None:
    tree = chat_worktree.materialize(store, KEY, FILES, CHANGES)
    control = tree / ".git"
    control.rename(store / "control")
    with pytest.raises(ValueError):
        chat_worktree.verify(tree, FILES | CHANGES)
    control.symlink_to(store / "control")
    with pytest.raises(ValueError):
        chat_worktree.verify(tree, FILES | CHANGES)
    control.unlink()
    control.mkdir()
    with pytest.raises(ValueError):
        chat_worktree.verify(tree, FILES | CHANGES)


def test_verification_rejects_redirected_git_links_and_missing_base(store: Path) -> None:
    tree = chat_worktree.materialize(
        store, KEY, FILES, CHANGES, expected_location=owner_storage_location(store)
    )
    control = tree / ".git"
    git_dir = Path(_git(tree, "rev-parse", "--absolute-git-dir").decode().strip())
    base = Path(_git(tree, "rev-parse", "--git-common-dir").decode().strip())
    for path in (control, git_dir / "gitdir", git_dir / "commondir"):
        original = path.read_bytes()
        path.write_bytes(b"gitdir: /unrelated\n")
        with pytest.raises(ValueError):
            chat_worktree.verify(tree, FILES | CHANGES)
        path.write_bytes(original)
    (base / "HEAD").unlink()
    with pytest.raises(ValueError):
        chat_worktree.verify(tree, FILES | CHANGES)


def test_unexpected_checkout_contents_block_all_postimage_writes(
    store: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tree = chat_worktree.path_for(store, KEY)
    git = chat_worktree._git

    def run(root: Path, *args: str) -> None:
        git(root, *args)
        if args[0] == "worktree":
            (tree / "existing").touch()

    monkeypatch.setattr(chat_worktree, "_git", run)
    with pytest.raises(ValueError):
        chat_worktree.materialize(store, KEY, FILES, CHANGES)
    assert {path.name for path in tree.iterdir()} == {".git", "existing"}
