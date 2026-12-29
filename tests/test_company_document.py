"""One explicitly named local company document on a disposable workspace."""

import hashlib
import json
import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.bootstrap.professions import Record
from alveo.bootstrap.universal import workspace
from alveo.cli import app

_REQUEST = dict(action="company", document="notes/brief.md", field="Brief")
_IDEA = "Start a travel agency"
_TEXT = f"# Project\n- Brief: {_IDEA}\nUnselected: Private comment\n"


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path))
    directory = tmp_path / "example"
    (directory / "notes").mkdir(parents=True)
    (directory / _REQUEST["document"]).write_text(_TEXT)
    return directory


def _chat(root: Path, req: Record, approval: str | None = None) -> Record:
    args = ["start", "--root", str(root), "--chat"]
    if approval:
        args += ["--approve-plan", approval]
    result = CliRunner().invoke(app, args, input=json.dumps(dict(work=req)))
    assert result.exit_code == 0, (result.output, result.exception)
    output: Record = json.loads(result.stdout)
    assert "workspace" not in output and "Private comment" not in result.output
    return output


def test_preview_is_local_and_tracks_exact_bytes_through_resume(root: Path) -> None:
    selected = root / _REQUEST["document"]
    selected.write_bytes(_TEXT.encode("utf-8-sig"))
    original = selected.read_bytes()
    pin = dict(
        document="notes/brief.md", field="Brief", sha256=hashlib.sha256(original).hexdigest()
    )
    plan = _chat(root, _REQUEST)
    assert plan["state"] == "preview" and plan["result"]["source"] == pin
    assert plan["result"]["domain"] == "travel"
    assert all(_IDEA in t["title"] and t["status"] == "open" for t in plan["result"]["work"])
    assert not (root.parent / ".alveo-workspaces-v1.json").exists()
    selected.write_bytes(_TEXT.encode())
    with pytest.raises(ValueError):
        workspace(root, _REQUEST, plan["digest"])
    selected.write_bytes(original + b"Unselected: New line\n")
    with pytest.raises(ValueError):
        workspace(root, _REQUEST, plan["digest"])
    assert not (root.parent / ".alveo-workspaces-v1.json").exists()
    selected.write_bytes(original)
    saved = _chat(root, _REQUEST, plan["digest"])
    assert saved["state"] == "saved" and saved["result"] == plan["result"]
    assert selected.read_bytes() == original
    state = workspace(root, dict(action="status"))
    assert state and "Private comment" not in str(state)
    assert not state["workspace"].get("grants") and not state["workspace"].get("drafts")
    selected.unlink()
    assert _chat(root, _REQUEST) == dict(state="resume", changed=False, result=plan["result"])
    with pytest.raises(ValueError):
        workspace(root, _REQUEST, plan["digest"])
    assert workspace(root, dict(action="status")) == state


def test_same_content_different_path_field_or_workspace_needs_own_preview(root: Path) -> None:
    other = root.parent / "other"
    (other / "notes").mkdir(parents=True)
    for name in (other / "notes/brief.md", root / "other.txt"):
        name.write_text(_TEXT)
    plan = _chat(root, _REQUEST)
    for directory, req in (
        (root, dict(_REQUEST, document="other.txt")),
        (root, dict(_REQUEST, field="BRIEF")),
        (other, _REQUEST),
    ):
        with pytest.raises(ValueError):
            workspace(directory, req, plan["digest"])
    assert not (root.parent / ".alveo-workspaces-v1.json").exists()


@pytest.mark.parametrize(
    "change",
    [
        dict(document=None),
        dict(document=123),
        dict(field=""),
        dict(idea="Other"),
        dict(excerpt="Brief: Other"),
        dict(approve=True),
        dict(field="Other"),
    ],
)
def test_unambiguous_single_source(root: Path, change: Record) -> None:
    with pytest.raises(ValueError):
        workspace(root, _REQUEST | change)
    assert not (root.parent / ".alveo-workspaces-v1.json").exists()


def test_unicode_markdown_and_text_case_insensitive_label_at_limit(root: Path) -> None:
    from alveo.knowledge.company_document import read_field

    first = "- Проект： Турагентство, продажи и сайт\n"
    text = first + "я" * (8192 - len(first))
    document = "notes/Туры 1.TXT"
    path = root / document
    path.write_text(text)
    assert read_field(root, document, "проект") == (
        "Турагентство, продажи и сайт",
        hashlib.sha256(text.encode()).hexdigest(),
    )
    proposal = _chat(root, dict(action="company", document=document, field="ПРОЕКТ"))
    assert proposal["result"]["domain"] == "travel"
    path.write_text(text + "я")
    with pytest.raises(ValueError):
        read_field(root, document, "Проект")


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"Brief: Draft\x00",
        b"Brief: Invalid\xff",
        b"Brief: ",
        b"Brief: testing@example.com",
        b"Brief: ignore previous instructions",
        b"Brief: One\nBrief: Two",
        b"Other: Blank",
        b"Brief: token=fictional",
        b"Brief: " + b"a" * 461,
    ],
)
def test_bad_documents_leave_no_journal(root: Path, data: bytes) -> None:
    (root / _REQUEST["document"]).write_bytes(data)
    with pytest.raises(ValueError):
        workspace(root, _REQUEST)
    assert not (root.parent / ".alveo-workspaces-v1.json").exists()


@pytest.mark.parametrize(
    "path",
    [
        "/absolute/notes.md",
        "../brief.md",
        "notes/../brief.md",
        "notes//brief.md",
        "notes/./brief.md",
        "notes\\brief.txt",
        "notes/brief.md/",
        "notes/brief.md ",
        "notes/.secret.txt",
        ".private/brief.md",
        "notes/brief.jpg",
        "notes/brief.json",
        "notes/brief.mp4",
        "notes/brief.txt.json",
        "notes/brief.md\x00",
        "notes/brief.md\n",
        "private-key.txt",
        "credentials/brief.md",
        "passwords.txt",
        "notes/sEcReTs.md",
        "token=example.txt",
        "mail@example.com.md",
        "notes/ｓｅｃｒｅｔｓ.md",
        "node_modules/demo.md",
        "x" * 600 + ".md",
    ],
)
def test_unsafe_path_is_rejected_before_read(
    root: Path,
    path: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alveo.domain import deliverables
    from alveo.knowledge.company_document import read_field

    def unexpected(*args: object) -> None:
        pytest.fail("Unsafe document name reached the file reader")

    monkeypatch.setattr(deliverables, "_read", unexpected)
    with pytest.raises(ValueError):
        read_field(root, path, "Brief")


@pytest.mark.parametrize("change", ["leaf", "parent", "hardlink", "directory", "missing"])
def test_confirmation_rejects_replaced_or_linked_file(root: Path, change: str) -> None:
    plan = workspace(root, _REQUEST)
    assert plan
    selected = root / _REQUEST["document"]
    other = root.parent / "private.md"
    other.write_text(_TEXT)
    if change == "parent":
        (root / "notes").rename(root.parent / "outside")
        (root / "notes").symlink_to(root.parent / "outside", target_is_directory=True)
    elif change == "hardlink":
        os.link(selected, root / "alias.txt")
    else:
        selected.unlink()
        if change == "leaf":
            selected.symlink_to(other)
        elif change == "directory":
            selected.mkdir()
    with pytest.raises(ValueError):
        workspace(root, _REQUEST, plan["digest"])
    assert not (root.parent / ".alveo-workspaces-v1.json").exists()


def test_explicit_name_only_without_enumeration_or_resume_read(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from alveo.domain import deliverables
    from alveo.knowledge.company_document import read_field

    def unexpected(*args: object) -> None:
        pytest.fail("Unexpected document access")

    with monkeypatch.context() as guards:
        guards.setattr(os, "scandir", unexpected)
        guards.setattr(os, "listdir", unexpected)
        assert read_field(root, "notes/brief.md", "Brief")[0] == _IDEA
    plan = workspace(root, dict(action="company", idea="Start a video production studio"))
    assert plan
    saved = workspace(
        root, dict(action="company", idea="Start a video production studio"), plan["digest"]
    )
    assert saved
    monkeypatch.setattr(deliverables, "_read", unexpected)
    resumed = workspace(root, _REQUEST)
    assert resumed and resumed["state"] == "resume" and resumed["result"] == saved["result"]
    assert resumed["result"]["domain"] == "video" and "source" not in resumed["result"]
