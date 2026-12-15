import os

import pytest
from pydantic import ValidationError

from alveo.bootstrap.project import BootstrapError, apply_plan, compile_plan
from alveo.bootstrap.start_documents import Draft, documents
from alveo.config import BootstrapManifest
from alveo.context.request import bind_local_request

_INPUT = {
    "goal": "Семейный календарь",
    "brief": "Показывать события ближайшей недели.",
    "architecture": "Хранить события в SQLite.\n\nРаботать без сети.",
    "first": "Показать пустую неделю. Проверить переход на следующий месяц.",
    "tasks": ["Добавить события.", "Проверить часовые пояса."],
}


@pytest.fixture
def draft():
    return Draft.model_validate(_INPUT)


def test_preview_matches_authorized_markdown_and_first_request(tmp_path, draft):
    preview = documents(tmp_path, "none", draft)
    assert not list(tmp_path.iterdir())
    assert not preview["changed"]
    assert {file["path"] for file in preview["files"]} == {
        "brief.md",
        "architecture.md",
        "request.md",
    }
    assert documents(tmp_path, "none", draft, preview["digest"])["changed"]
    for file in preview["files"]:
        assert file["operation"] == "create"
        assert (tmp_path / file["path"]).read_bytes() == file["content"].encode()
    assert {file.name for file in tmp_path.iterdir()} == {
        "brief.md",
        "architecture.md",
        "request.md",
    }
    brief = (tmp_path / "brief.md").read_text()
    assert draft.goal in brief and draft.brief in brief
    assert draft.architecture in (tmp_path / "architecture.md").read_text()
    request = (tmp_path / "request.md").read_text()
    assert all(request.index(draft.first) < request.index(task) for task in draft.tasks)
    assert bind_local_request(tmp_path, "request.md")[0].path == "request.md"


def test_reopen_preserves_original_bytes_and_hides_owner_text(tmp_path, draft):
    original = b"# owner draft\r\nsecret=private\r\n"
    path = tmp_path / "brief.md"
    path.write_bytes(original)
    preview = documents(tmp_path, "none", draft)
    assert {"path": "brief.md", "operation": "preserve", "content": None} in preview["files"]
    assert "private" not in repr(preview)
    documents(tmp_path, "none", draft, preview["digest"])
    assert path.read_bytes() == original
    versions = {file: file.stat().st_ctime_ns for file in tmp_path.iterdir()}
    again = documents(tmp_path, "none", draft)
    assert not documents(tmp_path, "none", draft, again["digest"])["changed"]
    assert versions == {file: file.stat().st_ctime_ns for file in tmp_path.iterdir()}


def test_no_draft_is_a_no_op_even_with_unrelated_content(tmp_path):
    (tmp_path / "brief.md").mkdir()
    preview = documents(tmp_path, "none", None)
    assert preview["files"] == []
    assert not documents(tmp_path, "none", None, preview["digest"])["changed"]


@pytest.mark.parametrize("provider", ["spec-kit", "native", "openspec", "cc-sdd"])
def test_authoritative_provider_retains_its_own_plans_and_tasks(tmp_path, draft, provider):
    feature = tmp_path / "specs" / "001-calendar"
    feature.mkdir(parents=True)
    (feature / "tasks.md").write_bytes(b"owner")
    preview = documents(tmp_path, provider, draft)
    assert [file["path"] for file in preview["files"]] == ["brief.md"]
    documents(tmp_path, provider, draft, preview["digest"])
    assert (feature / "tasks.md").read_bytes() == b"owner"
    assert draft.first not in (tmp_path / "brief.md").read_text()
    assert {file.name for file in tmp_path.iterdir()} == {"specs", "brief.md"}


@pytest.mark.parametrize("field", list(_INPUT))
def test_requires_all_fields_and_screens_each_without_echo(field):
    with pytest.raises(ValidationError):
        Draft.model_validate({k: v for k, v in _INPUT.items() if k != field})
    secret = "password=secret-example"
    with pytest.raises(ValidationError) as caught:
        Draft.model_validate({**_INPUT, field: [secret] if field == "tasks" else secret})
    assert secret not in str(caught.value)


@pytest.mark.parametrize(
    "invalid",
    [
        {"goal": " "},
        {"tasks": ["\n"]},
        {"first": "\x00"},
        {"path": "../bad.md"},
        {"brief": "![sample](file:///tmp/other)"},
    ],
)
def test_rejects_empty_unsafe_or_unstructured_drafts(invalid):
    with pytest.raises(ValidationError):
        Draft.model_validate({**_INPUT, **invalid})


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "fifo", "directory", "alias"])
def test_refuses_unsafe_targets_before_writing_any_document(tmp_path, draft, kind):
    owner = tmp_path / "owner"
    owner.write_text("unchanged")
    path = tmp_path / "request.md"
    if kind == "symlink":
        path.symlink_to(owner)
    elif kind == "hardlink":
        path.hardlink_to(owner)
    elif kind == "fifo":
        os.mkfifo(path)
    elif kind == "directory":
        path.mkdir()
    else:
        (tmp_path / "REQUEST.MD").write_text("different")
    with pytest.raises(BootstrapError, match="request.md"):
        documents(tmp_path, "none", draft)
    assert not (tmp_path / "brief.md").exists()
    assert owner.read_text() == "unchanged"


@pytest.mark.parametrize("drift", ["root", "file", "input", "provider", "new", "approval"])
def test_requires_fresh_approval_for_changed_snapshot(tmp_path, draft, drift):
    existing = tmp_path / "brief.md"
    existing.write_text("owner")
    digest = documents(tmp_path, "none", draft)["digest"]
    provider = "none"
    if drift == "root":
        tmp_path.rename(tmp_path.with_name(tmp_path.name + "-old"))
        tmp_path.mkdir()
        existing.write_text("owner")
    elif drift == "file":
        existing.write_text("edited")
    elif drift == "input":
        draft = Draft.model_validate({**_INPUT, "goal": "Календарь команды"})
    elif drift == "provider":
        provider = "spec-kit"
    elif drift == "new":
        (tmp_path / "request.md").write_text("owner")
    else:
        digest = "✖"
    with pytest.raises(BootstrapError, match="preview"):
        documents(tmp_path, provider, draft, digest)
    assert not (tmp_path / "architecture.md").exists()


@pytest.mark.parametrize("path", ["tasks.md", "BACKLOG.md", "docs/project/backlog.md"])
def test_does_not_start_a_second_backlog(tmp_path, draft, path):
    owner = tmp_path / path
    owner.parent.mkdir(parents=True, exist_ok=True)
    owner.write_text("work in progress")
    preview = documents(tmp_path, "none", draft)
    documents(tmp_path, "none", draft, preview["digest"])
    assert not (tmp_path / "request.md").exists()
    assert owner.read_text() == "work in progress"


def test_honors_registered_custom_links_even_when_missing(tmp_path, draft):
    manifest = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "sample", "kind": "software", "roots": ["."]},
            "specification": {
                "provider": "none",
                "required": False,
                "canonical_links": {"architecture": "design.md", "backlog": "work.md"},
            },
        }
    )
    plan = compile_plan(manifest, tmp_path)
    apply_plan(plan, plan.to_dict()["digest"])
    preview = documents(tmp_path, "none", draft)
    assert [file["path"] for file in preview["files"]] == ["brief.md"]


def test_one_task_requires_no_follow_ups(tmp_path):
    draft = Draft.model_validate({**_INPUT, "tasks": []})
    preview = documents(tmp_path, "none", draft)
    documents(tmp_path, "none", draft, preview["digest"])
    request = (tmp_path / "request.md").read_text()
    assert draft.first in request
    assert "- [ ]" not in request


def test_racing_owner_file_survives_and_partial_start_can_be_repreviewed(
    tmp_path, draft, monkeypatch
):
    from alveo.bootstrap import project

    publish = project.rename_no_replace

    def publish_after_owner(src_fd, source, dst_fd, target):
        if target == "architecture.md":
            (tmp_path / target).write_text("owner design")
        return publish(src_fd, source, dst_fd, target)

    monkeypatch.setattr(project, "rename_no_replace", publish_after_owner)
    preview = documents(tmp_path, "none", draft)
    with pytest.raises(BootstrapError, match="brief.md.*preview"):
        documents(tmp_path, "none", draft, preview["digest"])
    assert not (tmp_path / "request.md").exists()
    retry = documents(tmp_path, "none", draft)
    documents(tmp_path, "none", draft, retry["digest"])
    assert (tmp_path / "architecture.md").read_text() == "owner design"
    assert draft.first in (tmp_path / "request.md").read_text()
    assert not list(tmp_path.glob(".*.tmp"))


def test_revalidates_mutable_followups_before_preview(tmp_path, draft):
    draft.tasks.append("password=secret-example")
    with pytest.raises(ValueError):
        documents(tmp_path, "none", draft)
    assert not list(tmp_path.iterdir())


def test_provider_artifacts_discovered_after_preview_block_none(tmp_path, draft):
    preview = documents(tmp_path, "none", draft)
    feature = tmp_path / "specs" / "001-calendar"
    feature.mkdir(parents=True)
    (feature / "tasks.md").write_bytes(b"owner")
    with pytest.raises(BootstrapError, match="provider"):
        documents(tmp_path, "none", draft, preview["digest"])
    assert {file.name for file in tmp_path.iterdir()} == {"specs"}


@pytest.mark.parametrize("directory", ["docs", "docs/project"])
def test_respects_existing_design_and_work_files(tmp_path, draft, directory):
    base = tmp_path / directory
    base.mkdir(parents=True)
    (base / "architecture.md").write_text("current design")
    (base / "tasks.md").write_text("owner backlog")
    preview = documents(tmp_path, "none", draft)
    assert [file["path"] for file in preview["files"]] == ["brief.md"]


def test_private_owner_required_in_preview_before_partial_start(tmp_path, draft):
    tmp_path.chmod(0o777)
    with pytest.raises(BootstrapError, match="owner"):
        documents(tmp_path, "none", draft)
    assert not list(tmp_path.iterdir())


def test_stop_if_document_disappears_during_publication(tmp_path, draft, monkeypatch):
    from alveo.bootstrap import project

    publish = project.rename_no_replace

    def publish_then_remove(src_fd, source, dst_fd, target):
        publish(src_fd, source, dst_fd, target)
        if target == "brief.md":
            (tmp_path / target).unlink()

    monkeypatch.setattr(project, "rename_no_replace", publish_then_remove)
    preview = documents(tmp_path, "none", draft)
    with pytest.raises(BootstrapError, match="preview"):
        documents(tmp_path, "none", draft, preview["digest"])
    assert not list(tmp_path.iterdir())


def test_default_registration_does_not_invalidate_document_review(tmp_path, draft):
    preview = documents(tmp_path, "none", draft)
    manifest = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "sample", "kind": "software", "roots": ["."]},
            "specification": {"provider": "none", "required": False},
        }
    )
    plan = compile_plan(manifest, tmp_path)
    apply_plan(plan, plan.to_dict()["digest"])
    assert documents(tmp_path, "none", draft, preview["digest"])["changed"]
    assert draft.first in (tmp_path / "request.md").read_text()


def test_first_assignment_does_not_repeat_in_follow_up_list(tmp_path):
    draft = Draft.model_validate({**_INPUT, "tasks": [_INPUT["first"], *_INPUT["tasks"]]})
    preview = documents(tmp_path, "none", draft)
    request = next(file for file in preview["files"] if file["path"] == "request.md")
    assert request["content"].count(draft.first) == 1


def test_uninspectable_provider_cannot_be_bypassed_by_none(tmp_path, draft):
    (tmp_path / ".specify").symlink_to(tmp_path / "missing")
    with pytest.raises(BootstrapError, match="provider"):
        documents(tmp_path, "none", draft)


def test_standalone_request_must_fit_the_chat_in_utf8(tmp_path):
    draft = Draft.model_validate({**_INPUT, "first": "Я" * 4000, "tasks": []})
    with pytest.raises(BootstrapError, match="Shorten"):
        documents(tmp_path, "none", draft)
    assert not list(tmp_path.iterdir())
