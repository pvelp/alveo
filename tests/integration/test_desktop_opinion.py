"""One reviewed disclosure after owner application. No live credentials."""

import json

import pytest
from runtime_clients import ROUTE
from runtime_clients import app as app
from runtime_clients import listener as listener
from test_chat_accept import invoke, ready
from test_chat_delivery import REQUEST
from typer.testing import CliRunner

from alveo.cli import app as cli
from alveo.providers.runtimes.desktop import Desktop


def opinion(p, *args, deny=False, agent="test-agent"):
    result = CliRunner().invoke(
        cli,
        [
            "team",
            "second-opinion",
            "--root",
            str(p[0]),
            "--store",
            str(p[1]),
            "--task",
            REQUEST,
            "--agent",
            agent,
            *args,
        ],
    )
    if deny:
        assert result.exit_code == 2 and "No such command" not in result.output
        return
    assert result.exit_code == 0, (result.output, result.exception)
    return json.loads(result.stdout)


@pytest.fixture
def accepted(tmp_path, monkeypatch):
    p, receipt = ready(tmp_path, monkeypatch)
    calls = []

    def identity(self, agent):
        return {
            "agent_id": agent,
            "agent_name": "Tester",
            "version": "0.92.0",
            "session_sha256": "a" * 64,
        }

    def send(self, agent, prompt, key, expected, *, current):
        current()
        calls.append((agent, prompt, key))
        return {"delivery_id": "review", "status": "queued"}

    monkeypatch.setattr(Desktop, "identity", identity)
    monkeypatch.setattr(Desktop, "send", send)
    opinion(p, deny=True)
    invoke(p, approval=invoke(p)["digest"])
    return p, receipt, calls


def test_exact_patch_one_delivery_and_advisory_receipt(accepted, monkeypatch):
    p, receipt, calls = accepted
    preview = opinion(p)
    assert not calls and preview["state"] == "preview"
    assert receipt["patch"] in preview["prompt"] and "test_app.py" not in preview["prompt"]
    assert str(p[0]) not in preview["prompt"] and "session_sha256" not in str(preview)
    grant = ("--approve-plan", preview["digest"])
    opinion(p, *grant, agent="other", deny=True)
    assert opinion(p, *grant)["state"] == "queued"
    assert calls[0][2] != preview["digest"]
    assert calls[0][1].decode() == preview["prompt"]
    opinion(p, *grant, deny=True)
    opinion(p, agent="other", deny=True)

    def status(self, agent, delivery_id, expected):
        assert agent == "test-agent" and delivery_id == "review"
        return {
            "delivery_id": delivery_id,
            "status": "completed",
            "answer": "Check an empty input.",
        }

    monkeypatch.setattr(Desktop, "status", status)
    answer = opinion(p, "--check")
    assert answer["state"] == "completed" and not answer["accepted"]
    assert answer["answer"] == "Check an empty input."
    monkeypatch.setattr(Desktop, "status", lambda *a: pytest.fail("re-read remote answer"))
    assert opinion(p, "--check") == answer and len(calls) == 1


@pytest.mark.parametrize("damage", ["source", "patch", "session", "lost", "lost-marker"])
def test_stale_or_interrupted_disclosure_does_not_repeat(accepted, monkeypatch, damage):
    p, receipt, calls = accepted
    grant = ("--approve-plan", opinion(p)["digest"])
    if damage == "source":
        (p[0] / "app.py").write_text("private change")
    elif damage == "patch":
        (p[1] / ("task-" + receipt["patch_sha256"] + ".md")).write_text("tampered")
    elif damage == "session":
        monkeypatch.setattr(
            Desktop,
            "identity",
            lambda self, agent: {
                "agent_id": agent,
                "agent_name": "Tester",
                "version": "0.92.0",
                "session_sha256": "b" * 64,
            },
        )
    else:

        def lost(*args, current):
            current()
            raise OSError("unknown")

        monkeypatch.setattr(Desktop, "send", lost)
        opinion(p, *grant, deny=True)
        if damage == "lost-marker":
            next(p[1].glob(".opinion-*")).unlink()
        else:
            assert opinion(p)["state"] == "reconcile"
        monkeypatch.setattr(Desktop, "send", lambda *a, **kw: pytest.fail("replayed"))
    opinion(p, *grant, deny=True)
    assert not calls


@pytest.mark.parametrize(
    "private",
    ["/Users/example/private", "/home/name/x", r"C:\Users\admin", "~/notes", "%2fUsers%2fexample"],
)
def test_prompt_rejects_host_paths(private):
    from pathlib import Path

    from alveo.orchestration.desktop_opinion import screen

    with pytest.raises(ValueError):
        screen("diff --git a/app.py b/app.py\n-# " + private, Path("/example"), Path("/journal"))


def test_baseline_drift_refuses_even_unchanged_patch(accepted):
    p, _, calls = accepted
    preview = opinion(p)
    (p[0] / "test_app.py").write_text("different tests")
    opinion(p, "--approve-plan", preview["digest"], deny=True)
    assert not calls


def test_local_scripts_posts_only_the_preview_once(tmp_path, monkeypatch, listener):
    p, _ = ready(tmp_path, monkeypatch)
    invoke(p, approval=invoke(p)["digest"])
    preview = opinion(p, agent="r_1")
    grant = ("--approve-plan", preview["digest"])
    assert opinion(p, *grant, agent="r_1")["state"] == "queued"
    opinion(p, *grant, agent="r_1", deny=True)
    listener.replies[ROUTE + "/deliveries/d-42"][1].update(status="completed", answer="Reviewed.")
    assert opinion(p, "--check", agent="r_1")["answer"] == "Reviewed."
    (body,) = [data for method, _, data in listener.calls if method == "POST"]
    assert body["text"] == preview["prompt"]
    assert body["clientMessageId"] != preview["digest"]


@pytest.mark.parametrize(
    "private",
    ["/Volumes/private/user", "$HOME/private", "C:/private/abc", "%252fUsers%252fexample"],
)
def test_prompt_rejects_other_host_roots(tmp_path, private):
    from alveo.orchestration.desktop_opinion import screen

    with pytest.raises(ValueError):
        screen("+# " + private, tmp_path, tmp_path)


def test_historical_pair_must_be_verified_together(tmp_path):
    from alveo.orchestration.desktop_opinion import _verify_checkout

    files = {"page.astro": "page", "a.md": "post", "b.md": "draft"}
    (tmp_path / "page.astro").write_text("page")
    assert _verify_checkout(tmp_path, "astro", files) == []
    (tmp_path / "a.md").write_text("post")
    with pytest.raises(ValueError):
        _verify_checkout(tmp_path, "astro", files)
    (tmp_path / "b.md").write_text("draft")
    assert _verify_checkout(tmp_path, "astro", files) == ["a.md", "b.md"]
    with pytest.raises(ValueError):
        _verify_checkout(tmp_path, "astro", {**files, "c.md": "other"})
