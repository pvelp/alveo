import json
from pathlib import Path

import pytest
from runtime_clients import ROUTE, TOKEN
from runtime_clients import app as app
from runtime_clients import listener as listener
from runtime_clients import worker as worker
from typer.testing import CliRunner

from alveo.cli import app as cli

IDEA = "Хочу блог с анимацией при прокрутке."
QUESTIONS = '{"questions":["Кто читатель?","Что анимировать?"]}'
DRAFT = json.dumps(
    {
        "title": "Технический блог",
        "goal": "Делиться опытом.",
        "audience": "Инженеры.",
        "scope": ["Блог и портфолио"],
        "experience": ["Прокрутка с анимацией"],
        "constraints": [],
        "acceptance": ["Без анимации весь текст читается."],
        "suggestions": ["Подсветка строки."],
        "open_questions": [],
    },
    ensure_ascii=False,
)


@pytest.fixture
def project(tmp_path, monkeypatch):
    folder = tmp_path.resolve() / "project"
    folder.mkdir()
    monkeypatch.chdir(folder)
    monkeypatch.setattr("alveo.cli.brief._interactive", lambda: True)
    monkeypatch.setattr("alveo.providers.runtimes.brief._home", lambda: tmp_path.resolve())
    return folder


def replies(listener, *values):
    answers = iter(values or (QUESTIONS, DRAFT))
    listener.replies[ROUTE + "/deliveries/d-42"] = (
        200,
        lambda: {"id": "d-42", "status": "completed", "answer": next(answers)},
    )


def run(*lines, runtime="openbot"):
    return CliRunner().invoke(cli, ["brief", "--runtime", runtime], input="\n".join(lines) + "\n")


def posts(listener):
    return [body for method, _, body in listener.calls if method == "POST"]


def test_new_brief_preview_and_confirm(project, listener):
    (project / "private.txt").write_text("unselected")
    replies(listener)
    result = run(IDEA, "y", "Инженеры", "", "y", "y")
    assert result.exit_code == 0, (result.output, result.exception)
    first, second = posts(listener)
    assert first["clientMessageId"] != second["clientMessageId"]
    assert result.output.count("Ревью") >= 2 and result.output.count("r_1") >= 2
    for message in (first, second):
        assert message["text"] in result.output
        assert IDEA in message["text"] and "unselected" not in message["text"]
    assert "Инженеры" not in first["text"] and "Инженеры" in second["text"]
    file = project / "brief.md"
    assert file.read_text() in result.output and "Что анимировать?" in file.read_text()
    assert file.stat().st_mode & 0o777 == 0o600
    assert {p.name for p in project.iterdir()} == {"brief.md", "private.txt"}
    assert TOKEN not in result.output


@pytest.mark.parametrize(
    ("inputs", "count"),
    [
        (["n"], 0),
        (["y", "n"], 0),
        (["y", "y", "", "", "n"], 1),
        (["y", "y", "", "", "y", "n"], 2),
    ],
)
def test_decline_at_each_boundary(project, listener, inputs, count):
    Path("brief.md").write_text(IDEA)
    replies(listener)
    result = run(*inputs)
    assert result.exit_code == 0 and "Cancelled" in result.output
    assert len(posts(listener)) == count and not Path("brief.proposed.md").exists()
    assert Path("brief.md").read_text() == IDEA
    if len(inputs) == 1:
        assert IDEA not in result.output


def test_uncertain_delivery_blocks_duplicate(project, listener):
    listener.replies[ROUTE + "/messages"] = (0, None)
    for _ in range(2):
        result = run(IDEA, "y")
        assert result.exit_code != 0 and "pending" in result.output.lower()
    assert len(posts(listener)) == 1 and not list(project.iterdir())
    (marker,) = (project.parent / ".alveo-briefs").glob("*.pending")
    assert not marker.read_bytes()


def test_existing_brief_preserved(project, listener):
    original = (IDEA + "\r\nСтраница проектов.").encode()
    Path("brief.md").write_bytes(original)
    replies(listener, '{"questions":[]}', DRAFT)
    result = run("y", "y", "y", "y")
    assert result.exit_code == 0, (result.output, result.exception)
    assert Path("brief.md").read_bytes() == original
    proposed = Path("brief.proposed.md").read_text()
    assert proposed in result.output and IDEA in proposed
    assert run("y").exit_code != 0
    assert Path("brief.proposed.md").read_text() == proposed
    assert len(posts(listener)) == 2


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "large", "secret"])
def test_unsafe_input_never_sent(project, listener, kind):
    other = project.parent / "other"
    other.write_text("token: confidential")
    source = project / "brief.md"
    if kind == "symlink":
        source.symlink_to(other)
    elif kind == "hardlink":
        source.hardlink_to(other)
    else:
        source.write_text("x" * 17000 if kind == "large" else other.read_text())
    result = run("y", "y")
    assert result.exit_code and not listener.calls and "confidential" not in result.output


def test_stale_source_stops_during_round_trip(project, listener):
    Path("brief.md").write_text(IDEA)

    def change():
        Path("brief.md").write_text("new")
        return {"id": "d-42", "status": "completed", "answer": QUESTIONS}

    listener.replies[ROUTE + "/deliveries/d-42"] = (200, change)
    result = run("y", "y", "", "", "y", "y")
    assert result.exit_code and "changed" in result.output
    assert len(posts(listener)) == 1 and not Path("brief.proposed.md").exists()
    assert Path("brief.md").read_text() == "new"


def test_output_conflict_during_publication(project, listener, monkeypatch):
    from alveo.storage._atomic import rename_no_replace

    def race(fd, temp, dest, target):
        Path(target).write_text("owned")
        rename_no_replace(fd, temp, dest, target)

    monkeypatch.setattr("alveo.cli.brief.rename_no_replace", race)
    replies(listener)
    result = run(IDEA, "y", "", "", "y", "y")
    assert result.exit_code and Path("brief.md").read_text() == "owned"
    assert list(project.iterdir()) == [project / "brief.md"]


@pytest.mark.parametrize(
    ("values", "count"),
    [
        (['{"questions":["private\\u001b[0m"]}'], 1),
        ([QUESTIONS, '{"title":"private"}'], 2),
    ],
)
def test_bad_answer_is_not_echoed_or_saved(project, listener, values, count):
    replies(listener, *values)
    result = run(IDEA, "y", "", "", "y", "y")
    assert result.exit_code and "private" not in result.output.split("Waiting")[-1]
    assert len(posts(listener)) == count and not list(project.iterdir())


def test_no_unsafe_followup(project, listener):
    replies(listener)
    result = run(IDEA, "y", "secret: confidential", "", "y", "y")
    assert result.exit_code and len(posts(listener)) == 1 and not list(project.iterdir())


def test_codex_two_private_profiles(project, worker):
    root = worker.home.parent
    second = root / "draft-worker"
    second.mkdir(mode=0o700)
    profile = second / ".codex"
    profile.mkdir(mode=0o700)
    (profile / "auth.json").write_text("other-synthetic-login")
    (profile / "auth.json").chmod(0o600)
    (root / "response").write_text(QUESTIONS)
    (root / "draft-response").write_text(DRAFT)
    setup = [IDEA, str(worker.binary), str(worker.boundary), str(worker.home)]
    assert run(*setup, str(worker.home), "y", runtime="codex").exit_code != 0
    assert not (root / "sent").exists()
    result = run(*setup, str(second), "y", "Инженеры", "", "y", "y", runtime="codex")
    assert result.exit_code == 0, (result.output, result.exception)
    for name in ("prompt", "draft-prompt"):
        text = (root / name).read_text()
        assert text in result.output and IDEA in text and "summary" in text
        assert str(root) not in text and "synthetic-login" not in text
    assert "Инженеры" in (root / "draft-prompt").read_text()
    assert (project / "brief.md").read_text() in result.output


def test_installed_brief(wheel_cli, installed_command, tmp_path):
    import subprocess

    help_text = installed_command(wheel_cli, "brief", "--help")
    assert "openbot" in help_text and "codex" in help_text
    result = subprocess.run(
        [wheel_cli, "brief"],
        cwd=tmp_path,
        input="example\ny\ny\ny\n",
        text=True,
        capture_output=True,
        timeout=15,
    )
    assert result.returncode and "interactive terminal" in result.stderr
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("published", [True, False])
def test_substituted_temp_file_is_preserved(project, monkeypatch, published):
    import os

    from alveo.cli.brief import _save
    from alveo.storage._atomic import rename_no_replace

    def reuse(fd, temp, dest, target):
        rename_no_replace(fd, temp, dest, target)
        Path(temp).write_text("replacement")

    def current():
        if not published:
            for temp in project.glob(".brief-*.tmp"):
                temp.rename("elsewhere")
                temp.write_text("replacement")

    monkeypatch.setattr("alveo.cli.brief.rename_no_replace", reuse)
    fd = os.open(".", os.O_DIRECTORY)
    try:
        if published:
            _save(fd, "brief.md", IDEA, current)
        else:
            with pytest.raises(ValueError):
                _save(fd, "brief.md", IDEA, current)
    finally:
        os.close(fd)
    (temp,) = project.glob(".brief-*.tmp")
    assert temp.read_text() == "replacement"


def test_pending_codex_recovery(project, worker):
    from alveo.providers.runtimes.brief import Message, PendingDelivery, _claim

    with pytest.raises(PendingDelivery):
        with _claim(project) as acquire:
            acquire()
            raise OSError
    message = Message.codex(worker, worker.identity(), "Write questions.")
    with pytest.raises(PendingDelivery, match=r"\.pending"):
        message.send(project, lambda: None)
    assert not (project.parent / "sent").exists()


def test_choose_one_recipient_and_stop_if_it_changes(project, listener):
    from runtime_clients import AGENT

    agents = [{"id": "other", "name": "Other"}, AGENT]
    listener.replies["/v1/agents"] = (200, agents)

    def change():
        agents[1] = {**AGENT, "name": "New recipient"}
        return {"id": "d-42", "status": "completed", "answer": QUESTIONS}

    listener.replies[ROUTE + "/deliveries/d-42"] = (200, change)
    result = run(IDEA, "2", "y", "", "", "y", "y")
    assert result.exit_code and not list(project.iterdir())
    assert "Other" in result.output and "Ревью" in result.output
    assert [path for method, path, _ in listener.calls if method == "POST"] == [ROUTE + "/messages"]


def test_pending_store_must_be_private(project, listener):
    private = project.parent / ".alveo-briefs"
    private.mkdir()
    private.chmod(0o755)
    result = run(IDEA, "y")
    assert result.exit_code and not posts(listener) and not list(private.iterdir())


def test_escaped_unicode_screened_by_pinned_wire_before_display(project, listener):
    replies(listener, json.dumps({"questions": ["Привет?"]}))
    result = run(IDEA, "y")
    assert result.exit_code and "Привет?" not in result.output
    assert len(posts(listener)) == 1 and not list(project.iterdir())
    assert "literal UTF-8" in posts(listener)[0]["text"]


def test_read_completion_without_resending(project, listener):
    responses = iter(
        [
            {"id": "d-42", "status": "running", "answer": None},
            {"id": "d-42", "status": "completed", "answer": QUESTIONS},
        ]
    )
    listener.replies[ROUTE + "/deliveries/d-42"] = (200, lambda: next(responses))
    result = run(IDEA, "y", "", "", "n")
    assert result.exit_code == 0 and len(posts(listener)) == 1
    assert "Что анимировать?" in result.output and not list(project.iterdir())
