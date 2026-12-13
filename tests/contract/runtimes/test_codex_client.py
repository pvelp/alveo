"""Operator transport tests use disposable local executables and synthetic login metadata."""

import os
import sys
import time
from hashlib import sha256
from pathlib import Path

import pytest
from runtime_clients import worker as worker


def test_offline_probe_and_private_consent(worker):
    from alveo.providers.runtimes.codex_client import probe

    assert probe(worker.binary) == {
        "client": "codex",
        "version": "0.175.0",
        "binary_sha256": sha256(worker.binary.read_bytes()).hexdigest(),
        "authenticated": False,
        "task_sent": False,
    }
    pins = worker.identity()
    assert pins == worker.identity()
    assert pins["boundary_sha256"] == sha256(b"deny marker").hexdigest()
    assert str(worker.home) not in str(pins)
    assert "synthetic-login" not in str(pins)
    assert not (worker.home.parent / "sent").exists()


@pytest.mark.parametrize("prompt", ["proposed", "blocked"])
def test_isolated_transfer_returns_validated_review_only(worker, prompt):
    assert worker.send(prompt.encode(), worker.identity(), current=lambda: None) == {
        "status": prompt,
        "answer": "answer",
        "input_tokens": "11",
        "output_tokens": "5",
    }
    assert not Path((worker.home.parent / "sent").read_text()).exists()


@pytest.mark.parametrize(
    "change",
    [
        "binary",
        "boundary",
        "login",
        "symlink",
        "ambient",
        "perms",
        "config",
        "no-denial",
        "unrelated",
        "readable",
        "changed",
    ],
)
def test_changed_or_unisolated_worker_receives_no_prompt(worker, change, monkeypatch):
    pins = worker.identity()
    auth = worker.home / ".codex" / "auth.json"
    match change:
        case "binary":
            worker.binary.write_text("#!/bin/sh\nexit 0")
        case "boundary":
            worker.boundary.write_text("changed")
        case "login":
            auth.rename(auth.with_suffix(".old"))
            auth.write_text("synthetic-login")
            auth.chmod(0o600)
            auth.with_suffix(".old").unlink()
            assert worker.identity()["worker_sha256"] != pins["worker_sha256"]
        case "symlink":
            auth.rename(worker.home.parent / "other")
            auth.symlink_to(worker.home.parent / "other")
        case "ambient":
            monkeypatch.setenv("HOME", str(worker.home))
        case "perms":
            auth.chmod(0o644)
        case "config":
            (auth.parent / "config.toml").touch()
        case "no-denial" | "changed" | "unrelated" | "readable":
            (worker.home.parent / change).touch()
    with pytest.raises(ValueError):
        worker.send(b"proposed", pins, current=lambda: None)
    assert not (worker.home.parent / "sent").exists()


@pytest.mark.parametrize("prompt", [b"bad", b"truncated", b"oversized", b"failed"])
def test_rejects_malformed_failed_and_overflowing_process(worker, prompt):
    with pytest.raises(ValueError) as error:
        worker.send(prompt, worker.identity(), current=lambda: None)
    assert "private diagnostics" not in str(error.value)
    assert not Path((worker.home.parent / "sent").read_text()).exists()


@pytest.mark.parametrize(
    "prompt",
    [b"", b"api_key=xyz", b"\xff", b"x" * (1024 * 1024 + 1)],
    ids=["blank", "secret", "encoding", "size"],
)
def test_unsuitable_task_never_sent(worker, prompt):
    with pytest.raises(ValueError):
        worker.send(prompt, worker.identity(), current=lambda: None)
    assert not (worker.home.parent / "sent").exists()


def test_unknown_binary_not_executed(worker):
    from alveo.providers.runtimes.codex_client import probe

    target = worker.home.parent / "ran"
    worker.binary.write_text(f"#!/bin/sh\ntouch '{target}'\n")
    with pytest.raises(ValueError):
        probe(worker.binary)
    assert not target.exists()


def test_revocation_after_boundary_check_blocks_disclosure(worker):
    root = worker.home.parent
    checks = []

    def revoked():
        assert any(root.glob("*/private-sibling"))
        checks.append("revoked")
        raise PermissionError("private grant details")

    with pytest.raises(ValueError) as error:
        worker.send(b"proposed", worker.identity(), current=revoked)
    assert checks == ["revoked"]
    assert "private grant details" not in str(error.value)
    assert not (root / "sent").exists()


def test_hashing_binary_allows_access_time_update(worker):
    from alveo.providers.runtimes.codex_client import probe

    os.utime(worker.binary, (0, worker.binary.stat().st_mtime))
    assert probe(worker.binary)["version"] == "0.175.0"


@pytest.mark.parametrize("kind", ["relative", "link", "missing", "unsafe-parent", "nonexec"])
def test_reject_unsafe_executable_paths(worker, kind, monkeypatch):
    from alveo.providers.runtimes.codex_client import probe

    binary = worker.binary
    match kind:
        case "relative":
            monkeypatch.chdir(binary.parent)
            binary = Path(binary.name)
        case "link":
            binary = binary.with_suffix(".link")
            binary.symlink_to(worker.binary)
        case "missing":
            binary = binary.with_suffix(".missing")
        case "unsafe-parent":
            binary.parent.chmod(0o777)
        case "nonexec":
            binary.chmod(0o600)
    with pytest.raises(ValueError):
        probe(binary)


def test_output_limit_is_enforced_even_for_non_json_processes(tmp_path):
    from alveo.providers.runtimes.codex_client import _run

    with pytest.raises(ValueError):
        _run(
            (sys.executable, "-c", "print('x' * 1048576)"),
            tmp_path,
            {"PATH": "/bin:/usr/bin"},
            b"",
            time.monotonic() + 5,
        )


def test_timeout_stops_descendants(tmp_path):
    from alveo.providers.runtimes.codex_client import _run

    marker = tmp_path / "leftover"
    with pytest.raises(ValueError):
        _run(
            ("/bin/sh", "-c", "(sleep 0.4 && touch leftover) & wait"),
            tmp_path,
            {"PATH": "/bin:/usr/bin"},
            b"",
            time.monotonic() + 0.15,
        )
    time.sleep(0.5)
    assert not marker.exists()
