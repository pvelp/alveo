import hashlib
from pathlib import Path, PurePosixPath

import pytest

from alveo.providers.specs import speckit


def make_feature(root: Path, tasks: bytes | None) -> Path:
    memory = root / ".specify/memory"
    memory.mkdir(parents=True)
    (memory / "constitution.md").write_bytes(b"# Rules\n")
    directory = root / "docs/work/change"
    directory.mkdir(parents=True)
    (directory / "spec.md").write_bytes(b"# Spec\n")
    (directory / "plan.md").write_bytes(b"# Plan\n")
    if tasks is not None:
        (directory / "tasks.md").write_bytes(tasks)
    return directory


def test_selects_spec_kit_checkbox_preserving_exact_crlf_bytes(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    text = (
        b"# Tasks\r\n\r\n"
        b"- [ ] T001 [P] [US3] Implement auth in `src/auth.py`\r\n"
        b"- [X] T002 [US3] Verify auth\r\n"
    )
    directory = make_feature(root, text)

    snapshot = speckit.read_speckit_task_snapshot(root, "docs/work/change", "T001")

    assert snapshot.context.feature == "docs/work/change"
    assert snapshot.task.id == "T001"
    assert snapshot.task.completed is False
    assert snapshot.task.parallel is True
    assert snapshot.task.story_id == "US3"
    assert snapshot.task.summary == "Implement auth in `src/auth.py`"
    assert snapshot.context.artifacts[-1].sha256 == hashlib.sha256(text).hexdigest()
    assert (directory / "tasks.md").read_bytes() == text

    completed = speckit.read_speckit_task_snapshot(root, "docs/work/change", "T002")
    assert completed.task.completed is True
    assert completed.task.parallel is False


def test_ignores_fences_html_comments_and_prose_mentions(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    make_feature(
        root,
        b"See T001, a reference.\n"
        b"- [ ] Check the status of T001.\n"
        b"  ````markdown\n"
        b"- [x] T001 Example definition\n"
        b"```\n"
        b"- [x] T001 Still inside the example\n"
        b"  ````\n"
        b"~~~markdown\n"
        b"- [x] T001 Another example\n"
        b"~~~\n"
        b"<!--\n"
        b"- [x] T001 An archived comment\n"
        b"-->\n"
        b"\n    <!-- Indented code, not an open HTML comment\n\n"
        b" \t<!-- A tab can also reach the indented code column\n\n"
        b"- [ ] T001 Real task\n",
    )

    snapshot = speckit.read_speckit_task_snapshot(root, "docs/work/change", "T001")

    assert snapshot.task.summary == "Real task"
    assert snapshot.task.completed is False


@pytest.mark.parametrize("task_id", ["", "T1", "T000", "T0001", "t001", "T001suffix", "T００１"])
def test_rejects_noncanonical_task_ids(tmp_path: Path, task_id: str) -> None:
    root = tmp_path.resolve()
    make_feature(root, b"- [ ] T001 Real task\n")
    with pytest.raises(speckit.SpecKitContextError, match="task ID"):
        speckit.read_speckit_task_snapshot(root, "docs/work/change", task_id)


def test_selects_id_past_three_digits(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    make_feature(root, b"- [ ] T1234 Final task\n")
    snapshot = speckit.read_speckit_task_snapshot(root, "docs/work/change", "T1234")
    assert snapshot.task.id == "T1234"
    assert snapshot.task.story_id is None


@pytest.mark.parametrize("body", [b"", b"  ", b" [P] [US3]", b" <!-- Hidden description -->"])
def test_rejects_a_selected_task_without_a_visible_summary(tmp_path: Path, body: bytes) -> None:
    root = tmp_path.resolve()
    make_feature(root, b"- [ ] T001" + body + b"\n- [ ] T002 Valid task\n")

    with pytest.raises(speckit.SpecKitContextError, match="T001.*summary"):
        speckit.read_speckit_task_snapshot(root, "docs/work/change", "T001")

    assert speckit.read_speckit_task_snapshot(root, "docs/work/change", "T002").task.id == "T002"


@pytest.mark.parametrize("closing", [b"-->", b"--!>"])
def test_ignores_duplicate_and_standalone_tasks_in_inline_comments(tmp_path: Path, closing) -> None:
    root = tmp_path.resolve()
    make_feature(
        root,
        b"Introductory paragraph <!-- archived tasks\n"
        b"- [x] T001 Duplicate of the active task\n"
        b"--> another <!-- comment starts here\n"
        b"- [ ] T002 Entirely hidden task\n"
        + closing
        + b" - [ ] T003 Stray text on the comment closing line\n"
        b"Here is the literal `<!--` as inline code.\n"
        b"- [ ] T001 [US4] Active task <!-- private note -->\n",
    )

    task = speckit.read_speckit_task_snapshot(root, "docs/work/change", "T001").task
    assert task.summary == "Active task"
    assert task.story_id == "US4"
    for task_id in ("T002", "T003"):
        with pytest.raises(speckit.SpecKitContextError, match="not found"):
            speckit.read_speckit_task_snapshot(root, "docs/work/change", task_id)


def test_rejects_duplicate_definitions_even_when_looking_up_another_task(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    make_feature(root, b"- [ ] T001 First\n- [x] T002 Done\n- [ ] T002 Duplicate\n")
    with pytest.raises(speckit.SpecKitContextError, match="Duplicate.*T002"):
        speckit.read_speckit_task_snapshot(root, "docs/work/change", "T001")


@pytest.mark.parametrize("text", [None, b"- [ ] T001 Another task\n", b"```\n- [ ] T002 Example\n"])
def test_missing_document_or_definition_is_reported(tmp_path: Path, text: bytes | None) -> None:
    root = tmp_path.resolve()
    make_feature(root, text)
    with pytest.raises(speckit.SpecKitContextError, match="tasks.md|T002"):
        speckit.read_speckit_task_snapshot(root, "docs/work/change", "T002")


def test_rejects_non_utf8_tasks_document(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    make_feature(root, b"- [ ] T001 \xff\n")
    with pytest.raises(speckit.SpecKitContextError, match="UTF-8"):
        speckit.read_speckit_task_snapshot(root, "docs/work/change", "T001")


def test_rechecks_no_follow_for_task_document(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    directory = make_feature(root, None)
    outside = root / "sample-tasks.md"
    outside.write_bytes(b"- [ ] T001 Link target\n")
    (directory / "tasks.md").symlink_to(outside)
    with pytest.raises(speckit.SpecKitContextError, match="tasks.md"):
        speckit.read_speckit_task_snapshot(root, "docs/work/change", "T001")


def test_task_and_context_digest_come_from_one_read_during_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    original = b"- [ ] T001 Original\n"
    revised = b"- [x] T001 Revised\n"
    directory = make_feature(root, original)
    real_read = speckit._read

    def change_after_tasks_read(directory_fd: int, path: PurePosixPath, limit: int) -> bytes:
        data = real_read(directory_fd, path, limit)
        if path.name == "tasks.md":
            (directory / "tasks.md").write_bytes(revised)
        return data

    monkeypatch.setattr(speckit, "_read", change_after_tasks_read)

    snapshot = speckit.read_speckit_task_snapshot(root, "docs/work/change", "T001")

    assert (directory / "tasks.md").read_bytes() == revised
    assert snapshot.context.artifacts[-1].sha256 == hashlib.sha256(original).hexdigest()
    assert snapshot.task.summary == "Original"
    assert snapshot.task.completed is False
