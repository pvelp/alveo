"""Owner-reviewed Codex UI coordinator exchanges. No account or model calls."""

import json
from uuid import UUID

import pytest
from typer.testing import CliRunner

from alveo.bootstrap.connect import project_connection
from alveo.cli import app
from alveo.orchestration.runs import cancel_run, enqueue_request_run

PROJECT, COORD, ARCH, DEV, QA, TURN, NEXT = [str(UUID(int=n)) for n in range(1, 8)]
ROSTER = {
    "action": "roster",
    "projectId": PROJECT,
    "coordinator": COORD,
    "roles": ["architect", "backend", "qa"],
}
FEATURE = "specs/001-site"


def site(tmp_path, *, spec=False):
    root, store = tmp_path / "site", tmp_path / "journal"
    root.mkdir()
    store.mkdir(mode=0o700)
    if spec:
        rules = root / ".specify/memory/constitution.md"
        rules.parent.mkdir(parents=True)
        rules.write_text("Rules")
        feature = root / FEATURE
        feature.mkdir(parents=True)
        (feature / "tasks.md").write_text(
            "- [ ] T001 [P] Implement API in src/api.py\n"
            "- [ ] T002 [P] Test contract in tests/run.py\n"
            "- [ ] T003 After T001\n"
        )
        (feature / "plan.md").write_text("Private plan")
        (feature / "spec.md").write_text("Private specification")
    else:
        (root / "change.md").write_text("Propose an API for a fictional blog.")
    opts = dict(team="starter", runtime=None, provider=None, focus="general")
    preview = project_connection(root, **opts, approval=None)
    project_connection(root, **opts, approval=preview["digest"])
    return root, store


def thread(paths, id, turn=TURN, status="idle"):
    return {
        "id": id,
        "projectId": PROJECT,
        "hostId": "local",
        "cwd": str(paths[0]),
        "turn": turn,
        "status": status,
    }


def call(paths, body=None, approval=None, *, deny=False):
    args = ["team", "chat", "--root", str(paths[0]), "--store", str(paths[1])]
    if body is None:
        args.append("--status")
    if approval is not None:
        args.extend(["--approve-plan", approval])
    if body and body["action"] != "roster":
        body = {"coordinator": COORD, **body}
        if "thread" in body:
            body.setdefault(
                "turnStatus", "completed" if body["thread"]["status"] == "idle" else "inProgress"
            )
    result = CliRunner().invoke(app, args, input=json.dumps(body))
    if deny:
        assert result.exit_code == 2, (result.output, result.exception)
        assert "No such command" not in result.output
        return
    assert result.exit_code == 0, (result.output, result.exception)
    return json.loads(result.stdout)


def approve(paths, body):
    p = call(paths, body)
    assert p["state"] == "preview"
    return call(paths, body, p["digest"])


def bind(paths):
    attached = {
        role: thread(paths, id) for role, id in zip(ROSTER["roles"], [ARCH, DEV, QA], strict=True)
    }
    return approve(paths, {**ROSTER, "attach": attached})


def assign(paths):
    return {
        "action": "assign",
        "request": "change.md",
        "threads": [thread(paths, id) for id in (ARCH, DEV, QA)],
    }


def test_create_reopen_safely_and_adopt_existing(tmp_path):
    paths = site(tmp_path)
    body = {**ROSTER, "attach": {"architect": thread(paths, ARCH)}}
    p = call(paths, body)
    assert not list(paths[1].iterdir())
    assert len(p["calls"]) == 2 and all(c["tool"] == "create_thread" for c in p["calls"])
    assert p["calls"][0]["args"]["target"]["projectId"] == PROJECT
    call(paths, {**body, "roles": ["architect", "qa"]}, p["digest"], deny=True)
    r = call(paths, body, p["digest"])
    assert r["state"] == "reserved" and r["calls"] == p["calls"]
    call(paths, body, p["digest"], deny=True)
    status = call(paths)
    assert status["members"] == {"architect": ARCH} and len(status["pending"]) == 2
    for op in r["calls"]:
        ident = {"qa": QA, "backend": DEV}[op["role"]]
        data = {"action": "observe", "thread": thread(paths, ident), "token": op["token"]}
        call(paths, {**data, "thread": thread(paths, COORD)}, deny=True)
        call(paths, {**data, "thread": thread(paths, ARCH)}, deny=True)
        assert call(paths, {**data, "reply": op["token"] + "\nReady"})["state"] == "ready"
    assert call(paths, ROSTER)["state"] == "unchanged"
    assert call(paths)["members"] == {"architect": ARCH, "backend": DEV, "qa": QA}
    call(paths, {**ROSTER, "projectId": NEXT}, deny=True)
    call(paths, {**ROSTER, "coordinator": NEXT}, deny=True)


def test_current_result_only_and_no_duplicate_delivery(tmp_path):
    paths = site(tmp_path)
    bind(paths)
    body = assign(paths)
    p = call(paths, body)
    (paths[0] / "change.md").write_text("Propose the API endpoints.")
    call(paths, body, p["digest"], deny=True)
    r = approve(paths, body)
    (op,) = r["calls"]
    assert op["args"]["threadId"] == DEV and op["tool"] == "send_message_to_thread"
    assert "API endpoints" in op["args"]["prompt"]
    call(paths, body, deny=True)
    data = {"action": "observe", "thread": thread(paths, DEV, NEXT), "token": op["token"]}
    answer = op["token"] + "\nPrivate answer"
    for other in (thread(paths, DEV, TURN), thread(paths, ARCH, NEXT)):
        call(paths, {**data, "thread": other, "reply": answer}, deny=True)
    assert call(paths, {**data, "thread": thread(paths, DEV, NEXT, "active")})["state"] == "running"
    assert call(paths, {**data, "reply": "A private unrelated answer"})["state"] == "unmatched"
    assert call(paths)["pending"]
    result = call(paths, {**data, "reply": answer})
    assert result["state"] == "review" and not result["accepted"]
    call(paths, {**data, "reply": answer}, deny=True)
    status = call(paths)
    assert status["pending"] == [] and status["results"][-1]["state"] == "review"
    call(paths, body, deny=True)
    body["threads"][1] = thread(paths, DEV, NEXT)
    assert call(paths, body)["calls"] == []
    for f in paths[1].iterdir():
        if f.is_file():
            assert b"Private answer" not in f.read_bytes()
            assert b"API endpoints" not in f.read_bytes()


def test_disjoint_tasks_only_and_stale_return(tmp_path):
    paths = site(tmp_path, spec=True)
    bind(paths)
    body = assign(paths)
    del body["request"]
    body["feature"] = FEATURE
    call(paths, {**body, "assigned": {"T003": "backend"}}, deny=True)
    r = approve(paths, body)
    assert {c["task"] for c in r["calls"]} == {"T001", "T002"}
    op = r["calls"][0]
    (paths[0] / FEATURE / "plan.md").write_text("Revised")
    data = {
        "action": "observe",
        "thread": thread(paths, op["args"]["threadId"], NEXT),
        "token": op["token"],
        "reply": op["token"] + "\nResult",
    }
    assert call(paths, data)["state"] == "stale"
    assert "[x]" not in (paths[0] / FEATURE / "tasks.md").read_text()


@pytest.mark.parametrize(
    "change",
    [
        {"projectId": NEXT},
        {"cwd": "/foreign"},
        {"hostId": "other"},
        {"id": COORD},
        {"status": "active"},
    ],
)
def test_bad_attachment(change, tmp_path):
    paths = site(tmp_path)
    call(paths, {**ROSTER, "attach": {"architect": {**thread(paths, ARCH), **change}}}, deny=True)
    assert not list(paths[1].iterdir())


def test_unconfirmed_creation_and_explicit_recovery(tmp_path):
    paths = site(tmp_path)
    body = {**ROSTER, "roles": ["qa"]}
    (op,) = approve(paths, body)["calls"]
    call(paths, body, deny=True)
    resolution = {"action": "resolve", "token": op["token"], "outcome": "unknown"}
    call(paths, resolution, deny=True)
    assert call(paths)["pending"]
    approve(paths, {**resolution, "outcome": "not-sent"})
    assert not call(paths)["pending"]
    assert call(paths, body)["calls"][0]["token"] != op["token"]


def test_revised_request_can_receive_new_review(tmp_path):
    paths = site(tmp_path)
    bind(paths)
    body = assign(paths)
    (op,) = approve(paths, body)["calls"]
    data = {
        "action": "observe",
        "thread": thread(paths, DEV, NEXT),
        "token": op["token"],
        "reply": op["token"] + "\nDone",
    }
    assert call(paths, data)["state"] == "review"
    call(paths, body, deny=True)
    body["threads"][1] = thread(paths, DEV, NEXT)
    (paths[0] / "change.md").write_text("API with pagination")
    assert len(call(paths, body)["calls"]) == 1


def test_direct_activity_is_not_an_assignment(tmp_path):
    paths = site(tmp_path)
    bind(paths)
    data = {"action": "observe", "thread": thread(paths, DEV, NEXT)}
    call(paths, {**data, "reply": "Private conversation"}, deny=True)
    assert call(paths, data)["state"] == "unmatched"
    assert call(paths)["unmatched_turns"] == {DEV: NEXT}
    assert not call(paths)["results"]


def test_coordinator_and_active_turn_must_match(tmp_path):
    paths = site(tmp_path)
    bind(paths)
    body = assign(paths)
    call(paths, {**body, "coordinator": DEV}, deny=True)
    (op,) = approve(paths, body)["calls"]
    data = {"action": "observe", "thread": thread(paths, DEV, NEXT, "active"), "token": op["token"]}
    call(paths, {**data, "coordinator": ARCH}, deny=True)
    assert call(paths, data)["state"] == "running"
    result = {**data, "thread": thread(paths, DEV, NEXT), "reply": op["token"] + "\nReady"}
    call(paths, {**result, "thread": thread(paths, DEV, PROJECT)}, deny=True)
    call(paths, {**result, "turnStatus": "interrupted"}, deny=True)
    resolve = {"action": "resolve", "token": op["token"], "outcome": "cancelled"}
    call(paths, resolve, deny=True)
    terminal = {**resolve, "thread": thread(paths, DEV, NEXT), "turnStatus": "interrupted"}
    call(paths, {**terminal, "coordinator": ARCH}, deny=True)
    approve(paths, terminal)
    assert call(paths)["results"][-1]["state"] == "cancelled"


def test_revised_spec_can_receive_new_review(tmp_path):
    paths = site(tmp_path, spec=True)
    bind(paths)
    body = assign(paths)
    del body["request"]
    body.update(feature=FEATURE, assigned={"T001": "backend"})
    (op,) = approve(paths, body)["calls"]
    result = {
        "action": "observe",
        "thread": thread(paths, DEV, NEXT),
        "token": op["token"],
        "reply": op["token"] + "\nReady",
    }
    assert call(paths, result)["state"] == "review"
    body["threads"][1] = thread(paths, DEV, NEXT)
    call(paths, body, deny=True)
    (paths[0] / FEATURE / "plan.md").write_text("New plan")
    assert len(call(paths, body)["calls"]) == 1


def test_cancelled_parent_disallows_review(tmp_path):
    paths = site(tmp_path)
    bind(paths)
    plan = approve(paths, assign(paths))
    job = plan["operation"]["pending"][0]
    enqueue_request_run(paths[0], "change.md", paths[1], job["parent"])
    cancel_run(*paths, job["parent"], provider="none")
    result = {
        "action": "observe",
        "thread": thread(paths, DEV, NEXT),
        "token": job["token"],
        "reply": job["token"] + "\nReady",
    }
    assert call(paths, result)["state"] == "stale"
    call(paths, assign(paths), deny=True)


def test_direct_observation_cannot_be_relabelled(tmp_path):
    paths = site(tmp_path)
    bind(paths)
    (op,) = approve(paths, assign(paths))["calls"]
    direct = {"action": "observe", "thread": thread(paths, DEV, NEXT)}
    call(paths, direct)
    call(paths, {**direct, "token": op["token"], "reply": op["token"] + "\nReady"}, deny=True)


def test_roster_extension_accounts_for_busy_members(tmp_path):
    paths = site(tmp_path)
    bind(paths)
    extension = {**ROSTER, "roles": ["frontend"]}
    call(paths, extension, deny=True)
    busy = [thread(paths, ident, NEXT, "active") for ident in (ARCH, DEV, QA)]
    call(paths, {**extension, "threads": busy}, deny=True)
    busy[0] = thread(paths, ARCH)
    preview = call(paths, {**extension, "threads": busy})
    assert preview["parallel"] == 1 and len(preview["calls"]) == 1
    busy[1] = thread(paths, DEV)
    call(paths, {**extension, "threads": busy}, preview["digest"], deny=True)


def test_activity_and_older_result_are_separate_after_resume(tmp_path):
    paths = site(tmp_path)
    bind(paths)
    assert call(paths)["last_turns"] == {ARCH: TURN, DEV: TURN, QA: TURN}
    (op,) = approve(paths, assign(paths))["calls"]
    data = {"action": "observe", "thread": thread(paths, DEV, NEXT, "active"), "token": op["token"]}
    call(paths, data)
    assert call(paths)["pending"][0]["running_turn"] == NEXT
    direct = {"action": "observe", "thread": thread(paths, DEV, PROJECT)}
    call(paths, direct)
    result = {**data, "thread": thread(paths, DEV, NEXT), "reply": op["token"] + "\nReply"}
    assert call(paths, result)["state"] == "review"
    current = call(paths)
    assert current["unmatched_turns"] == {DEV: PROJECT}
    assert current["results"][-1]["turn"] == NEXT


def test_bad_input_does_not_echo_private_data(tmp_path):
    root, store = site(tmp_path)
    args = ["team", "chat", "--root", str(root), "--store", str(store)]
    for bad in [
        '{"action":"status","action":"private"}',
        '{"action":"private"}',
        "private" * 90000,
    ]:
        result = CliRunner().invoke(app, args, input=bad)
        assert result.exit_code == 2 and "private" not in result.output


def test_coordinator_lead_is_not_an_employee(tmp_path):
    paths = site(tmp_path)
    call(paths, {**ROSTER, "roles": ["lead"]}, deny=True)


def test_invalid_final_on_known_running_turn_needs_manual_recovery(tmp_path):
    paths = site(tmp_path)
    bind(paths)
    (op,) = approve(paths, assign(paths))["calls"]
    bad = {
        "action": "resolve",
        "thread": thread(paths, DEV, NEXT),
        "token": op["token"],
        "turnStatus": "completed",
        "outcome": "failed",
    }
    call(paths, bad, deny=True)
    data = {"action": "observe", "thread": thread(paths, DEV, NEXT, "active"), "token": op["token"]}
    call(paths, data)
    result = {**data, "thread": thread(paths, DEV, NEXT), "reply": "Missing marker"}
    assert call(paths, result)["state"] == "unmatched"
    assert call(paths, bad)["state"] == "preview"
    call(paths, assign(paths), deny=True)
    approve(paths, bad)
    assert call(paths)["results"][-1]["state"] == "failed"
    assert not call(paths)["pending"]


def test_confirmed_fast_failure_checks_exact_prompt_without_storing_it(tmp_path):
    paths = site(tmp_path)
    bind(paths)
    (op,) = approve(paths, assign(paths))["calls"]
    bad = {
        "action": "resolve",
        "thread": thread(paths, DEV, NEXT),
        "token": op["token"],
        "turnStatus": "completed",
        "outcome": "failed",
    }
    call(paths, {**bad, "originalPrompt": "Other prompt"}, deny=True)
    observed = {**bad, "originalPrompt": op["args"]["prompt"]}
    assert approve(paths, observed)["state"] == "recorded"
    assert call(paths)["results"][-1]["state"] == "failed"
    for f in paths[1].iterdir():
        if f.is_file():
            assert b"fictional blog" not in f.read_bytes()


def test_simultaneous_turn_ids_are_thread_scoped(tmp_path):
    paths = site(tmp_path)
    bind(paths)
    (op,) = approve(paths, assign(paths))["calls"]
    active = {
        "action": "observe",
        "thread": thread(paths, DEV, NEXT, "active"),
        "token": op["token"],
    }
    assert call(paths, active)["state"] == "running"
    assert (
        call(paths, {"action": "observe", "thread": thread(paths, ARCH, NEXT)})["state"]
        == "unmatched"
    )
    assert call(paths)["pending"][0]["running_turn"] == NEXT
