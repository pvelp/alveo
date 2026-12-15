"""One reviewed startup binds the private directory and exact tool downloads."""

import os

import pytest

from alveo.bootstrap.start_environment import environment
from alveo.providers.runtimes import web_tools


def test_private_journal_is_previewed_and_reused(tmp_path):
    root, store = tmp_path / "project", tmp_path / "journal"
    root.mkdir()
    plan = environment(root, store, None)
    assert plan["operation"] == "create" and not store.exists()
    with pytest.raises(ValueError):
        environment(root, store, None, "0" * 64)
    assert not store.exists()
    assert environment(root, store, None, plan["digest"])["prepared"]
    assert store.stat().st_mode & 0o777 == 0o700
    assert environment(root, store, None)["operation"] == "reuse"
    with pytest.raises(ValueError):
        environment(root, store, None, plan["digest"])


def test_refuse_project_nested_or_substituted_store(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    for path in [root, root / "store", tmp_path]:
        with pytest.raises(ValueError):
            environment(root, path, None)
    store = tmp_path / "private"
    store.mkdir(mode=0o700)
    plan = environment(root, store, None)
    store.rename(tmp_path / "old")
    store.mkdir(mode=0o700)
    with pytest.raises(ValueError):
        environment(root, store, None, plan["digest"])
    store.chmod(0o755)
    with pytest.raises(ValueError):
        environment(root, store, None)
    link = tmp_path / "link"
    os.symlink(tmp_path / "old", link)
    with pytest.raises(ValueError):
        environment(root, link, None)


def test_environment_requires_exact_current_tools(tmp_path, monkeypatch):
    root, store = tmp_path / "project", tmp_path / "journal"
    root.mkdir()
    monkeypatch.setattr(web_tools, "_present", lambda *a: False)
    monkeypatch.setattr(web_tools, "_download", lambda *a: pytest.fail("download"))
    plan = environment(root, store, "react")
    assert len(plan["tools"]["download"]) == 11 and not store.exists()
    monkeypatch.setattr(web_tools, "_present", lambda *a: True)
    with pytest.raises(ValueError):
        environment(root, store, "react", plan["digest"])
    assert not store.exists()


def test_environment_reports_missing_engine(tmp_path, monkeypatch):
    root, store = tmp_path / "project", tmp_path / "journal"
    root.mkdir()

    def missing(*args):
        raise ValueError("daemon unavailable")

    monkeypatch.setattr(web_tools, "_present", missing)
    with pytest.raises(ValueError, match="Docker"):
        environment(root, store, "next")
    assert not store.exists()
