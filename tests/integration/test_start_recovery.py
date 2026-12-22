"""Startup recovery stays local unless the exact pinned downloads were approved."""

import json
import os
from pathlib import Path

import pytest

from alveo.bootstrap.start import StartRequest, start
from alveo.bootstrap.start_environment import ToolInspectionError
from alveo.providers.runtimes import testbox, web_tools


@pytest.fixture
def project(tmp_path, monkeypatch):
    root, store = tmp_path / "source", tmp_path / "private"
    root.mkdir()
    (root / "pyproject.toml").write_text('[project]\nname="one"')

    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected Docker or network access")

    monkeypatch.setattr(web_tools, "_docker", forbidden)
    monkeypatch.setattr(web_tools, "_download", forbidden)
    monkeypatch.setattr(testbox, "_run", forbidden)
    return root, store


def test_unusable_git_stops_before_docker_and_never_switches_explicit_profile(project, monkeypatch):
    root, store = project
    access = os.access
    monkeypatch.setattr(
        os,
        "access",
        lambda path, *a, **kw: (
            False if Path(path) == Path("/usr/bin/git") else access(path, *a, **kw)
        ),
    )
    plan = start(root, store, StartRequest(idea="Improve search"), chat=True)
    prep = plan["preparation"]
    assert prep["state"] == "unavailable" and "Git" in prep["detail"]
    assert prep["recovery"] == "continue-without-runner"
    assert not plan["environment"]["profile"] and not prep["runner_ready"]
    with pytest.raises(ToolInspectionError, match="Git"):
        start(root, store, StartRequest(idea="Improve search", profile="unittest"), chat=True)
    assert not store.exists()


def test_offline_preview_requires_new_approval_and_never_downloads(project, monkeypatch):
    root, store = project
    monkeypatch.setattr(web_tools, "_present", lambda image: False)
    plan = start(root, store, StartRequest(idea="Improve search"), chat=True)
    prep = plan["preparation"]
    assert prep["recovery"] == "review-pinned-downloads" and prep["downloads"] == 1
    assert prep["offline_override"] == {"profile": None}
    offline = StartRequest(idea="Improve search", **prep["offline_override"])
    with pytest.raises(ValueError, match="Startup changed"):
        start(root, store, offline, plan["digest"], chat=True)
    assert not store.exists()
    revised = start(root, store, offline, chat=True)
    ready = start(root, store, offline, revised["digest"], chat=True)
    assert ready["preparation"]["state"] == "skipped"
    assert not ready["preparation"]["runner_ready"] and not ready["task_sent"]


def test_stale_local_image_does_not_authorize_pull(project, monkeypatch):
    root, store = project
    request = StartRequest(idea="Improve search")
    monkeypatch.setattr(web_tools, "_present", lambda image: True)
    preview = start(root, store, request, chat=True)
    assert preview["preparation"]["recovery"] == "verify-local"
    assert not preview["preparation"]["offline_override"]
    monkeypatch.setattr(web_tools, "_present", lambda image: False)
    with pytest.raises(ValueError, match="Startup changed"):
        start(root, store, request, preview["digest"], chat=True)
    assert not store.exists()
    monkeypatch.setattr(web_tools, "_present", lambda image: True)
    monkeypatch.setattr(testbox, "_run", lambda *args: (0, b"sha256:" + b"a" * 64 + b"\n", b""))
    monkeypatch.setattr(testbox, "_docker", lambda: "/usr/bin/docker")
    ready = start(root, store, request, preview["digest"], chat=True)
    assert ready["preparation"]["runner_ready"] and not ready["preparation"]["recovery"]
    assert not ready["preparation"]["tests_run"]


def test_unverified_cache_is_preserved_and_distinguished_from_docker(project):
    root, store = project
    (root / "pyproject.toml").unlink()
    (root / "index.html").write_text("<html></html>")
    store.mkdir(mode=0o700)
    archive = store / web_tools.PACKAGES[0].file
    archive.write_bytes(b"private stale archive")
    archive.chmod(0o600)
    plan = start(root, store, StartRequest(idea="Improve search"), chat=True)
    prep = plan["preparation"]
    assert "cache" in prep["detail"] and "Docker" not in prep["detail"]
    assert prep["recovery"] == "continue-without-runner" and not prep["downloads"]
    assert "private stale archive" not in json.dumps(prep)
    assert archive.read_bytes() == b"private stale archive"
    assert list(store.iterdir()) == [archive]


def test_inaccessible_git_does_not_expose_os_diagnostic(project, monkeypatch):
    root, store = project
    is_file = Path.is_file

    def inaccessible(path):
        if path == Path("/usr/bin/git"):
            raise PermissionError("private diagnostic")
        return is_file(path)

    monkeypatch.setattr(Path, "is_file", inaccessible)
    plan = start(root, store, StartRequest(idea="Improve search"), chat=True)
    assert "private diagnostic" not in json.dumps(plan)
    assert "Git" in plan["preparation"]["detail"] and not store.exists()


def test_interrupted_download_can_resume_offline_after_fresh_preview(project, monkeypatch):
    root, store = project

    def offline(*args):
        raise OSError("private network diagnostic")

    monkeypatch.setattr(web_tools, "_present", lambda image: False)
    monkeypatch.setattr(web_tools, "_pull", offline)
    request = StartRequest(idea="Improve search")
    preview = start(root, store, request, chat=True)
    with pytest.raises(ValueError, match="Startup interrupted") as failure:
        start(root, store, request, preview["digest"], chat=True)
    assert "private network diagnostic" not in str(failure.value)
    assert "offline" in str(failure.value)
    assert not (root / ".alveo").exists()
    offline_request = StartRequest(idea=request.idea, profile=None)
    retry = start(root, store, offline_request, chat=True)
    assert retry["environment"]["operation"] == "reuse"
    assert retry["preparation"]["state"] == "skipped"


def test_unsupported_next_architecture_is_not_misdiagnosed_as_cache_damage(project, monkeypatch):
    root, store = project
    (root / "pyproject.toml").unlink()
    (root / "package.json").write_text('{"dependencies":{"next":"1"}}')
    store.mkdir(mode=0o700)
    monkeypatch.setattr(web_tools.platform, "machine", lambda: "unsupported")
    prep = start(root, store, StartRequest(idea="Improve search"), chat=True)["preparation"]
    assert prep["recovery"] == "continue-without-runner"
    assert "architecture" in prep["detail"] and "cache" not in prep["detail"]
    assert not list(store.iterdir())
