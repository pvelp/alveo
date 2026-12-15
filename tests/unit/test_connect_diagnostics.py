"""Use disposable clients to verify read-only chat connection checks."""

import json

import pytest
from runtime_clients import AGENT, TOKEN
from runtime_clients import app as app
from runtime_clients import listener as listener
from runtime_clients import worker as worker

from alveo.cli import runtimes


@pytest.mark.parametrize(
    ("response", "session", "count"),
    [
        ([AGENT, {"id": "second", "name": "Private Name"}], "available", 2),
        ([], "empty", 0),
        ([AGENT, AGENT], "unavailable", None),
    ],
)
def test_connection_counts_only_valid_recipients(
    listener, monkeypatch, tmp_path, response, session, count
):
    monkeypatch.setenv("PATH", str(tmp_path))
    listener.replies["/v1/agents"] = (200, response)
    report = runtimes.connection_diagnostics()
    bot = report["openbot-desktop"]
    assert bot["supported"] is True
    assert bot["session"] == session
    assert bot["agent_count"] == count
    assert "agents" not in bot
    assert report["task_sent"] is False
    assert report["codex"]["installed"] is False
    assert listener.calls == [("GET", "/v1/agents", None)]
    output = json.dumps(report, ensure_ascii=False)
    for private in (AGENT["name"], AGENT["id"], "Private Name", TOKEN, listener.endpoint):
        assert private not in output


def test_missing_session_keeps_pinned_codex_and_local_checks_available(
    app, worker, monkeypatch, tmp_path
):
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    report = runtimes.connection_diagnostics(worker.binary)
    assert report["tool_discovery"]["codex"]["status"] == "missing"
    assert report["sqlite"]["concurrent_wal_version_check"] in ("pass", "unverified")
    assert report["codex"]["supported"] is True
    assert report["codex"]["authenticated"] is False
    assert report["codex"]["authentication_checked"] is False
    assert report["codex_ui"] == "not-checked"
    assert report["runtime_execution"]["status"] == "unavailable"
    assert report["openbot-desktop"]["session"] == "unavailable"
    assert report["openbot-desktop"]["agent_count"] is None
    assert str(tmp_path) not in json.dumps(report)
    assert not (tmp_path / "sent").exists()


def test_untrusted_path_and_unsupported_desktop_do_not_launch_or_query(
    app, listener, worker, monkeypatch, tmp_path
):
    app.cli.write_bytes(b"unexpected build")
    marker = tmp_path / "launched"
    worker.binary.write_text(f'#!/bin/sh\n: > "{marker}"\n')
    monkeypatch.setenv("PATH", str(tmp_path))
    report = runtimes.connection_diagnostics()
    assert report["tool_discovery"]["codex"]["status"] == "found_on_path"
    assert report["codex"]["installed"] is True
    assert report["codex"]["supported"] is False
    assert report["openbot-desktop"]["session"] == "unsupported"
    assert report["openbot-desktop"]["agent_count"] is None
    assert not marker.exists()
    assert not listener.calls


def test_missing_explicit_binary_never_falls_back_to_path(app, worker, monkeypatch, tmp_path):
    app.plist.unlink()
    monkeypatch.setenv("PATH", str(tmp_path))
    report = runtimes.connection_diagnostics(tmp_path / "absent")
    assert report["tool_discovery"]["codex"]["status"] == "found_on_path"
    assert report["codex"]["installed"] is False
    assert report["codex"]["supported"] is False
    assert report["openbot-desktop"]["installed"] is False
    assert report["openbot-desktop"]["session"] == "unsupported"
