"""Fresh inputs and permission checks surround each prepared tool payload."""

import base64
import hashlib
import json

import pytest

from alveo.orchestration.chat_session import Session, request
from alveo.providers.runtimes import testbox, web_tools
from alveo.storage import owner_storage_location


def install(store, monkeypatch, raw):
    pin = base64.b64encode(hashlib.sha512(raw).digest()).decode()
    tool = web_tools.Package("tool", "1.0", pin)
    monkeypatch.setattr(web_tools, "PACKAGES", (tool,))
    path = store / tool.file
    path.write_bytes(raw)
    path.chmod(0o600)
    return path


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    archive = install(store, monkeypatch, b"package")
    expected = owner_storage_location(store)
    encoded, inspected, payloads = [], [], []
    encode = base64.b64encode

    def observe(root, payload, current, profile):
        current()
        assert profile == "web"
        payloads.append(json.loads(payload))
        return {"status": "passed", "tests": 1}

    monkeypatch.setattr(testbox, "_observe", observe)
    monkeypatch.setattr(web_tools, "_present", lambda: inspected.append(True) or True)
    monkeypatch.setattr(base64, "b64encode", lambda b: encoded.append(b) or encode(b))

    def submit(session, source):
        with request(session, None):
            testbox.preflight("web", store=store, expected=expected)
            testbox.run_tests(
                {"app.ts": source, "app.test.ts": "export {};"},
                "web",
                current=lambda: session.check(("root", *expected[1])),
                store=store,
                expected=expected,
            )

    return archive, submit, encoded, inspected, payloads


def test_repeated_group_inputs_share_only_encoded_tools_in_one_session(prepared):
    archive, submit, encoded, inspected, payloads = prepared
    session = Session()
    submit(session, "export const x = 1")
    submit(session, "export const x = 2")
    submit(Session(), "export const x = 3")
    assert len(inspected) == len(payloads) == 3
    assert [p["files"]["app.ts"][-1] for p in payloads] == ["1", "2", "3"]
    assert all(p["archives"] == {"tool": "cGFja2FnZQ=="} for p in payloads)
    assert encoded == [b"package"] * 2
    assert "package" not in repr(session) and "export" not in repr(session)


@pytest.mark.parametrize("damage", ["contents", "permissions", "store", "missing", "image"])
def test_warm_session_never_bypasses_readiness(prepared, damage, monkeypatch):
    archive, submit, _, _, payloads = prepared
    session = Session()
    submit(session, "export const x = 1")
    if damage == "contents":
        archive.write_bytes(b"changed")
    elif damage == "permissions":
        archive.chmod(0o644)
    elif damage == "store":
        store = archive.parent
        store.rename(store.with_name("old"))
        store.mkdir(mode=0o700)
        install(store, monkeypatch, b"package")
    elif damage == "image":
        monkeypatch.setattr(web_tools, "_present", lambda: False)
    else:
        archive.unlink()
    with pytest.raises(ValueError):
        submit(session, "export const x = 2")
    assert len(payloads) == 1


def test_changed_pin_forces_new_payload(prepared, monkeypatch):
    archive, submit, _, _, payloads = prepared
    session = Session()
    submit(session, "export const x = 1")
    install(archive.parent, monkeypatch, b"updated")
    submit(session, "export const x = 2")
    assert [base64.b64decode(p["archives"]["tool"]) for p in payloads] == [b"package", b"updated"]


def test_frontend_lock_parsed_once_per_content_and_cpu_checked_again(tmp_path, monkeypatch):
    pin = web_tools.resources(web_tools.__package__).joinpath("frontend.lock.json")
    path = tmp_path / "frontend.lock.json"
    initial = pin.read_text(encoding="utf-8") + "\n "
    path.write_text(initial)
    monkeypatch.setattr(web_tools, "resources", lambda package: tmp_path)
    loads, parses = json.loads, []
    monkeypatch.setattr(json, "loads", lambda text: parses.append(text) or loads(text))
    for cpu in ("arm64", "x86_64"):
        monkeypatch.setattr(web_tools.platform, "machine", lambda cpu=cpu: cpu)
        with request(Session(), None):
            names = [p.name for p in web_tools.packages("next")]
            assert ("@next/swc-linux-arm64-gnu" in names) == (cpu == "arm64")
            assert web_tools.packages("browser")[0].name == "playwright-core"
    path.write_text("invalid")
    with pytest.raises(ValueError):
        web_tools.packages("react")
    assert parses == [initial, "invalid"]


def test_two_balanced_web_groups_share_encoding_keep_four_fresh_executions(tmp_path, monkeypatch):
    from test_balanced import APPROVE, advance
    from test_chat_delivery import (
        FIXED,
        LATER,
        NEXT,
        approve,
        call,
        integrate,
        result,
        roster,
        setup_team,
    )

    p = setup_team(tmp_path)
    install(p[1], monkeypatch, b"immutable")
    payloads, encoded = [], []
    encode = base64.b64encode

    def observe(root, payload, current, profile):
        current()
        payloads.append(json.loads(payload)["files"])
        return {"status": "passed", "tests": 1}

    def instrument(data):
        if data == b"immutable":
            encoded.append(data)
        return encode(data)

    monkeypatch.setattr(web_tools, "_present", lambda: True)
    monkeypatch.setattr(testbox, "_observe", observe)
    monkeypatch.setattr(base64, "b64encode", instrument)
    session = Session()
    for name, turn in (("alpha", NEXT), ("beta", FIXED)):
        task = f"{name}.md"
        module = f"{name}.ts"
        tests = f"{name}.test.ts"
        (p[0] / task).write_text(f"Change {name} to return one.")
        (p[0] / module).write_text("export const n = 0")
        (p[0] / tests).write_text("import test from 'node:test'; test('ok',()=>{});")
        scope = {"profile": "web", "editable": [module], "context": [tests]}
        plan = {
            "action": "assign",
            "mode": "balanced",
            "threads": roster(p),
            "request": task,
            "code": {task: scope},
        }
        receipt = approve(p, plan)
        group = receipt["group"]
        (op,) = receipt["calls"]
        changes = [{"path": module, "content": "export const n = 1"}]
        result(p, op, {"files": changes, "test": "web"}, turn)
        with request(session, None):
            assert advance(p, group, op, "test")["state"] == "passed"
        (review,) = advance(p, group, op, "review")["calls"]
        result(p, review, APPROVE, LATER if name == "alpha" else FIXED)
        with request(session, None):
            combined = call(p, {**integrate(op), "group": group})
            assert combined["state"] == "passed" and not combined["accepted"]
        assert (p[0] / module).read_text() == "export const n = 0"
    assert ["alpha.ts" in files for files in payloads] == [True, True, False, False]
    assert encoded == [b"immutable"]


def test_bounded_payload_and_session_lifetime(prepared, monkeypatch):
    _, submit, encoded, _, _ = prepared
    session = Session()
    monkeypatch.setattr(testbox, "_REUSE_LIMIT", 4)
    for _ in range(2):
        submit(session, "export const x = 1")
    assert encoded == [b"package"] * 2
