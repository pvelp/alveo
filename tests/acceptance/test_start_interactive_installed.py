"""Use the installed command in a real terminal with no provider clients."""

import os
import pty
import select
import subprocess
import time


def test_installed_start_in_terminal(wheel_cli, installed_command, tmp_path):
    root, store = tmp_path.resolve() / "project", tmp_path.resolve() / "store"
    root.mkdir()
    command = [wheel_cli, "start", "--root", root, "--store", store]
    preview = installed_command(*command, "Build a blog", answers="yes\n")
    assert "Preview only" in preview and not list(root.iterdir()) and not store.exists()

    master, slave = pty.openpty()
    transcript = bytearray()

    def wait_for(text):
        deadline = time.monotonic() + 30
        while text not in transcript:
            remaining = deadline - time.monotonic()
            assert remaining > 0 and select.select([master], [], [], remaining)[0], transcript
            transcript.extend(os.read(master, 8192))

    try:
        with subprocess.Popen(
            command,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            cwd=root,
            start_new_session=True,
            env={"HOME": str(root.parent), "PATH": str(wheel_cli.parent), "NO_COLOR": "1"},
        ) as process:
            try:
                wait_for(b"What would you like to build?")
                os.write(master, b"Build a blog\nyes\n")
                wait_for(b"[no]: ")
                assert b"Apply local setup?" in transcript
                assert b"frontend" in transcript and b"request.md" in transcript
                # A pasted second line cannot confirm an unseen plan.
                assert not select.select([master], [], [], 0.3)[0]
                assert not list(root.iterdir()) and not store.exists()
                os.write(master, b"yes\n")
                wait_for(b"Local setup ready.")
                assert process.wait(timeout=10) == 0
            finally:
                if process.poll() is None:
                    process.kill()
    finally:
        os.close(slave)
        os.close(master)
    assert (root / ".alveo/project.json").is_file() and store.is_dir()
    assert "Build a blog" in (root / "brief.md").read_text()


def test_installed_native_advice_and_default_journal(wheel_cli, installed_command, tmp_path):
    import json

    (tmp_path / "go.mod").write_text("module example\ngo 1.22\n")
    text = installed_command(wheel_cli, "start", "Add search", "--prepare")
    assert "go test ./..." in text and "No automatic test environment" in text
    assert "Preview only" in text and not (tmp_path / ".alveo").exists()
    request = json.dumps({"idea": "Add search"})
    preview = json.loads(installed_command(wheel_cli, "start", answers=request))
    assert preview["team"]["focus"] == "api"
    result = json.loads(
        installed_command(wheel_cli, "start", "--approve-plan", preview["digest"], answers=request)
    )
    assert result["changed"] and not result["task_sent"]
    report = json.loads(installed_command(wheel_cli, "team", "resume", "--json"))
    assert report["stack"] == preview["stack"]
    status = json.loads(installed_command(wheel_cli, "team", "chat", "--status"))
    assert not status["pending"] and not status["members"]


def test_installed_chat_goal_and_return(wheel_cli, installed_command, tmp_path):
    import json

    root = tmp_path.resolve() / "project"
    root.mkdir()
    original = "Existing project overview"
    (root / "brief.md").write_text(original)
    guide = installed_command(wheel_cli, "start", "--guide")
    assert "alveo start --chat" in guide and '"profile":null' in guide

    def request(idea, *extra):
        result = installed_command(
            wheel_cli, "start", "--chat", "--root", root, *extra, answers=json.dumps({"idea": idea})
        )
        return json.loads(result)

    goal = "Хочу блог о разработке"
    proposal = request(goal)
    assert proposal["state"] == "preview"
    assert proposal["team"]["focus"] == "web"
    assert not (root / ".alveo").exists()
    ready = request(goal, "--approve-plan", proposal["digest"])
    assert ready["state"] == "ready" and not ready["task_sent"]
    assert (root / ".agents/skills/alveo/SKILL.md").read_text() == guide
    assert (root / "brief.md").read_text() == original
    snapshot = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    again = request("Что дальше?")
    assert again["state"] == "resume" and not again["changed"]
    assert again["status"]["next"]["detail"]
    assert {p: p.read_bytes() for p in root.rglob("*") if p.is_file()} == snapshot
