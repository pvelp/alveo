from rich.text import Text
from typer.testing import CliRunner

from alveo.bootstrap.agent import guide
from alveo.cli import app


def test_regular_assignment_does_not_require_spend_configuration() -> None:
    result = CliRunner().invoke(app, ["run", "batch", "--help"], terminal_width=160)
    assert result.exit_code == 0
    # Typer styles the two leading dashes separately on CI terminals.
    help_text = Text.from_ansi(result.output).plain
    assert "--assign" in help_text and "--parallel" in help_text
    assert "--max-tokens" not in help_text and "--max-cost" not in help_text


def test_chat_guide_leaves_estimates_to_explicit_configuration() -> None:
    artifacts = guide("codex")["files"]
    assert isinstance(artifacts, dict)
    for name, text in artifacts.items():
        if name.endswith("SKILL.md"):
            assert "budget" not in text.lower()


def test_coordinator_uses_the_real_approved_batch_interface() -> None:
    artifacts = guide("codex")["files"]
    assert isinstance(artifacts, dict)
    skill = artifacts[".agents/skills/alveo/SKILL.md"]
    assert "alveo run batch" in skill
    assert "--assign" in skill and "--check" in skill
    assert "Never confirm" in skill


def test_office_request_stays_inside_the_preview_and_approval_protocol():
    skill = guide("codex")["files"][".agents/skills/alveo/SKILL.md"]
    assert "ALVEO office " in skill and "--office --json" in skill
    assert "office.command" in skill and "office.preview" in skill
    assert "Never repair a pin" in skill
