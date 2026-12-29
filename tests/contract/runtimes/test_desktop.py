"""Disposable Nightly Labs Local scripts listener. Never use an operator's credentials."""

import json
import os
import plistlib
import threading
import time

import pytest
from runtime_clients import AGENT, DELIVERY, ROUTE, TOKEN
from runtime_clients import app as app
from runtime_clients import listener as listener

from alveo.providers.runtimes import desktop


def test_offline_probe_excludes_wrong_client_version_or_script(app, monkeypatch):
    monkeypatch.setattr(desktop, "_home", lambda: pytest.fail("probe accessed native auth"))
    assert desktop.probe() == {
        "installed": True,
        "supported": True,
        "version": "0.88.0",
        "cli_sha256": app.digest,
    }
    app.plist.write_bytes(plistlib.dumps({**app.metadata, "CFBundleShortVersionString": "0.89.0"}))
    assert desktop.probe()["version"] == "0.89.0"
    assert not desktop.probe()["supported"]
    app.plist.write_bytes(plistlib.dumps(app.metadata))
    app.cli.write_text("changed")
    assert not desktop.probe()["supported"]
    app.plist.write_bytes(b'<?xml version="1.0"?><plist><')
    assert not desktop.probe()["supported"]
    app.plist.unlink()
    assert not desktop.probe()["installed"]


def test_exact_agent_one_post_and_read_only_status(listener):
    client = listener.client
    assert client.agents() == [AGENT]
    with pytest.raises(ValueError):
        client.identity(AGENT["name"])
    pins = client.identity("r_1")
    assert pins["agent_id"] == "r_1" and pins["agent_name"] == AGENT["name"]
    assert pins["endpoint"] == listener.endpoint
    assert len(pins["session_sha256"]) == 64 and TOKEN not in repr(pins)
    text = "Оценить макет.\n"
    assert client.send("r_1", text.encode(), "k", pins, current=lambda: None) == {
        "delivery_id": "d-42",
        "status": "queued",
    }
    pending = listener.replies[ROUTE + "/pending"][1]
    assert client.status("r_1", "d-42", pins)["status"] == "running"
    for field in pending:
        pending[field] = [{"private": "decision"}]
        assert client.status("r_1", "d-42", pins) == {
            "delivery_id": "d-42",
            "status": "needs-person",
        }
        pending[field] = []
    delivery = listener.replies[ROUTE + "/deliveries/d-42"][1]
    delivery.update(status="completed", answer="Reviewed.", error="sensitive")
    assert client.status("r_1", "d-42", pins) == {
        "delivery_id": "d-42",
        "status": "completed",
        "answer": "Reviewed.",
    }
    assert listener.calls[-1][1] == ROUTE + "/deliveries/d-42"
    assert [call for call in listener.calls if call[0] != "GET"] == [
        ("POST", ROUTE + "/messages", {"text": text, "clientMessageId": "k"})
    ]


@pytest.mark.parametrize("change", ["name", "token", "cli", "duplicate", "midflight"])
def test_changed_recipient_or_client_prevents_dispatch(listener, app, change):
    pins = listener.client.identity("r_1")
    if change == "name":
        listener.replies["/v1/agents"] = (200, [{**AGENT, "name": "replacement"}])
    if change == "duplicate":
        listener.replies["/v1/agents"] = (200, [AGENT, AGENT])
    if change == "cli":
        app.cli.write_bytes(b"new")
    if change == "token":
        (app.directory / "token").write_text("B" * 42 + "A")
    if change == "midflight":

        def rotate():
            (app.directory / "token").write_text("B" * 42 + "A")
            return [AGENT]

        listener.replies["/v1/agents"] = (200, rotate)
    with pytest.raises(ValueError):
        listener.client.send("r_1", b"Task", "k", pins, current=lambda: None)
    assert all(call[0] == "GET" for call in listener.calls)
    if change in ("cli", "token"):
        assert len(listener.calls) == 1


@pytest.mark.parametrize(
    "change", ["permissions", "token", "url", "link", "hardlink", "parent", "writable_ancestor"]
)
def test_private_owner_only_unlinked_session_files(listener, change):
    root = listener.directory
    token = root / "token"
    if change == "permissions":
        root.chmod(0o755)
    elif change in ("token", "url"):
        (root / change).chmod(0o640)
    elif change == "link":
        token.rename(root / "elsewhere")
        token.symlink_to(root / "elsewhere")
    elif change == "hardlink":
        os.link(token, root / "elsewhere")
    elif change == "writable_ancestor":
        root.parents[1].chmod(0o777)
    else:
        elsewhere = root.parent.rename(root.parent.with_name("elsewhere"))
        root.parent.symlink_to(elsewhere)
    with pytest.raises(ValueError):
        listener.client.agents()
    assert listener.calls == []


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:1234",
        "http://127.0.0.1:1234/",
        "https://127.0.0.1:1234",
        "http://127.0.0.1:1234@example.org",
        "http://127.0.0.1:0",
        "http://127.0.0.1:65536",
    ],
)
def test_reject_other_origins_before_connecting(listener, url, monkeypatch):
    (listener.directory / "url").write_text(url)
    monkeypatch.setattr(desktop, "HTTPConnection", lambda *a, **k: pytest.fail("connected"))
    with pytest.raises(ValueError):
        listener.client.agents()


@pytest.mark.parametrize(
    "code,value",
    [
        (0, None),
        (307, {}),
        (401, {"error": TOKEN}),
        (500, {"error": "private"}),
        (202, {"messageId": "m", "deliveries": [{**DELIVERY, "recipientAgentId": "other"}]}),
        (202, {"messageId": "m", "deliveries": [{**DELIVERY, "messageId": "other"}]}),
        (202, {"messageId": "m", "deliveries": [{**DELIVERY, "id": "sk-test123456789"}]}),
        (202, {"messageId": "m", "deliveries": [DELIVERY, DELIVERY]}),
        (202, {"messageId": "m", "deliveries": [{**DELIVERY, "id": "../x"}]}),
        (202, {"messageId": "m", "deliveries": [{**DELIVERY, "status": "invented"}]}),
        (
            202,
            b'{"messageId":"m","messageId":"n","deliveries":['
            + json.dumps(DELIVERY).encode()
            + b"]}",
        ),
        (202, b"[" * 2000),
        (
            202,
            json.dumps({"messageId": "m", "deliveries": [DELIVERY], "extra": "x" * 70000}).encode(),
        ),
    ],
    ids=lambda x: "bytes" if isinstance(x, bytes) else None,
)
def test_no_retry_redirect_or_raw_error(listener, code, value):
    pins = listener.client.identity("r_1")
    listener.replies[ROUTE + "/messages"] = (code, value)
    with pytest.raises(ValueError) as error:
        listener.client.send("r_1", b"Task", "k", pins, current=lambda: None)
    assert TOKEN not in str(error.value) and "private" not in str(error.value)
    assert [c[0] for c in listener.calls] == ["GET", "GET", "POST"]


@pytest.mark.parametrize(
    "changes",
    [
        {"id": "another"},
        {"status": "unknown"},
        {"recipientAgentId": "another"},
        {"answer": "secret=abc"},
        {"answer": TOKEN},
        {"answer": "x" * 8193},
    ],
)
def test_reject_foreign_or_unsafe_results(listener, changes):
    pins = listener.client.identity("r_1")
    listener.replies[ROUTE + "/deliveries/d-42"] = (
        200,
        {"id": "d-42", "status": "completed", **changes},
    )
    with pytest.raises(ValueError):
        listener.client.status("r_1", "d-42", pins)


def test_validate_exact_json_request_before_claim():
    desktop.validate_prompt("Проверить".encode(), "abc")
    for prompt in (b"\xff", b" ", b'xxxxx"' * 5000, b"x" * 32768):
        with pytest.raises(ValueError):
            desktop.validate_prompt(prompt, "abc")


@pytest.mark.parametrize("status", ["failed", "cancelled", "interrupted"])
def test_unsuccessful_terminal_status_omits_diagnostics_and_answer(listener, status):
    pins = listener.client.identity("r_1")
    listener.replies[ROUTE + "/deliveries/d-42"][1].update(
        status=status, answer="partial", error="sensitive"
    )
    assert listener.client.status("r_1", "d-42", pins) == {
        "delivery_id": "d-42",
        "status": status,
    }


def test_stalled_listener_times_out_without_replaying_post(listener, monkeypatch):
    pins = listener.client.identity("r_1")
    start = time.monotonic()
    release = threading.Event()
    listener.replies[ROUTE + "/messages"] = (0, lambda: release.wait(2))
    monkeypatch.setattr(desktop, "_TIMEOUT", 0.1)
    try:
        with pytest.raises(ValueError):
            listener.client.send("r_1", b"Task", "k", pins, current=lambda: None)
        assert [c[0] for c in listener.calls] == ["GET", "GET", "POST"]
        assert time.monotonic() - start < 1
    finally:
        release.set()


def test_revocation_after_agent_check_stops_disclosure(listener):
    pins = listener.client.identity("r_1")

    def revoked():
        assert [c[0] for c in listener.calls] == ["GET", "GET"]
        raise PermissionError("revoked")

    with pytest.raises(PermissionError, match="revoked"):
        listener.client.send("r_1", b"Task", "k", pins, current=revoked)
    assert [c[0] for c in listener.calls] == ["GET", "GET"]


def test_desktop_update_invalidates_approval_even_for_same_script(app, listener):
    pins = listener.client.identity(AGENT["id"])

    def update(version):
        metadata = {
            **app.metadata,
            "CFBundleShortVersionString": version,
            "CFBundleVersion": version,
        }
        app.plist.write_bytes(plistlib.dumps(metadata))

    update("0.89.0")
    assert desktop.probe()["supported"]
    current = listener.client.identity(AGENT["id"])
    assert current["version"] == "0.89.0" and pins["version"] == "0.88.0"
    with pytest.raises(ValueError):
        listener.client.send(AGENT["id"], b"Hello", "old", pins, current=lambda: None)
    assert not any(method == "POST" for method, *_ in listener.calls)
    listener.client.send(AGENT["id"], b"Hello", "new", current, current=lambda: None)
    assert sum(method == "POST" for method, *_ in listener.calls) == 1
    update("0.90.0")
    assert not desktop.probe()["supported"]


def _version(app, version):
    app.plist.write_bytes(
        plistlib.dumps(
            {
                **app.metadata,
                "CFBundleShortVersionString": version,
                "CFBundleVersion": version,
            }
        )
    )


@pytest.mark.parametrize("version_pin", ["0.92.0", "0.95.0", "0.96.5"])
def test_pinned_requires_matching_client_and_invalidates_older_session(app, listener, version_pin):
    from hashlib import sha256

    old = listener.client.identity("r_1")
    _version(app, version_pin)
    assert not desktop.probe()["supported"]
    app.cli.write_bytes(
        b"synthetic 0.92 client" if version_pin == "0.92.0" else b"synthetic 0.95 client"
    )
    digest = sha256(app.cli.read_bytes()).hexdigest()
    assert desktop.probe() == {
        "installed": True,
        "supported": True,
        "version": version_pin,
        "cli_sha256": digest,
    }
    current = listener.client.identity("r_1")
    assert current["version"] == version_pin and current["cli_sha256"] == digest
    with pytest.raises(ValueError):
        listener.client.send("r_1", b"Task", "k", old, current=lambda: None)
    for version in ("0.88.0", "0.89.0", "0.91.0", "0.92.1"):
        _version(app, version)
        assert not desktop.probe()["supported"]
    _version(app, version_pin)
    app.cli.write_bytes(b"altered client")
    with pytest.raises(ValueError):
        listener.client.send("r_1", b"Task", "k", current, current=lambda: None)
    assert all(method == "GET" for method, *_ in listener.calls)


@pytest.mark.parametrize("version_pin", ["0.92.0", "0.95.0", "0.96.5"])
def test_pinned_starting_stays_pending_without_resending(app, listener, version_pin):
    delivery = listener.replies[ROUTE + "/deliveries/d-42"][1]
    delivery["status"] = "starting"
    old = listener.client.identity("r_1")
    with pytest.raises(ValueError):
        listener.client.status("r_1", "d-42", old)
    _version(app, version_pin)
    app.cli.write_bytes(
        b"synthetic 0.92 client" if version_pin == "0.92.0" else b"synthetic 0.95 client"
    )
    current = listener.client.identity("r_1")
    listener.replies[ROUTE + "/messages"] = (
        202,
        {"messageId": "m", "deliveries": [{**DELIVERY, "status": "starting"}]},
    )
    receipt = {"delivery_id": "d-42", "status": "queued"}
    assert listener.client.send("r_1", b"Task", "k", current, current=lambda: None) == receipt
    assert listener.client.receipt("r_1", "d-42", current) == receipt
    assert listener.client.status_code("r_1", "d-42", current) == receipt
    listener.replies[ROUTE + "/pending"][1]["approvals"] = [{"private": "decision"}]
    assert listener.client.status("r_1", "d-42", current)["status"] == "needs-person"
    delivery.update(status="completed", answer="Reviewed.")
    assert listener.client.status("r_1", "d-42", current)["answer"] == "Reviewed."
    assert sum(method == "POST" for method, *_ in listener.calls) == 1


def test_095_release_pin():
    assert desktop._CLI_SHA256.get("0.96.5") == desktop._CLI_SHA256.get("0.95.0")
    assert desktop._CLI_SHA256.get("0.95.0") == (
        "b7322049a76f0232b42da45eb2575c491be869417e808e2f04db93f32b6332fd"
    )


def test_patch_upgrade_needs_new_approval_even_for_identical_cli(app, listener):
    app.cli.write_bytes(b"synthetic 0.95 client")
    _version(app, "0.95.0")
    previous = listener.client.identity("r_1")
    _version(app, "0.96.5")
    assert desktop.probe()["supported"]
    with pytest.raises(ValueError):
        listener.client.send("r_1", b"Task", "k", previous, current=lambda: None)
    assert all(c[0] == "GET" for c in listener.calls)
