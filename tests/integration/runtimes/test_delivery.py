"""Exercise the actual operator command and journal with observable transport boundaries."""

import hashlib
import json

import pytest
from runtime_clients import ROUTE
from runtime_clients import app as app
from runtime_clients import listener as listener
from runtime_clients import worker as worker
from test_exchange import issue, setup_exchange
from test_task_packet import BODY
from test_task_packet import assigned as assigned

from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


def delivery(assigned, *, destination="codex", audience="portable", denied=None, agent="Agent_x42"):
    invoke, policy, _, outbox, (call, _, _, _, state) = setup_exchange(assigned)
    policy.update(destination=destination, audience=audience)
    if destination == "openbot-desktop":
        policy["desktop_agent"] = agent
    for layer, operations in policy["layers"].items():
        if layer != denied:
            operations.append("deliver")
    ready = issue(invoke)
    pin = hashlib.sha256((state / "exchange-authority.json").read_bytes()).hexdigest()

    def send(*args, code=0):
        return call(
            "deliver",
            policy["run_id"],
            "--packet",
            ready["sha256"],
            "--outbox",
            str(outbox),
            "--authority-sha256",
            pin,
            *args,
            code=code,
        )

    return send


@pytest.fixture
def client(monkeypatch):
    from alveo.providers.runtimes import delivery as module

    class Recorder:
        sent = []
        polled = []
        version = "first"
        error = False
        state = "needs-person"

        def identity(self, *args):
            return {"version": self.version}

        def send(self, *args, current):
            current()
            self.sent.append(args)
            if self.error:
                raise ValueError("private diagnostic")
            if len(args) == 2:
                return {"status": "proposed", "answer": "Reviewed response", "input_tokens": "7"}
            return {"status": "queued", "delivery_id": "Delivery_1"}

        def status(self, agent, delivery_id, expected):
            self.polled.append((agent, delivery_id, expected))
            if self.state == "completed":
                return {"status": "completed", "answer": "Reviewed response"}
            return {"status": self.state}

    recorder = Recorder()
    monkeypatch.setattr(module, "_codex", lambda *a: recorder)
    monkeypatch.setattr(module, "_desktop", lambda: recorder)
    return recorder


def test_codex_previews_exact_payload_and_saves_private_proposal_once(assigned, client):
    send = delivery(assigned)
    preview = send()
    assert preview["state"] == "preview" and not client.sent
    assert preview["client"] == "codex"
    send("--approve", "a" * 64, code=2)
    assert not client.sent
    ready = send("--approve", preview["approval"])
    assert ready["state"] == "proposed" and ready["accepted"] is False
    assert "Reviewed response" not in json.dumps(ready)
    assert len(client.sent) == 1
    prompt, identity = client.sent[0]
    assert identity == {"version": "first"}
    assert (
        BODY.encode() in prompt
        and b"Task manifest" not in prompt
        and b"authority_sha256" not in prompt
    )
    assert hashlib.sha256(prompt).hexdigest() == preview["prompt_sha256"]
    path = assigned[-1] / ready["reply"]
    assert path.read_text() == "Reviewed response"
    assert path.stat().st_mode & 0o077 == 0
    assert send() == ready
    send("--approve", preview["approval"], code=2)
    path.write_text("changed")
    send(code=2)
    assert len(client.sent) == 1


@pytest.mark.parametrize(
    "reason",
    ["authority", "assignment", "source", "host", "cancel", "audience", "runtime", "permission"],
)
def test_declines_stale_deliveries(assigned, client, reason):
    send = delivery(
        assigned,
        destination="openbot-desktop" if reason == "runtime" else "codex",
        audience="desktop-local" if reason == "audience" else "portable",
        denied="task" if reason == "permission" else None,
    )
    if reason in ("runtime", "audience", "permission"):
        send(code=2)
    else:
        approval = send()["approval"]
        call, _, bind, repo, state = assigned
        if reason == "assignment":
            bind(revoke=True)
        elif reason == "source":
            (repo / "change.md").write_text("different")
        elif reason == "host":
            client.version = "updated"
        elif reason == "authority":
            (state / "exchange-authority.json").write_text("{}")
        else:
            call("cancel", json.loads((state / "exchange-authority.json").read_text())["run_id"])
        send("--approve", approval, code=2)
    assert not client.sent


def test_ambiguous_dispatch_never_retries(assigned, client):
    send = delivery(assigned)
    preview = send()
    client.error = True
    for _ in range(2):
        assert "private diagnostic" not in send("--approve", preview["approval"], code=2)
    assert json.loads(send(code=2))["state"] == "uncertain"
    assert len(client.sent) == 1


@pytest.mark.parametrize("assigned", ["openbot"], indirect=True)
def test_desktop_polls_only_the_recorded_delivery(assigned, client):
    send = delivery(assigned, destination="openbot-desktop")
    preview = send()
    send("--refresh", code=2)
    assert not client.sent and not client.polled
    queued = send("--approve", preview["approval"])
    assert queued["state"] == "queued" and queued["delivery_id"] == "Delivery_1"
    assert client.sent[0][0] == "Agent_x42" and BODY.encode() in client.sent[0][1]
    assert send() == queued and not client.polled
    assert send("--refresh")["state"] == "needs-person"
    client.version = "changed"
    send("--refresh", code=2)
    client.version = "first"
    client.state = "completed"
    result = send("--refresh")
    assert result["state"] == "completed" and not result["accepted"]
    assert (assigned[-1] / result["reply"]).read_text() == "Reviewed response"
    assert len(client.polled) == 2 and len(client.sent) == 1
    assert client.polled[0][:2] == ("Agent_x42", "Delivery_1")
    assert send() == result


def test_clients_command_is_credential_free_until_explicit_list(monkeypatch):
    from typer.testing import CliRunner

    from alveo.cli import app as cli
    from alveo.providers.runtimes import desktop

    seen = []
    monkeypatch.setattr(
        desktop.Desktop, "agents", lambda self: seen.append("list") or [{"id": "a", "name": "One"}]
    )
    monkeypatch.delenv("ALVEO_CODEX_BINARY", raising=False)
    result = CliRunner().invoke(cli, ["runtime", "clients", "--json"])
    assert result.exit_code == 0, result.output
    assert not seen
    report = json.loads(result.stdout)
    assert report["task_sent"] is False
    assert "agents" not in report["openbot-desktop"]
    result = CliRunner().invoke(cli, ["runtime", "clients", "--agents", "--json"])
    assert result.exit_code == 0 and seen == ["list"]
    assert json.loads(result.stdout)["openbot-desktop"]["agents"] == [{"id": "a", "name": "One"}]


@pytest.mark.parametrize("assigned", ["openbot"], indirect=True)
def test_desktop_keeps_terminal_status_without_an_answer(assigned, client):
    send = delivery(assigned, destination="openbot-desktop")
    send("--approve", send()["approval"])
    client.status = lambda *a: {"status": "completed"}
    record = send("--refresh")
    assert record["state"] == "completed" and not record["accepted"] and "reply" not in record
    assert send() == record


def test_rejects_unscreened_response_without_leaking(assigned, client):
    send = delivery(assigned)
    preview = send()
    client.send = lambda *a, **kw: {"status": "proposed", "answer": "access_token: example"}
    assert "access_token" not in send("--approve", preview["approval"], code=2)
    assert json.loads(send(code=2))["state"] == "uncertain"
    assert not (assigned[-1] / "client-replies").exists()


def test_refuse_profile_inside_workspace_or_state(assigned, client):
    send = delivery(assigned)
    for folder in (assigned[-1], assigned[-2], assigned[-2].parent / "notes"):
        send("--codex-home", str(folder), code=2)
    assert not client.sent


def test_preflight_revocation_prevents_disclosure(assigned, client):
    send = delivery(assigned)
    preview = send()

    def before_transfer(*args, current):
        (assigned[-1] / "exchange-authority.json").write_text("{}")
        current()
        pytest.fail("stale authorization permitted disclosure")

    client.send = before_transfer
    send("--approve", preview["approval"], code=2)


@pytest.mark.parametrize("assigned", ["openbot"], indirect=True)
def test_delivery_over_desktop_loopback_through_cli(assigned, listener):
    send = delivery(assigned, destination="openbot-desktop", agent="r_1")
    preview = send()
    assert preview["recipient_name"] == "Ревью"
    assert all(method == "GET" for method, _, _ in listener.calls)
    queued = send("--approve", preview["approval"])
    assert queued["delivery_id"] == "d-42"
    listener.replies[ROUTE + "/pending"][1]["approvals"].append({"private": True})
    assert send("--refresh")["state"] == "needs-person"
    listener.replies[ROUTE + "/deliveries/d-42"][1].update(
        status="completed", answer="Local answer"
    )
    receipt = send("--refresh")
    assert receipt["state"] == "completed" and not receipt["accepted"]
    assert (assigned[-1] / receipt["reply"]).read_text() == "Local answer"
    requests = [body for method, _, body in listener.calls if method == "POST"]
    assert len(requests) == 1 and requests[0]["clientMessageId"] == preview["approval"]
    assert requests[0]["text"].endswith(BODY)
    assert "Task manifest" not in requests[0]["text"]


def test_delivery_through_cli_and_bounded_codex_process(assigned, worker):
    send = delivery(assigned)
    options = [
        "--codex-home",
        str(worker.home),
        "--codex-binary",
        str(worker.binary),
        "--codex-boundary",
        str(worker.boundary),
    ]
    preview = send(*options)
    assert not (worker.home.parent / "sent").exists()
    receipt = send(*options, "--approve", preview["approval"])
    assert receipt["state"] == "proposed" and receipt["input_tokens"] == "11"
    assert (assigned[-1] / receipt["reply"]).read_text() == "answer"
    assert send() == receipt


@pytest.mark.parametrize("assigned", ["openbot"], indirect=True)
def test_desktop_acknowledgement_does_not_invent_task_state(assigned, client):
    send = delivery(assigned, destination="openbot-desktop")
    client.send = lambda *args, **kwargs: {"delivery_id": "d-22", "status": "running"}
    result = send("--approve", send()["approval"])
    assert result["state"] == "running"
    assert result["accepted"] is False


@pytest.mark.parametrize("assigned", ["openbot"], indirect=True)
def test_pending_delivery_receipts_stay_readable_at_limit(assigned, client, monkeypatch):
    from alveo.providers.runtimes import delivery as module

    monkeypatch.setattr(module, "_MAX_UPDATES", 2)
    send = delivery(assigned, destination="openbot-desktop")
    result = send("--approve", send()["approval"])
    send("--refresh", code=2)
    assert send() == result
    assert not client.polled
