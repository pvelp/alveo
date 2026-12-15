"""A ready feature row becomes a reviewable proposal, never a dispatch by itself."""

import json

import pytest
from test_team_chat import ARCH, COORD, DEV, FEATURE, QA, ROSTER, approve, call, site, thread
from typer.testing import CliRunner

from alveo.cli import app

WEB = (
    "В src/lib/list.ts реализовать функцию. Скрыть data.draft === true. "
    "В tests/list.test.ts проверить фильтр через node:test. Сборка Astro проверяется отдельно."
)
ASTRO = "Описать в src/content.config.ts коллекции Markdown и проверить сборку."
AUTO = {"action": "assign", "mode": "balanced", "feature": FEATURE, "code": "auto"}


def setup(tmp_path, summary=WEB):
    p = site(tmp_path, spec=True)
    (p[0] / FEATURE / "tasks.md").write_text(
        f"- [ ] T006 [US3] {summary}\n- [ ] T001 After T006 {ASTRO}\n"
    )
    members = {"backend": DEV, "frontend": ARCH, "quality-reviewer": QA}
    attach = {role: thread(p, ident) for role, ident in members.items()}
    approve(p, {**ROSTER, "roles": list(members), "attach": attach})
    return p, {**AUTO, "threads": list(attach.values())}


@pytest.mark.parametrize(
    "summary,profile,author,files",
    [
        (WEB, "web", ARCH, ["src/lib/list.ts", "tests/list.test.ts"]),
        ("Create `feed.py` and `test_feed.py`.", "unittest", DEV, ["feed.py", "test_feed.py"]),
    ],
)
def test_auto_plans_one_new_module_with_tests(tmp_path, summary, profile, author, files):
    p, body = setup(tmp_path, summary)
    before = call(p)
    plan = call(p, body)
    assert plan["state"] == "preview" and call(p) == before
    (op,) = plan["calls"]
    assert op["task"] == "T006" and op["args"]["threadId"] == author
    assert plan["operation"]["grant"]["reviewer"] == QA
    scope = plan["operation"]["pending"][0]["code"]["scope"]
    assert scope == {"profile": profile, "create": files, "editable": [], "context": []}
    assert call(p, body) == plan
    assert call(p, body, plan["digest"])["state"] == "reserved"
    assert not any((p[0] / name).exists() for name in files)


def test_existing_target_or_changed_backlog_never_inherits_auto_approval(tmp_path):
    p, body = setup(tmp_path)
    plan = call(p, body)
    path = p[0] / "src/lib/list.ts"
    path.parent.mkdir(parents=True)
    path.write_text("owner-only")
    call(p, body, plan["digest"], deny=True)
    call(p, body, deny=True)
    assert path.read_text() == "owner-only"
    path.unlink()
    tasks = p[0] / FEATURE / "tasks.md"
    tasks.write_text(tasks.read_text().replace("list.ts", "entries.ts"))
    call(p, body, plan["digest"], deny=True)
    assert not call(p)["pending"]


@pytest.mark.parametrize(
    "summary",
    [
        "Add only src/app.ts",
        "Create src/app.py and tests/app.test.ts",
        "Create src/app.ts, package.json and tests/app.test.ts",
        "Read ../app.ts and create tests/app.test.ts",
        "Create .env.ts with tests/app.test.ts",
        "Create src/app.ts with tests/app.test.ts and src/Index.astro",
        "Use src/app.ts and tests/app.test.ts. Run astro build.",
        "Make docs for an idea.",
    ],
)
def test_auto_rejects_unsuitable_scopes(tmp_path, summary):
    p, body = setup(tmp_path, summary)
    call(p, body, deny=True)
    assert not call(p)["pending"]


def test_reject_incompatible_explicit_web_scope_before_approval(tmp_path):
    p, body = setup(tmp_path, ASTRO)
    body.update(
        coordinator=COORD, code={"T006": {"profile": "web", "create": ["list.ts", "list.test.ts"]}}
    )
    args = ["team", "chat", "--root", str(p[0]), "--store", str(p[1])]
    result = CliRunner().invoke(app, args, input=json.dumps(body))
    assert result.exit_code == 2 and "Astro" in result.output and "separate" in result.output
    assert not call(p)["pending"]


def test_auto_does_not_replace_text_guided_or_a_busy_developer(tmp_path):
    p, body = setup(tmp_path)
    for extra in (
        {"mode": "guided"},
        {"assigned": {"T006": "backend"}},
        {"feature": None, "request": "test.md"},
    ):
        call(p, {**body, **extra}, deny=True)
    body["threads"][1]["status"] = "active"
    call(p, body, deny=True)
    assert not call(p)["pending"]


def test_data_filename_is_a_real_target(tmp_path):
    p, body = setup(tmp_path, "Add data.ts and data.test.ts for records where item.draft === true.")
    (job,) = call(p, body)["operation"]["pending"]
    assert set(job["code"]["scope"]["create"]) == {"data.ts", "data.test.ts"}


def test_missing_web_target_blocks_mismatched_standalone_scope(tmp_path):
    p, body = setup(tmp_path, "Create src/widgets/card.ts and tests/card.test.ts.")
    body["code"] = {"T006": {"profile": "web", "create": ["different.ts", "tests/card.test.ts"]}}
    call(p, body, deny=True)
    assert not call(p)["pending"]


def test_referenced_source_never_becomes_automatic_read_access(tmp_path):
    p, body = setup(tmp_path, "Add src/feed.ts, src/other.ts and tests/feed.test.ts.")
    path = p[0] / "src"
    path.mkdir()
    (path / "other.ts").symlink_to(p[0] / FEATURE / "tasks.md")
    call(p, body, deny=True)
    assert not call(p)["pending"]


def test_explicit_context_and_text_only_remain_available(tmp_path):
    p, body = setup(tmp_path, "Use src/input.ts to create tests/feature.test.ts.")
    (p[0] / "src").mkdir()
    (p[0] / "src/input.ts").write_text("export const name = 'Feed';")
    body["code"] = {
        "T006": {"profile": "web", "context": ["src/input.ts"], "create": ["tests/feature.test.ts"]}
    }
    assert call(p, body)["state"] == "preview"
    (p[0] / FEATURE / "tasks.md").write_text("- [ ] T006 " + ASTRO + "\n")
    assert (
        call(p, {"action": "assign", "threads": body["threads"], "feature": FEATURE})["state"]
        == "preview"
    )


@pytest.mark.parametrize(
    "requirement",
    [
        "Run the Astro production build.",
        "Configure Astro collections.",
        "Make an Astro build.",
        "Выполнить статическую сборку Astro.",
        "Настроить коллекции Astro.",
        "Astro build is tested separately. Then run astro check.",
    ],
)
def test_unsupported_framework_step_stops_preview(tmp_path, requirement):
    p, body = setup(tmp_path, "Create src/app.ts and tests/app.test.ts. " + requirement)
    call(p, body, deny=True)
    assert not call(p)["pending"]


@pytest.mark.parametrize(
    "note",
    [
        "Astro build is tested separately.",
        "This standalone module is for an Astro site.",
        "Интеграция и сборка Astro проверяются отдельно.",
    ],
)
def test_separate_integration_note_is_not_a_build_request(tmp_path, note):
    p, body = setup(tmp_path, "Create src/app.ts and tests/app.test.ts. " + note)
    assert call(p, body)["state"] == "preview"
    assert not call(p)["pending"]


def test_explicit_scope_cannot_skip_a_root_source_name(tmp_path):
    p, body = setup(tmp_path, "Create app.ts and tests/card.test.ts using Node.js.")
    body["code"] = {"T006": {"profile": "web", "create": ["different.ts", "tests/card.test.ts"]}}
    call(p, body, deny=True)
    body["code"]["T006"]["create"][0] = "app.ts"
    assert call(p, body)["state"] == "preview"


def test_runtime_name_is_not_a_file(tmp_path):
    p, body = setup(tmp_path, "Create app.ts and tests/card.test.ts using Node.js.")
    plan = call(p, body)
    scope = plan["operation"]["pending"][0]["code"]["scope"]
    assert scope["create"] == ["app.ts", "tests/card.test.ts"]


def test_delimited_runtime_like_names_remain_exact_files(tmp_path):
    p, body = setup(tmp_path, "Create `app.ts`, `node.js` and tests/node.js.test.ts using Node.js.")
    plan = call(p, body)
    scope = plan["operation"]["pending"][0]["code"]["scope"]
    assert scope["create"] == ["app.ts", "node.js", "tests/node.js.test.ts"]
    body["code"] = {"T006": {"profile": "web", "create": ["app.ts", "tests/node.js.test.ts"]}}
    call(p, body, deny=True)


def batch(tmp_path, other="Architect creates model.py and test_model.py"):
    from test_chat_delivery import ROLES

    p = site(tmp_path, spec=True)
    attach = {role: thread(p, ident) for role, ident in {**ROLES, "qa": QA}.items()}
    approve(p, {**ROSTER, "roles": list(attach), "attach": attach})
    (p[0] / FEATURE / "tasks.md").write_text(
        "- [ ] T001 [P] Create api.py and test_api.py\n"
        f"- [ ] T002 [P] {other}\n"
        "- [ ] T003 After T001 create next.py and test_next.py\n"
    )
    return p, {**AUTO, "threads": list(attach.values()), "code": "auto-group"}


def test_group_is_a_single_exact_preview_and_the_old_auto_stays_single(tmp_path):
    p, body = batch(tmp_path)
    assert len(call(p, {**body, "code": "auto"})["calls"]) == 1
    before = call(p)
    plan = call(p, body)
    assert call(p) == before and plan["state"] == "preview"
    assert [(item["task"], item["role"]) for item in plan["calls"]] == [
        ("T001", "backend"),
        ("T002", "architect"),
    ]
    first, second = plan["calls"]
    assert "model.py" not in first["args"]["prompt"] and "api.py" not in second["args"]["prompt"]
    assert call(p, body, plan["digest"])["state"] == "reserved"
    call(p, body, plan["digest"], deny=True)


@pytest.mark.parametrize(
    "other",
    [
        "Architect creates api.py and test_api.py",
        "Architect creates x.ts and x.test.ts",
        "Architect creates next.py",
        "Build another service in other.py and tests/test_other.py",
        "Architect after T001 in other.py and test_other.py",
    ],
)
def test_group_excludes_incompatible_rows(tmp_path, other):
    p, body = batch(tmp_path, other)
    assert [op["task"] for op in call(p, body)["calls"]] == ["T001"]


@pytest.mark.parametrize("damage", ["busy", "override", "existing", "guided", "changed"])
def test_group_reservation_checks_every_selected_row(tmp_path, damage):
    p, body = batch(tmp_path)
    plan = call(p, body)
    if damage == "busy":
        next(t for t in body["threads"] if t["id"] == ARCH)["status"] = "active"
    elif damage == "override":
        body["assigned"] = {"T001": "backend"}
    elif damage == "existing":
        (p[0] / "model.py").write_text("private")
    elif damage == "guided":
        body["mode"] = "guided"
    else:
        path = p[0] / FEATURE / "tasks.md"
        path.write_text(path.read_text().replace("model.py", "new.py"))
    call(p, body, plan["digest"], deny=True)
    assert not call(p)["pending"]


def test_group_can_fill_free_slot_after_incompatible_independent_row(tmp_path):
    p, body = batch(tmp_path, "QA creates x.ts and tests/x.test.ts")
    next(t for t in body["threads"] if t["id"] == QA)["status"] = "active"
    path = p[0] / FEATURE / "tasks.md"
    path.write_text(path.read_text().replace("After T001 create", "[P] Architect creates"))
    assert [op["task"] for op in call(p, body)["calls"]] == ["T001", "T003"]
