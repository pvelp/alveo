"""Only an actual private CI receipt can feed a single scoped Balanced repair."""

import json
import os
import subprocess

import pytest
import test_github_transport as transport
from test_balanced import APPROVE, LATER, change, result, runner
from test_chat_delivery import SCOPE, roster, setup_team
from test_github_ci import arguments
from test_github_draft import SCOPE as DRAFT
from test_github_draft import URL
from test_github_transport import github  # noqa: F401
from test_group_advance import advance
from test_team_chat import COORD, FEATURE, call
from typer.testing import CliRunner

from alveo.cli import app


def prepare(tmp_path, monkeypatch, request, conclusion="FAILURE"):
    p = setup_team(tmp_path, spec=True)
    (p[0] / FEATURE / "tasks.md").write_text("- [ ] T001 Implement API in app.py\n")

    def git(*args):
        return subprocess.check_output(
            [
                "git",
                "-c",
                "user.name=Tester",
                "-c",
                "user.email=test@example.invalid",
                "-c",
                "commit.gpgsign=false",
                "-c",
                "core.hooksPath=/dev/null",
                *args,
            ],
            cwd=p[0],
            text=True,
            env={"PATH": os.environ["PATH"], "HOME": str(tmp_path), "GIT_CONFIG_NOSYSTEM": "1"},
        ).strip()

    git("init", "-q", "-b", "feature/api")
    git("add", "app.py", "test_app.py", FEATURE)
    git("commit", "-qm", "base")
    head = git("rev-parse", "HEAD")
    pins = ["--branch", "feature/api", "--head", head, "--required-check", "42:build"]
    monkeypatch.setattr(transport, "HEAD", head)
    remote = request.getfixturevalue("github")
    remote["check"]["conclusion"] = conclusion
    transport.run(p, approval=transport.run(p, pins=pins)["digest"], pins=pins)
    read = transport.run(p, "--follow", pins=pins)
    transport.run(p, "--follow", read["digest"], pins=pins)
    monkeypatch.undo()
    return p, [*arguments(p)[:-1], URL, "--repair", *pins]


def repair(p, args, approval=None, deny=False):
    payload = {
        "draft": DRAFT,
        "coordinator": COORD,
        "threads": roster(p),
        "author": "backend",
        "scope": SCOPE,
    }
    if approval:
        args = [*args, "--approve-plan", approval]
    output = CliRunner().invoke(app, args, input=json.dumps(payload))
    assert "No such option" not in output.output
    assert output.exit_code == (2 if deny else 0), (output.output, output.exception)
    assert "PRIVATE_RESULT" not in output.output
    if not deny:
        return json.loads(output.stdout)


def test_failed_check_to_reviewed_patch(tmp_path, monkeypatch, request):
    p, args = prepare(tmp_path, monkeypatch, request)
    preview = repair(p, args)
    assert not call(p)["pending"] and preview["state"] == "preview"
    assert preview["ci"]["failed"] == ["42:build"]
    repair(p, args, "0" * 64, deny=True)
    sent = repair(p, args, preview["digest"])
    group = sent["group"]
    (author,) = sent["calls"]
    assert "CI" in author["args"]["prompt"] and "42:build" not in author["args"]["prompt"]
    repair(p, args, preview["digest"], deny=True)
    if os.getenv("ALVEO_TEST_CHAT_DOCKER") != "1":
        runner(monkeypatch, "passed", "passed")
    result(p, author, change())
    assert call(p, advance(p, group))["step"] == "review"
    (reviewer,) = call(p, advance(p, group, refresh=True))["calls"]
    assert reviewer["role"] == "quality-reviewer"
    result(p, reviewer, APPROVE, LATER)
    assert call(p, advance(p, group))["state"] == "passed"
    assert "return 0" in (p[0] / "app.py").read_text()


@pytest.mark.parametrize("conclusion", ["SUCCESS", "TIMED_OUT", "CANCELLED"])
def test_only_definite_failures_are_eligible(tmp_path, monkeypatch, request, conclusion):
    p, args = prepare(tmp_path, monkeypatch, request, conclusion)
    repair(p, args, deny=True)


@pytest.mark.parametrize("damage", ["branch", "file", "check", "url", "head"])
def test_repair_rejects_changed_evidence(tmp_path, monkeypatch, request, damage):
    p, args = prepare(tmp_path, monkeypatch, request)
    pin = repair(p, args)["digest"]
    if damage == "branch":
        (p[0] / ".git/HEAD").write_text("ref: refs/heads/different\n")
    elif damage == "file":
        (p[0] / "app.py").write_text("owner edits")
    elif damage == "check":
        args[-1] = "42:another"
    elif damage == "url":
        args[args.index(URL)] = URL + "-other"
    else:
        args[args.index("--head") + 1] = "f" * 40
    repair(p, args, deny=True)
    repair(p, args, pin, deny=True)
    assert not call(p)["pending"]


def test_changed_prompt_bytes_cannot_pass_a_second_clean_snapshot(tmp_path, monkeypatch, request):
    from alveo.providers.runtimes import chat_code

    p, args = prepare(tmp_path, monkeypatch, request)
    original = chat_code.snapshot

    def substitute(root, scope):
        return {**original(root, scope), "app.py": "changed bytes"}

    # github_repair imports snapshot independently of the prompt builder.
    from alveo.providers.backlog import github_repair

    monkeypatch.setattr(github_repair, "snapshot", original)
    monkeypatch.setattr(chat_code, "snapshot", substitute)
    repair(p, args, deny=True)


def test_user_cannot_choose_editable_regression_suite(tmp_path, monkeypatch, request):
    p, args = prepare(tmp_path, monkeypatch, request)
    monkeypatch.setitem(SCOPE, "editable", ["test_app.py"])
    monkeypatch.setitem(SCOPE, "context", ["app.py"])
    repair(p, args, deny=True)
