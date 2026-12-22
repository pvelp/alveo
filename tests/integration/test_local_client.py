"""Check the exact local plugin path and its installed chat protocol."""

import json
from pathlib import Path

from typer.testing import CliRunner

from alveo.cli import app

ROOT = Path(__file__).parents[2] / "integrations" / "codex"


def test_portable_entry_point():
    listing = json.loads((ROOT / ".agents/plugins/marketplace.json").read_text())
    (item,) = listing["plugins"]
    assert item["policy"]["installation"] == "AVAILABLE"
    folder = (ROOT / item["source"]["path"]).resolve()
    assert folder.parent == ROOT / "plugins"
    plugin = json.loads((folder / ".codex-plugin/plugin.json").read_text())
    assert plugin["name"] == item["name"] == "alveo"
    assert "hooks" not in plugin and "mcpServers" not in plugin
    skill = (folder / plugin["skills"] / "alveo-start/SKILL.md").read_text()
    assert "alveo start --chat" in skill and "alveo start --guide" in skill
    assert "--approve-plan" in skill and "resume" in skill
    assert len(skill.encode()) < 2200


def test_one_sentence_and_return(tmp_path):
    runner = CliRunner()
    root, store = tmp_path / "site", tmp_path / "store"
    root.mkdir()
    store.mkdir(mode=0o700)
    args = ["start", "--chat", "--root", str(root), "--store", str(store)]
    goal = json.dumps({"idea": "Хочу сайт с портфолио и техническим блогом."}, ensure_ascii=False)

    def invoke(*extra, text=goal):
        answer = runner.invoke(app, [*args, *extra], input=text)
        assert answer.exit_code == 0, answer.output
        return json.loads(answer.stdout)

    preview = invoke()
    assert preview["state"] == "preview" and preview["mode"] == "balanced"
    assert not list(root.iterdir())
    setup = invoke("--approve-plan", preview["digest"])
    assert setup["state"] == "ready" and not setup["task_sent"]
    returned = invoke(text=json.dumps({"idea": "Продолжи проект"}))
    assert returned["state"] == "resume" and not returned["changed"]
    assert returned["next_action"] and not returned["task_sent"]
