"""Assignment suggestions are advisory. The host still previews exact messages."""

import json

from test_coordinator import run, view
from test_team_chat import DEV, FEATURE, NEXT, approve, assign, bind, call, site, thread

from alveo.orchestration.chat_routing import _match


def test_specialist_reserved_for_only_match():
    tasks = {"T001": "Test API in a.py", "T002": "Test coverage in b.py"}
    assert _match(tasks, ("architect", "qa", "backend")) == {"T001": "backend", "T002": "qa"}
    assert _match({"T001": "Проверить архитектуру"}, ("qa", "architect")) == {"T001": "architect"}


def test_resume_suggests_actual_independent_preview_with_override(tmp_path):
    p = site(tmp_path, spec=True)
    bind(p)
    tasks = p[0] / FEATURE / "tasks.md"
    tasks.write_text(
        "- [ ] T001 [P] Test API in a.py\n- [ ] T002 [P] Test coverage in b.py\n"
        "- [ ] T003 [P] Write ADR in a.py\n"
    )
    before = call(p)
    report = view(p, "--feature", FEATURE)
    choices = report["suggested_assignments"]
    assert {row["task"]: row["role"] for row in choices} == {"T001": "backend", "T002": "qa"}
    assert "coverage" not in json.dumps(choices)
    assert "Suggested  T001 · backend · " in run(p, "--feature", FEATURE)
    body = assign(p)
    del body["request"]
    body["feature"] = FEATURE
    preview = call(p, body)
    assert [(op["task"], op["role"]) for op in preview["calls"]] == [
        (r["task"], r["role"]) for r in choices
    ]
    explicit = call(p, {**body, "assigned": {"T001": "architect"}})
    assert explicit["calls"][0]["role"] == "architect"
    assert call(p) == before
    approve(p, body)
    assert not view(p, "--feature", FEATURE)["suggested_assignments"]


def test_same_employee_reassignment_refresh_is_in_reviewed_prompt(tmp_path):
    p = site(tmp_path)
    bind(p)
    body = assign(p)
    (op,) = approve(p, body)["calls"]
    assert "Task refresh" not in op["args"]["prompt"]
    data = {
        "action": "observe",
        "thread": thread(p, DEV, NEXT),
        "token": op["token"],
        "reply": op["token"] + "\nMy private prior text",
    }
    assert call(p, data)["state"] == "review"
    (p[0] / "change.md").write_text("API with pagination")
    before = call(p)
    call(p, body, deny=True)
    body["threads"][1] = thread(p, DEV, NEXT)
    preview = call(p, body)
    assert preview["state"] == "preview"
    (new,) = preview["calls"]
    assert new["args"]["threadId"] == DEV
    prompt = new["args"]["prompt"]
    assert "Task refresh" in prompt and "API with pagination" in prompt
    assert "fictional blog" not in prompt and "My private prior text" not in prompt
    override = call(p, {**body, "assigned": {"change.md": "qa"}})
    assert "Task refresh" not in override["calls"][0]["args"]["prompt"]
    assert call(p) == before
    assert call(p, body, preview["digest"])["calls"] == preview["calls"]


def test_revised_code_checkpoint_includes_current_scope_only(tmp_path):
    from test_chat_delivery import change, order, proposal, result, setup_team

    p = setup_team(tmp_path)
    op = proposal(p)
    result(p, op, change())
    (p[0] / "test_app.py").write_text("# revised baseline")
    plan = call(p, order(p))
    (fresh,) = plan["calls"]
    prompt = fresh["args"]["prompt"]
    assert prompt.startswith("Task refresh for backend")
    assert "1 editable, 0 new, 1 read-only" in prompt
    assert "revised baseline" in prompt and op["token"] not in prompt
    assert "change.md" not in prompt
    assert plan["state"] == "preview"
    assert not call(p)["pending"]
