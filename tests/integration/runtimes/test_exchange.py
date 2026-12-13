import hashlib
import json

import pytest
from test_task_packet import BODY
from test_task_packet import assigned as assigned

from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


def sha(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def exchange(assigned):
    return setup_exchange(assigned)


def setup_exchange(assigned):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    call, queue, bind, root, state = assigned
    run = queue()
    owner = call("prepare", run)
    call("prepare", run, "--approve", owner["approval"])
    outbox = root.parent / "out"
    outbox.mkdir(mode=0o700)
    keys = {name: Ed25519PrivateKey.generate() for name in ("alex", "sam")}
    policy = {
        "schema_version": 1,
        "run_id": run,
        "owner_packet": owner["sha256"],
        "destination": "team-desktop",
        "audience": "portable",
        "worker": {"actor": "alex", "key": keys["alex"].public_key().public_bytes_raw().hex()},
        "reviewer": {"actor": "sam", "key": keys["sam"].public_key().public_bytes_raw().hex()},
        "outputs": ["answer.md"],
        "layers": {
            name: ["read", "export", "return", "review"]
            for name in ("platform", "user_org", "project", "role", "skills_powers", "task")
        },
    }

    def invoke(*args, code=0):
        raw = json.dumps(policy).encode()
        (state / "exchange-authority.json").write_bytes(raw)
        return call(
            "exchange",
            run,
            "--outbox",
            str(outbox),
            "--authority-sha256",
            sha(raw),
            *args,
            code=code,
        )

    return invoke, policy, keys, outbox, assigned


def issue(invoke):
    preview = invoke()
    args = [
        "--approve",
        preview["approval"],
        "--approve-destination",
        preview["destination_approval"],
    ]
    report = invoke(*args)
    assert invoke(*args) == report
    return report


@pytest.mark.parametrize("audience", ["desktop-local", "portable"])
def test_scoped_packet_and_cleanup(exchange, audience):
    invoke, policy, _, outbox, (call, _, bind, root, state) = exchange
    policy["audience"] = audience
    preview = invoke()
    assert preview["state"] == "proposed" and not list(outbox.iterdir())
    invoke("--approve", preview["approval"], code=2)
    invoke("--approve", preview["approval"], "--approve-destination", "0" * 64, code=2)
    assert not list(outbox.iterdir())
    ready = issue(invoke)
    path = outbox / ready["file"]
    content = path.read_text()
    assert path.stat().st_mode & 0o777 == 0o600
    assert ready["estimated_input_bytes"] == len(path.read_bytes())
    assert content.count(BODY) == 1 and content.count("Implement application interfaces") == 1
    assert "Private unrelated" not in content and str(root.parent) not in content
    assert ("change.md" in content) == (audience == "desktop-local")
    assert "answer.md" in content and "Acceptance criteria" in content
    assert ready["state"] == "ready" and not ready["delivery_confirmed"]
    assert invoke("--check", ready["sha256"])["state"] == "ready"
    bind(revoke=True)
    invoke("--check", ready["sha256"], code=2)
    assert invoke("--remove", ready["sha256"])["state"] == "cancelled"
    assert not path.exists()
    assert (root / "change.md").read_text() == BODY


@pytest.mark.parametrize(
    "reason",
    [
        "access",
        "destination",
        "identity",
        "secret",
        "edited",
        "expiry",
        "extra",
        "authority",
        "cancel",
    ],
)
def test_scope_and_expiry_guards(exchange, reason, monkeypatch):
    from alveo.providers.runtimes import task_packet

    invoke, policy, _, outbox, (call, _, _, root, state) = exchange
    preview = invoke()
    if reason == "access":
        policy["layers"]["user_org"].remove("export")
        invoke(code=2)
    elif reason == "destination":
        policy["destination"] = "another"
        invoke(
            "--approve",
            preview["approval"],
            "--approve-destination",
            preview["destination_approval"],
            code=2,
        )
    elif reason == "identity":
        policy["worker"]["actor"] = "unknown"
        invoke(code=2)
    elif reason == "secret":
        (root / "change.md").write_text("Access_token: confidential")
        invoke(code=2)
    elif reason == "extra":
        (outbox / "private.txt").write_text("sensitive")
        invoke(code=2)
    else:
        ready = issue(invoke)
        path = outbox / ready["file"]
        if reason == "expiry":
            clock = task_packet._now()
            monkeypatch.setattr(task_packet, "_now", lambda: clock + 86400)
        if reason == "edited":
            path.write_text("owner edits")
        if reason == "authority":
            policy["layers"]["platform"].clear()
        if reason == "cancel":
            call("cancel", policy["run_id"])
        invoke("--check", ready["sha256"], code=2)
        invoke("--remove", ready["sha256"], code=2 if reason == "edited" else 0)
        if reason == "edited":
            assert path.read_text() == "owner edits"


def sign(body, private):
    raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    return {"body": body, "signature": private.sign(b"alveo-exchange-v1\x00" + raw).hex()}


@pytest.fixture
def client(exchange):
    from time import time

    invoke, policy, keys, outbox, assigned = exchange
    ready = issue(invoke)
    folder = outbox.parent / "in"
    folder.mkdir(mode=0o700)
    answer = folder / "answer.md"
    answer.write_text("Reviewed implementation report.\n")
    body = {
        "schema_version": 1,
        "package": ready["sha256"],
        "run_id": policy["run_id"],
        "previous": ready["event_id"],
        "actor": "alex",
        "state": "review",
        "source_sha256": ready["source_sha256"],
        "base_revision": ready["base_revision"],
        "changes": [{"name": "answer.md", "sha256": sha(answer.read_bytes())}],
        "satisfied": ready["criteria"],
        "unresolved": [],
        "blockers": [],
        "next_action": "review",
        "submitted_at": int(time()),
    }

    def send(data, signer="alex", code=0):
        (folder / "result.json").write_text(json.dumps(sign(data, keys[signer])))
        return invoke("--check", ready["sha256"], "--inbox", str(folder), code=code)

    return send, body, answer, ready, invoke, assigned


def test_signed_submission_pending_until_exact_independent_receipt(client):
    send, body, answer, ready, invoke, (_, _, _, repo, state) = client
    before = (repo / "change.md").read_bytes()
    pending = send(body)
    assert pending["state"] == "review" and not pending["accepted"]
    assert send(body) == pending
    assert invoke("--check", ready["sha256"]) == pending
    receipt = {**body, "actor": "sam", "state": "done", "previous": pending["event_id"]}
    send(receipt, code=2)
    accepted = send(receipt, "sam")
    assert (
        accepted["state"] == "done" and accepted["accepted"] and not accepted["delivery_confirmed"]
    )
    assert accepted == send(receipt, "sam")
    send(body, code=2)
    assert (repo / "change.md").read_bytes() == before
    assert not (repo / "answer.md").exists()
    assert not any(
        b"Reviewed implementation report" in p.read_bytes() for p in state.iterdir() if p.is_file()
    )


def test_blocked_worker_and_pending_resume(client):
    send, body, _, _, _, _ = client
    active = send({**body, "state": "in-progress", "changes": [], "satisfied": []})
    blocked = send(
        {**body, "state": "blocked", "previous": active["event_id"], "blockers": ["owner-input"]}
    )
    assert blocked["state"] == "blocked"
    resumed = send({**body, "state": "in-progress", "previous": blocked["event_id"]})
    review = send({**body, "previous": resumed["event_id"]})
    assert review["state"] == "review"


@pytest.mark.parametrize(
    "reason",
    [
        "base",
        "foreign",
        "source",
        "duplicate",
        "path",
        "issuer",
        "previous",
        "secret",
        "link",
        "time",
        "extra",
        "missing",
        "blocker",
        "output",
        "preimage",
        "revoke",
    ],
)
def test_stale_and_forged_returns_cannot_advance(client, reason):
    send, body, answer, ready, invoke, (_, _, bind, repo, _) = client
    if reason == "base":
        body["base_revision"] = "a" * 40
    elif reason == "foreign":
        body["package"] = "a" * 64
    elif reason == "source":
        body["source_sha256"] = "f" * 64
    elif reason == "duplicate":
        body["changes"] *= 2
    elif reason == "path":
        body["changes"][0]["name"] = "../change.md"
    elif reason == "issuer":
        body["actor"] = "sam"
    elif reason == "previous":
        body["previous"] = "7" * 64
    elif reason == "secret":
        answer.write_text("api_key: this-should-be-private")
        body["changes"][0]["sha256"] = sha(answer.read_bytes())
    elif reason == "link":
        answer.unlink()
        answer.symlink_to(repo / "change.md")
    elif reason == "time":
        body["submitted_at"] += 86401
    elif reason == "extra":
        body["changes"][0]["name"] = "another.md"
    elif reason == "blocker":
        body["blockers"] = ["pending"]
    elif reason == "missing":
        body["satisfied"] = []
    if reason in ("output", "preimage", "revoke"):
        pending = send(body)
        if reason == "output":
            answer.write_text("Edited after submission")
            body["changes"][0]["sha256"] = sha(answer.read_bytes())
        elif reason == "revoke":
            bind(revoke=True)
        else:
            (repo / "change.md").write_text("Concurrent owner edit")
        receipt = {**body, "actor": "sam", "state": "done", "previous": pending["event_id"]}
        send(receipt, "sam", code=2)
        if reason == "preimage":
            assert (repo / "change.md").read_text() == "Concurrent owner edit"
    else:
        send(body, code=2)
        assert invoke("--check", ready["sha256"])["state"] == "ready"


def test_portable_objective_excludes_relative_local_paths(assigned):
    call, queue, bind, root, state = assigned
    (root / "change.md").write_text("Inspect internal/specs/private.md")
    invoke, *_ = setup_exchange(assigned)
    invoke(code=2)


def test_one_signed_branch_wins_the_project_lock(client, exchange):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from alveo.providers.runtimes.exchange import exchange as accept

    _, body, _, ready, invoke, (_, _, _, repo, state) = client
    _, policy, keys, outbox, _ = exchange
    pin = sha((state / "exchange-authority.json").read_bytes())
    barrier = Barrier(2)

    def submit(action):
        incoming = repo.parent / action
        incoming.mkdir(mode=0o700)
        signed = sign(
            {**body, "state": "in-progress", "changes": [], "next_action": action}, keys["alex"]
        )
        (incoming / "result.json").write_text(json.dumps(signed))
        barrier.wait(timeout=10)
        try:
            return accept(
                repo,
                state,
                policy["run_id"],
                repo.parent / "bindings",
                outbox,
                pin=pin,
                check=ready["sha256"],
                inbox=incoming,
            )
        except ValueError as exc:
            assert "stale" in str(exc)
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, ("audit", "check")))
    assert results.count(None) == 1
    assert invoke("--check", ready["sha256"]) in json.loads(json.dumps(results))


def test_reject_contradictory_evidence(client):
    send, body, _, ready, invoke, _ = client
    send({**body, "state": "in-progress", "unresolved": body["satisfied"]}, code=2)
    assert invoke("--check", ready["sha256"])["state"] == "ready"


def test_exclude_nonportable_device_output(exchange):
    invoke, policy, *_ = exchange
    policy["outputs"] = ["com1.txt"]
    invoke(code=2)
