"""Cold starts must use the public command without registering unrelated tools."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

_RUN = """
import json, os, sys
from pathlib import Path
sys.argv[0] = "alveo"
if os.environ["CLI_TREE"] == "full":
    from typer._completion_classes import completion_init
    from alveo.cli import app as invoke
    completion_init()
else:
    from alveo.cli import main as invoke
try:
    invoke()
finally:
    Path(os.environ["MODULE_LIST"]).write_text(json.dumps(sorted(sys.modules)))
"""

_OTHER = {"alveo.cli.audit", "alveo.cli.learning", "alveo.cli.update", "alveo.cli.openbot"}


def _launch(root: Path, args, data=b"", *, tree="direct", completion=False):
    observed = root.parent / "imports.json"
    observed.unlink(missing_ok=True)
    env = {
        "HOME": str(root.parent),
        "PATH": os.defpath,
        "LANG": "en_US.UTF-8",
        "UV_OFFLINE": "1",
        "NO_COLOR": "1",
        "COLUMNS": "96",
        "MODULE_LIST": str(observed),
        "CLI_TREE": tree,
    }
    if completion:
        env.update(_ALVEO_COMPLETE="complete_bash", COMP_WORDS="alveo ", COMP_CWORD="1")
    command = ["-m", "alveo"] if tree == "module" else ["-c", _RUN]
    outcome = subprocess.run(
        [sys.executable, "-I", *command, *args],
        cwd=root,
        env=env,
        input=data,
        capture_output=True,
        timeout=40,
    )
    modules = set(json.loads(observed.read_text())) if tree != "module" else set()
    return (outcome.returncode, outcome.stdout, outcome.stderr), modules


@pytest.mark.parametrize(
    ("args", "data", "code"),
    [
        (["start", "--help"], b"", 0),
        (["start", "--guide"], b"", 0),
        (["start", "--chat"], b'{"work":{"domain":"custom","size":1,"idea":"Exhibition"}}', 0),
        (["start"], b"", 2),
        (["start", "--chat"], b'{"idea":"A","idea":"B"}', 2),
        (["start", "--size", "no"], b"", 2),
        (["start", "--unknown"], b"", 2),
    ],
)
def test_direct_start_matches_public_command(tmp_path, args, data, code):
    root = tmp_path / "practice"
    root.mkdir()
    expected, all_modules = _launch(root, args, data, tree="full")
    assert expected[0] == code and _OTHER <= all_modules
    result, modules = _launch(root, args, data)
    assert result == expected and not list(root.iterdir())
    assert "alveo.cli.start" in modules
    assert modules.isdisjoint(_OTHER)
    if "--guide" in args or "--help" in args:
        assert modules.isdisjoint(
            {"alveo.bootstrap.start", "alveo.bootstrap.project", "alveo.registry.superpowers"}
        )


def test_same_plan_works_across_entry_points_and_preserves_existing_files(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    path = root / "index.html"
    path.write_bytes(b"<h1>Initial</h1>")
    goal = b'{"idea":"Build a portfolio with a technical blog."}'
    preview, _ = _launch(root, ["start"], goal, tree="full")
    assert preview[0] == 0
    for mode in ("direct", "module"):
        assert _launch(root, ["start"], goal, tree=mode)[0] == preview
    token = json.loads(preview[1])["digest"]
    args = ["start", "--approve-plan", token]
    stale, _ = _launch(root, args, b'{"idea":"Design a different website"}')
    assert stale[0] == 2 and list(root.iterdir()) == [path]
    saved, modules = _launch(root, args, goal)
    assert saved[0] == 0 and modules.isdisjoint(_OTHER)
    assert modules.isdisjoint(
        {"alveo.orchestration.coordinator_waves", "alveo.orchestration.project_chats"}
    )
    setup = json.loads(saved[1])
    assert setup["state"] == "ready" and setup["task_sent"] is False
    old = {f: f.read_bytes() for f in root.rglob("*") if f.is_file()}
    chat = ["start", "--chat"]
    resumed, _ = _launch(root, chat, goal, tree="module")
    assert resumed == _launch(root, chat, goal, tree="full")[0]
    assert resumed[0] == 0 and json.loads(resumed[1])["state"] == "resume"
    assert path.read_bytes() == b"<h1>Initial</h1>"
    assert old == {f: f.read_bytes() for f in root.rglob("*") if f.is_file()}


def test_direct_help_does_not_mutate_a_preloaded_application(monkeypatch, capsys):
    from alveo.cli import app, main

    before = tuple(app.registered_commands), tuple(app.registered_groups)
    for path in (["start", "--help"], ["--help"], ["start", "--help"]):
        monkeypatch.setattr(sys, "argv", ["alveo", *path])
        monkeypatch.setenv("NO_COLOR", "1")
        with pytest.raises(SystemExit) as stopped:
            main()
        assert stopped.value.code == 0
        out = capsys.readouterr().out
        assert ("office" in out) == (path == ["--help"])
        assert (tuple(app.registered_commands), tuple(app.registered_groups)) == before


def test_preloaded_callback_also_applies_to_start(monkeypatch, capsys):
    from alveo.cli import app, main

    invoked = []
    monkeypatch.setattr(app, "registered_callback", None)

    @app.callback()
    def observe():
        invoked.append("start")

    monkeypatch.setattr(sys, "argv", ["alveo", "start", "--guide"])
    with pytest.raises(SystemExit) as stopped:
        main()
    assert stopped.value.code == 0 and "alveo start" in capsys.readouterr().out
    assert invoked == ["start"]


def test_shell_completion_and_other_commands_still_have_the_full_tree(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    for args, completion in [(["start"], True), (["--help"], False), (["--version"], False)]:
        expected, _ = _launch(root, args, tree="full", completion=completion)
        actual, modules = _launch(root, args, completion=completion)
        assert _OTHER <= modules and actual == expected and actual[0] == 0
        if completion:
            assert b"start" in actual[1] and b"office" in actual[1]
    assert not list(root.iterdir())
