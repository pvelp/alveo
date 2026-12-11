import hashlib
import json
import os
from pathlib import Path

import pytest

from alveo.providers.specs.speckit import read_speckit_context


def read_context(root: Path, feature: str | None = None) -> dict[str, object]:
    return read_speckit_context(root, feature).to_dict()


def write(root: Path, name: str, data: bytes) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def add_feature(root: Path, directory: str) -> dict[str, bytes]:
    artifacts = {
        f"{directory}/spec.md": "Requirements — approved\r\n".encode(),
        f"{directory}/plan.md": b"Plan\r\n",
        f"{directory}/tasks.md": b"- [ ] T001 [US1] Test\n",
    }
    for path, data in artifacts.items():
        write(root, path, data)
    return artifacts


@pytest.fixture
def root(tmp_path: Path) -> Path:
    workspace = tmp_path.resolve() / "workspace"
    write(workspace, ".specify/memory/constitution.md", b"# Project rules\n")
    return workspace


def test_explicit_feature_uses_custom_path_and_hashes_original_bytes(root: Path) -> None:
    expected_files = add_feature(root, "docs/features/transfer history")
    expected_files[".specify/memory/constitution.md"] = b"# Project rules\n"
    add_feature(root, "specs/001-default")
    write(root, ".specify/feature.json", b'{"feature_directory":"specs/001-default"}')
    write(
        root,
        ".specify/integration.json",
        b'{"version":"1.5.0","default_integration":"codex","installed_integrations":["codex"]}',
    )

    result = read_context(root, "docs/features/transfer history")

    assert result["feature"] == "docs/features/transfer history"
    assert result["feature_source"] == "explicit"
    assert result["provider"] == "spec-kit"
    assert result["version"] == "1.5.0"
    assert result["integration"] == "codex"
    assert result["installed_integrations"] == ["codex"]
    assert result["missing_artifacts"] == []
    refs = result["artifacts"]
    assert isinstance(refs, list)
    assert [ref["kind"] for ref in refs] == ["constitution", "spec", "plan", "tasks"]
    assert {ref["path"]: ref["sha256"] for ref in refs} == {
        path: hashlib.sha256(data).hexdigest() for path, data in expected_files.items()
    }
    spec_path = write(root, "docs/features/transfer history/spec.md", b"Revised requirements\n")
    revised = read_context(root, "docs/features/transfer history")["artifacts"]
    assert isinstance(revised, list)
    assert revised[1]["path"] == refs[1]["path"]
    assert revised[1]["sha256"] == hashlib.sha256(spec_path.read_bytes()).hexdigest()
    assert revised[1]["sha256"] != refs[1]["sha256"]


@pytest.mark.parametrize("absolute_marker", [False, True])
def test_marker_is_inspected_without_writes(root: Path, absolute_marker: bool) -> None:
    directory = "requirements/transfer"
    add_feature(root, directory)
    marker = json.dumps(
        {"feature_directory": str(root / directory) if absolute_marker else directory}
    ).encode()
    write(root, ".specify/feature.json", marker)

    result = read_context(root)

    assert result["feature"] == directory
    assert result["feature_source"] == "marker"
    assert (root / ".specify/feature.json").read_bytes() == marker


def test_legacy_recorded_metadata_is_reported_without_inferring_a_runtime(root: Path) -> None:
    write(root, ".specify/init-options.json", b'{"speckit_version":"1.1.3","ai":"claude"}')
    result = read_context(root)
    assert result["version"] == "1.1.3"
    assert result["integration"] == "claude"
    assert result["installed_integrations"] == []


def test_no_marker_reads_project_context_without_guessing_from_feature_directories(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_feature(root, "specs/001-feature")
    monkeypatch.setenv("SPECIFY_FEATURE_DIRECTORY", "specs/001-feature")

    result = read_context(root)

    assert result["feature"] is None
    assert result["feature_source"] is None
    assert result["version"] is None
    assert result["missing_artifacts"] == []
    refs = result["artifacts"]
    assert isinstance(refs, list)
    assert [ref["kind"] for ref in refs] == ["constitution"]
    assert not (root / ".specify/feature.json").exists()


@pytest.mark.parametrize(
    "feature",
    [
        "../outside",
        "specs/../outside",
        "specs//one",
        "specs/./one",
        "/outside",
        "C:\\specs\\one",
        ".git/specs",
        "specs/\nname",
        "specs/\ud800",
    ],
)
def test_invalid_feature_paths_fail_closed(root: Path, feature: str) -> None:
    (root / "specs").mkdir()
    with pytest.raises(ValueError, match="feature"):
        read_context(root, feature)


@pytest.mark.parametrize(
    "marker",
    [
        b"{malformed",
        b'{"feature_directory":null}',
        b'{"feature_directory":"one","feature_directory":"two"}',
        b'{"feature_directory":"../outside"}',
    ],
)
def test_invalid_marker_cannot_silently_select_other_feature(root: Path, marker: bytes) -> None:
    add_feature(root, "specs/001-feature")
    write(root, ".specify/feature.json", marker)
    with pytest.raises(ValueError, match="feature"):
        read_context(root)


@pytest.mark.parametrize(
    ("absent", "available_kinds"),
    [
        (("plan.md", "tasks.md"), ["constitution", "spec"]),
        (("tasks.md",), ["constitution", "spec", "plan"]),
        (("plan.md",), ["constitution", "spec", "tasks"]),
    ],
)
def test_read_only_context_reports_available_and_missing_artifacts(
    root: Path, absent: tuple[str, ...], available_kinds: list[str]
) -> None:
    directory = "docs/custom"
    add_feature(root, directory)
    for name in absent:
        (root / directory / name).unlink()

    result = read_context(root, directory)

    assert result["missing_artifacts"] == [f"{directory}/{name}" for name in absent]
    refs = result["artifacts"]
    assert isinstance(refs, list)
    assert [ref["kind"] for ref in refs] == available_kinds


@pytest.mark.parametrize("artifact", [".specify/memory/constitution.md", "specs/one/spec.md"])
def test_missing_required_artifact_errors_with_relative_path(root: Path, artifact: str) -> None:
    add_feature(root, "specs/one")
    (root / artifact).unlink()
    with pytest.raises(ValueError, match=artifact):
        read_context(root, "specs/one")


def test_rejects_symlinked_directory_and_file(root: Path) -> None:
    outside = root.parent / "outside"
    add_feature(outside, "one")
    (root / "linked-directory").symlink_to(outside / "one", target_is_directory=True)
    with pytest.raises(ValueError, match="linked-directory"):
        read_context(root, "linked-directory")

    add_feature(root, "specs/one")
    (root / "specs/one/spec.md").unlink()
    (root / "specs/one/spec.md").symlink_to(outside / "one/spec.md")
    with pytest.raises(ValueError, match="specs/one/spec.md"):
        read_context(root, "specs/one")


def test_rejects_symlinked_workspace_root(root: Path) -> None:
    alias = root.parent / "alias"
    alias.symlink_to(root, target_is_directory=True)
    with pytest.raises(ValueError, match="root"):
        read_context(alias)


@pytest.mark.parametrize("special_kind", ["fifo", "hardlink", "oversize", "dangling-symlink"])
def test_present_optional_artifact_must_be_safe(root: Path, special_kind: str) -> None:
    add_feature(root, "specs/one")
    target = root / "specs/one/plan.md"
    target.unlink()
    if special_kind == "fifo":
        os.mkfifo(target)
    elif special_kind == "hardlink":
        outside = write(root.parent, "external.txt", b"outside")
        os.link(outside, target)
    elif special_kind == "dangling-symlink":
        target.symlink_to(root.parent / "missing.md")
    else:
        with target.open("wb") as stream:
            stream.truncate(8 * 1024 * 1024)
    with pytest.raises(ValueError, match="specs/one/plan.md"):
        read_context(root, "specs/one")


def test_directory_substituting_a_canonical_file_does_not_leak_a_descriptor(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_feature(root, "specs/one")
    target = root / "specs/one/plan.md"
    target.unlink()
    target.mkdir()
    original_open = os.open
    opened: list[int] = []

    def track_open(
        path: str | Path, flags: int, mode: int = 0o777, *, dir_fd: int | None = None
    ) -> int:
        fd = original_open(path, flags, mode, dir_fd=dir_fd)
        if path == "plan.md":
            opened.append(fd)
        return fd

    monkeypatch.setattr(os, "open", track_open)
    with pytest.raises(ValueError, match="specs/one/plan.md"):
        read_context(root, "specs/one")
    (descriptor,) = opened
    try:
        with pytest.raises(OSError):
            os.fstat(descriptor)
    finally:
        try:
            os.close(descriptor)
        except OSError:
            pass
