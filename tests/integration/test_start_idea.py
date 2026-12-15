"""One local description leads to the ordinary reviewed startup."""

import json

import pytest
from typer.testing import CliRunner

from alveo.bootstrap.start import StartRequest, start
from alveo.cli import app

IDEA = "Создай технический блог с портфолио, анимациями и плавной прокруткой."


@pytest.mark.parametrize(
    ("idea", "focus", "employee", "skill"),
    [
        (IDEA, "web", "frontend", "test-driven-development"),
        ("Build a REST API for reservations", "api", "backend", "test-driven-development"),
        ("Нужно исправить ошибку на сайте", "bugfix", "frontend", "systematic-debugging"),
        ("Review the API for regressions", "review", "quality-reviewer", "requesting-code-review"),
        ("Make a small tool", "general", "architect", "writing-plans"),
    ],
)
def test_infer_staffing_without_extra_authority(tmp_path, idea, focus, employee, skill):
    root, store = tmp_path / "source", tmp_path / "state"
    root.mkdir()
    preview = start(root, store, StartRequest(idea=idea))
    assert preview["team"]["focus"] == focus
    assert skill in preview["team"]["bindings"][employee]["skills"]
    assert preview["onboarding"]["lifecycle"] == "ai-dlc"
    assert preview["onboarding"]["next"] == "review-request"
    assert not preview["team"]["activated"] and not preview["team"]["granted_permissions"]
    assert not preview["task_sent"] and not preview["roster"]["calls"]
    assert not preview["environment"]["profile"] and not store.exists() and not list(root.iterdir())


def test_refine_without_new_approval_or_extra_files(tmp_path):
    root, store = tmp_path / "site", tmp_path / "store"
    root.mkdir()
    initial = start(root, store, StartRequest(idea=IDEA))
    assert initial["onboarding"]["language"] == "ru"
    assert set(initial["onboarding"]["questions"]) == {"audience", "constraints", "outcome"}
    values = {
        "audience": "Разработчики",
        "constraints": "Без аналитики",
        "outcome": "Читатель открывает статью.",
    }
    request = StartRequest.model_validate({"idea": IDEA, "answers": values, "size": 3})
    preview = start(root, store, request)
    assert not preview["onboarding"]["questions"]
    assert preview["team"]["roles"] == ["frontend", "quality-reviewer"]
    with pytest.raises(ValueError, match="Startup changed"):
        start(root, store, request, initial["digest"])
    assert not list(root.iterdir()) and not store.exists()
    result = start(root, store, request, preview["digest"])
    assert result["changed"] and not result["task_sent"]
    brief = (root / "brief.md").read_text()
    assert IDEA in brief and all(answer in brief for answer in values.values())
    assert "Критерии приёмки" in brief and "клавиатур" in brief and "движен" in brief
    assert "блог" in (root / "request.md").read_text()
    assert (root / "architecture.md").is_file()
    assert "## Открытые вопросы" not in brief


@pytest.mark.parametrize(
    "data",
    [
        {"idea": "  "},
        {"idea": "password: hidden-value"},
        {"idea": "abc\n# hidden-value"},
        {"idea": "Blog", "answers": {"audience": "token: hidden-value"}},
        {"idea": "Blog", "answers": {"extra": "hidden-value"}},
        {"answers": {"audience": "hidden-value"}},
        {
            "idea": "Blog",
            "draft": {
                "goal": "Other",
                "brief": "b",
                "architecture": "a",
                "first": "f",
                "tasks": [],
            },
        },
    ],
)
def test_invalid_ideas_are_never_echoed(tmp_path, data):
    result = CliRunner().invoke(app, ["start", "--root", str(tmp_path)], input=json.dumps(data))
    assert result.exit_code == 2 and "hidden-value" not in result.output
    assert not list(tmp_path.iterdir())


def test_explicit_intent_and_existing_documents_take_priority(tmp_path):
    root = tmp_path / "site"
    root.mkdir()
    for name in ("brief.md", "architecture.md", "tasks.md"):
        (root / name).write_text("Private owner text")
    request = StartRequest(idea="Build a blog", focus="general", size=1)
    output = start(root, tmp_path / "state", request)
    assert output["team"]["size"] == 1 and output["team"]["focus"] == "general"
    assert output["onboarding"]["next"] == "review-existing-backlog"
    assert "Private owner text" not in json.dumps(output)
    assert all(f["operation"] == "preserve" for f in output["documents"]["files"])


def test_installed_one_sentence(wheel_cli, installed_command, tmp_path):
    root, store = tmp_path / "site", tmp_path / "state"
    root.mkdir()
    assert '"idea"' in installed_command(wheel_cli, "start", "--guide")

    def run(*options):
        return json.loads(
            installed_command(
                wheel_cli,
                "start",
                "--root",
                root,
                "--store",
                store,
                *options,
                answers=json.dumps({"idea": IDEA}),
            )
        )

    preview = run()
    assert preview["team"]["focus"] == "web"
    assert not list(root.iterdir()) and not store.exists()
    assert run("--approve-plan", preview["digest"])["changed"]
    assert IDEA in (root / "brief.md").read_text()
    assert not run("--approve-plan", run()["digest"])["changed"]


def test_installed_one_sentence_keeps_speckit(wheel_cli, installed_command, tmp_path):
    root, store = tmp_path / "site", tmp_path / "state"
    feature = root / "specs/001-site"
    feature.mkdir(parents=True)
    rules = root / ".specify/memory/constitution.md"
    rules.parent.mkdir(parents=True)
    rules.write_text("Rules")
    for name in ("spec.md", "plan.md", "tasks.md"):
        (feature / name).write_text("Project " + name)

    def run(*options):
        return json.loads(
            installed_command(
                wheel_cli,
                "start",
                "--root",
                root,
                "--store",
                store,
                *options,
                answers=json.dumps({"idea": "Create a portfolio site"}),
            )
        )

    preview = run()
    assert preview["onboarding"]["provider"] == "spec-kit"
    assert preview["onboarding"]["next"] == "review-spec-kit-feature"
    assert [row["path"] for row in preview["documents"]["files"]] == ["brief.md"]
    run("--approve-plan", preview["digest"])
    assert not (root / "request.md").exists() and not (root / "architecture.md").exists()
    assert all(f.read_text() == "Project " + f.name for f in feature.iterdir())


def test_idea_contains_owner_constraints_in_the_actual_request(tmp_path):
    root, store = tmp_path / "source", tmp_path / "state"
    root.mkdir()
    answers = {"constraints": "Use approved local data only.", "outcome": "Read a post on mobile."}
    request = StartRequest.model_validate(
        {"idea": "Build a blog and a portfolio", "answers": answers}
    )
    preview = start(root, store, request)
    assert preview["onboarding"]["sources"] == {
        "architecture": "architecture.md",
        "backlog": "request.md",
    }
    text = {item["path"]: item["content"] for item in preview["documents"]["files"]}
    assert text["brief.md"].count(request.idea) == 1
    assert "portfolio" in text["request.md"]
    assert all(value in text["request.md"] for value in answers.values())
    assert set(preview["onboarding"]["questions"]) == {"audience"}


def test_inert_markdown_and_ambiguous_intent(tmp_path):
    root, store = tmp_path / "source", tmp_path / "state"
    root.mkdir()
    idea = "# Build a blog about code review"
    preview = start(root, store, StartRequest(idea=idea))
    assert preview["team"]["focus"] == "web"
    for item in preview["documents"]["files"]:
        assert idea not in item["content"]


def test_questions_bind_answers_even_with_preserved_files(tmp_path):
    root, store = tmp_path / "source", tmp_path / "state"
    root.mkdir()
    for path in ("brief.md", "architecture.md", "request.md"):
        (root / path).write_text("Owner")
    request = StartRequest.model_validate({"idea": IDEA, "answers": {"audience": "A"}})
    preview = start(root, store, request)
    changed = StartRequest.model_validate({"idea": IDEA, "answers": {"audience": "B"}})
    with pytest.raises(ValueError, match="Startup changed"):
        start(root, store, changed, preview["digest"])
    assert not store.exists()


def test_explicit_chat_target_only_receives_verified_roles(tmp_path):
    from uuid import UUID

    root, store = tmp_path / "source", tmp_path / "state"
    root.mkdir()
    host = {"projectId": str(UUID(int=20)), "coordinator": str(UUID(int=21))}
    request = StartRequest.model_validate({"idea": IDEA, "size": 3, "host": host})
    preview = start(root, store, request)
    assert len(preview["roster"]["calls"]) == 2
    assert IDEA not in json.dumps(preview["roster"]["calls"], ensure_ascii=False)
    assert not list(root.iterdir()) and not store.exists()
    ready = start(root, store, request, preview["digest"])
    assert ready["roster"]["state"] == "reserved" and not ready["task_sent"]


@pytest.mark.parametrize(
    ("idea", "focus"),
    [
        ("Build an API for a blog", "api"),
        ("Build a blog with an API", "web"),
        ("Сделать API для блога", "api"),
        ("Сделать блог с API", "web"),
    ],
)
def test_first_delivery_target_takes_precedence(tmp_path, idea, focus):
    root, store = tmp_path / "source", tmp_path / "state"
    root.mkdir()
    preview = start(root, store, StartRequest(idea=idea))
    assert preview["team"]["focus"] == focus
    for item in preview["documents"]["files"]:
        assert ".Keep" not in item["content"]
