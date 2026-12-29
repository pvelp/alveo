"""The software project stays authoritative while Office handles private drafts."""

import json

from test_team_chat import ARCH, COORD, DEV, bind, site

from alveo.bootstrap.start_environment import default_store
from alveo.bootstrap.universal import workspace
from alveo.orchestration.live_office import LiveOffice


def test_registered_project_office(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    root, _ = site(tmp_path, spec=True)
    store = default_store(root)
    store.mkdir(mode=0o700)
    bind((root, store))
    before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    page = LiveOffice(root)

    def read():
        return page({"op": "state"})

    state = read()
    assert {e["role"] for e in state["employees"]} == {"coordinator", "architect", "backend", "qa"}
    assert all(value not in json.dumps(state) for value in (DEV, ARCH, COORD, str(root)))

    def commit(**args):
        p = page(dict(op="preview", revision=read()["revision"], **args))
        return page(dict(op="confirm", digest=p["digest"]))

    task = commit(action="create", role="backend", project="software", title="Review this title")[
        "task"
    ]
    assert commit(action="start", task=task)["ok"]
    assert commit(action="send", task=task, provider="chat")["ok"]
    assert read()["tasks"][0]["draft"]["status"] == "queued"
    assert workspace(root, dict(action="office-queue"))["result"]["queued"][0]["target"] == DEV

    def host(**req):
        return workspace(root, req, workspace(root, req)["digest"])["result"]

    thread = dict(id=DEV, cwd=str(root), title="Backend")
    row = host(action="office-claim-chat", thread=thread, task=task)
    host(
        action="office-report-chat",
        thread=thread,
        task=task,
        answer="Test reply",
        correlation=row["correlation"],
    )
    assert "Test reply" not in json.dumps(read())
    assert page(dict(op="answer", task=task)) == {"answer": "Test reply"}
    page.close()
    assert not (tmp_path / ".alveo-workspaces-v1.json").exists()
    assert {p: p.read_bytes() for p in root.rglob("*") if p.is_file()} == before


def test_native_work_projection(tmp_path, monkeypatch):
    from test_team_chat import FEATURE, NEXT, approve, assign, call, thread

    monkeypatch.setenv("HOME", str(tmp_path))
    root, _ = site(tmp_path, spec=True)
    store = default_store(root)
    store.mkdir(mode=0o700)
    paths = root, store
    bind(paths)
    page = LiveOffice(root)
    assert page({"op": "state"})["totals"]["total"] == 0
    body = assign(paths)
    del body["request"]
    body.update(feature=FEATURE, assigned={"T001": "backend"})
    (op,) = approve(paths, body)["calls"]
    call(
        paths,
        dict(
            action="observe",
            thread=thread(paths, DEV, NEXT),
            token=op["token"],
            reply=op["token"] + "\nPrivate proposal",
        ),
    )
    v = page({"op": "state"})
    assert v["totals"]["open"] == v["totals"]["total"] == v["totals"]["pending"] == 1
    assert v["tasks"][0]["native"] and "Private proposal" not in str(v)
    assert "error" in page(
        dict(op="preview", action="pause", revision=v["revision"], task=v["tasks"][0]["id"])
    )
    page.close()
