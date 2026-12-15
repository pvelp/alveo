"""Private Git snapshots for chat tests. The container runs the selected bytes separately."""

import os
import re
import subprocess
from pathlib import Path, PurePosixPath

from alveo.bootstrap._workspace_store import _store_dir
from alveo.bootstrap.discovery import _directory, _read
from alveo.storage import StorageLocation

from .code_contract import _contents, _scope, _snapshot


def path_for(store: Path, key: str) -> Path:
    """Preview a single execution's checkout without creating the reservation."""
    if not isinstance(key, str) or not re.fullmatch("[0-9a-f]{64}", key):
        raise ValueError("Select a valid worktree execution digest.")
    return store.absolute() / f"work-{key}" / "checkout"


def _git(root: Path, *args: str) -> None:
    subprocess.run(
        [
            "/usr/bin/git",
            "-c",
            "core.hooksPath=/dev/null",
            "-c",
            "user.name=ALVEO",
            "-c",
            "user.email=snapshot@localhost",
            *args,
        ],
        cwd=root,
        env={
            "PATH": "/usr/bin:/bin",
            "HOME": str(root.parent),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_ATTR_NOSYSTEM": "1",
            "GIT_CEILING_DIRECTORIES": str(root.parent),
            "GIT_ALLOW_PROTOCOL": "",
            "GIT_TERMINAL_PROMPT": "0",
        },
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        umask=0o077,
        timeout=10,
        check=True,
    )


def _entries(files: dict[str, str]) -> dict[tuple[str, ...], set[str]]:
    """Expected children for each directory, parents before children."""
    entries: dict[tuple[str, ...], set[str]] = {(): set()}
    for name in files:
        parts = PurePosixPath(name).parts
        for depth, part in enumerate(parts):
            entries.setdefault(parts[:depth], set()).add(part)
    return entries


def _reserve(tree: Path, expected: StorageLocation | None) -> dict[Path, os.stat_result]:
    area = tree.parent
    store = area.parent
    with _store_dir(store, expected) as fd:
        os.mkdir(area.name, mode=0o700, dir_fd=fd)
        with _directory(fd, (area.name,)) as parent:
            pinned = {store: os.fstat(fd), area: os.fstat(parent)}
            for name in ("base", tree.name):
                os.mkdir(name, mode=0o700, dir_fd=parent)
                pinned[area / name] = os.stat(name, dir_fd=parent, follow_symlinks=False)
    return pinned


def _check(pinned: dict[Path, os.stat_result]) -> None:
    for path, before in pinned.items():
        with _store_dir(path) as fd:
            if not os.path.samestat(before, os.fstat(fd)):
                raise ValueError("A reserved worktree directory changed.")


def _populate(root: Path, original: os.stat_result, files: dict[str, str]) -> None:
    with _store_dir(root) as fd:
        if not os.path.samestat(original, os.fstat(fd)):
            raise ValueError("The destination directory changed.")
        for parts in _entries(files):
            if parts:
                with _directory(fd, parts[:-1]) as parent:
                    os.mkdir(parts[-1], mode=0o700, dir_fd=parent)
        for name, content in files.items():
            path = PurePosixPath(name)
            with _directory(fd, path.parent.parts) as parent:
                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                with os.fdopen(os.open(path.name, flags, 0o600, dir_fd=parent), "wb") as stream:
                    stream.write(content.encode())


def materialize(
    store: Path,
    key: str,
    files: dict[str, str],
    changes: dict[str, str],
    *,
    profile: str = "unittest",
    expected_location: StorageLocation | None = None,
) -> Path:
    """Reserve once. Preserve even incomplete attempts for explicit recovery."""
    tree = path_for(store, key)
    files, changes = dict(files), dict(changes)
    _snapshot(files, tuple(changes), profile=profile)
    _contents(changes)
    postimage = files | changes
    base = tree.parent / "base"
    try:
        pinned = _reserve(tree, expected_location)

        def git(root: Path, *args: str) -> None:
            _check(pinned)
            _git(root, *args)
            _check(pinned)

        git(base, "init", "--template=", "--initial-branch=main")
        _populate(base, pinned[base], files)
        if files:
            git(base, "add", "--force", "--", *files)
        git(base, "commit", "--allow-empty", "-m", "Selected inputs")
        # Initialize the index without checking out files that would need overwriting.
        git(base, "worktree", "add", "--detach", "--no-checkout", "../checkout", "HEAD")
        verify(tree, {}, profile=profile)
        git(tree, "read-tree", "HEAD")
        _populate(tree, pinned[tree], postimage)
        verify(tree, postimage, profile=profile)
        _check(pinned)
        return tree
    except (OSError, ValueError, subprocess.SubprocessError):
        raise ValueError("Cannot create the private Git worktree for this execution.") from None


def _check_link(worktree: Path, fd: int) -> None:
    # Derive all paths independently of the untrusted metadata being checked.
    common = worktree.parent / "base/.git"
    link = PurePosixPath("worktrees/checkout")
    pointer = b"gitdir: " + os.fsencode(common / link) + b"\n"
    back = os.fsencode(worktree / ".git") + b"\n"
    with _store_dir(common) as base:
        commit = _read(base, PurePosixPath("refs/heads/main"), 65)
        if (
            _read(fd, PurePosixPath(".git"), len(pointer)) != pointer
            or _read(base, link / "gitdir", len(back)) != back
            or _read(base, link / "commondir", 6) != b"../..\n"
            or _read(base, PurePosixPath("HEAD"), 64) != b"ref: refs/heads/main\n"
            or not re.fullmatch(rb"(?:[a-f0-9]{40}|[a-f0-9]{64})\n", commit)
            or _read(base, link / "HEAD", 65) != commit
        ):
            raise ValueError("Check the private Git worktree and its linked base.")


def verify(worktree: Path, files: dict[str, str], *, profile: str = "unittest") -> None:
    """Check postimage bytes without invoking Git on a previously exposed worktree."""
    files = dict(files)
    _scope(tuple(files), profile=profile)
    with _store_dir(worktree) as fd:
        _check_link(worktree, fd)
        expected = _entries(files)
        expected[()].add(".git")
        for parts, names in expected.items():
            with _directory(fd, parts) as parent, os.scandir(parent) as entries:
                for entry in entries:
                    if entry.name not in names:
                        raise ValueError("Unexpected entry in the private worktree.")
                    names.remove(entry.name)
                if names:
                    raise ValueError("Missing entry in the private worktree.")
        for name, content in files.items():
            data = content.encode()
            if _read(fd, PurePosixPath(name), len(data)) != data:
                raise ValueError("Worktree contents differ from the approved snapshot.")
