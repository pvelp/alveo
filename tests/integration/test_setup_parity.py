import json
import stat
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

from alveo.bootstrap import wizard
from alveo.cli import app


def _input(*choices: str) -> str:
    return "\n".join((*choices, ""))


def _personal(*, project_id: str = "personal", runtime: str = "generic") -> str:
    return _input(
        "standalone",
        project_id,
        "none",
        runtime,
        "skip",
        "skip",
        "skip",
        "skip",
        "skip",
        "skip",
        "skip",
    )


def test_agent_wizard_resumes_and_matches_the_reviewed_proposal(tmp_path: Path) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    journal = tmp_path / "agent-journal"
    runner = CliRunner()
    command = ["agent", "create", "--root", str(root)]
    interrupted = runner.invoke(
        app, [*command, "--session", str(journal)], input=_input("studio", "reviewer")
    )
    assert interrupted.exit_code == 1, interrupted.output
    marker = "sk-" + "syntheticcredentialsforrolemission"
    quoted = "synthetic-value-in-quoted-assignment"
    wizard_result = runner.invoke(
        app,
        [*command, "--resume", str(journal), "--capability", "review-context"],
        input=_input(
            "back",
            "independent-reviewer",
            "skip",
            marker,
            json.dumps({"api_key": quoted}),
            "Review the evidence.",
            "review-context",
        ),
    )
    assert wizard_result.exit_code == 0, wizard_result.output
    preview = json.loads(wizard_result.stdout)
    assert preview["definitions"][0]["definition"]["identity"]["id"] == "independent-reviewer"
    assert preview["granted_permissions"] == []
    assert marker not in wizard_result.output
    assert quoted not in wizard_result.output
    assert all(marker.encode() not in item.read_bytes() for item in journal.iterdir())
    assert all(quoted.encode() not in item.read_bytes() for item in journal.iterdir())
    assert list(root.iterdir()) == []
    config = root / "proposal.json"
    config.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "definitions": [
                    {
                        "kind": "role",
                        "identity": {
                            "namespace": "studio",
                            "id": "independent-reviewer",
                            "version": "1.0.0",
                        },
                        "fields": {
                            "mission": "Review the evidence.",
                            "capabilities": ["review-context"],
                        },
                    }
                ],
            }
        )
    )
    ci = runner.invoke(
        app,
        [*command, "--config", config.name, "--non-interactive", "--capability", "review-context"],
    )
    assert ci.exit_code == 0, ci.output
    assert json.loads(ci.stdout) == preview
    wrong_form = runner.invoke(
        app, ["team", "create", "--root", str(root), "--resume", str(journal), "--non-interactive"]
    )
    assert wrong_form.exit_code == 2 and "another wizard" in wrong_form.stderr


def test_team_wizard_validates_pinned_worker_and_independent_reviewer(tmp_path: Path) -> None:
    runner = CliRunner()
    args = ["team", "create", "--root", str(tmp_path)]
    journal = tmp_path / "team-journal"
    members = "worker:alveo:backend:1.0.0:worker,reviewer:alveo:qa:1.0.0:reviewer"
    result = runner.invoke(
        app,
        [*args, "--session", str(journal)],
        input=_input(
            "studio",
            "delivery",
            "skip",
            "Coordinate reviewed changes.",
            "fixed",
            "spec-driven",
            "independent-agent",
            "default",
            "2",
            members,
        ),
    )
    assert result.exit_code == 0, result.output
    preview = json.loads(result.stdout)
    team = preview["definitions"][0]["definition"]
    assert [member["duty"] for member in team["members"]] == ["worker", "reviewer"]
    assert team["max_total_agents"] == 2
    assert team["max_parallel_agents"] == 1
    assert {item["identity"]["id"] for item in preview["reviewed_dependencies"]} == {
        "backend",
        "qa",
    }
    resumed = runner.invoke(app, [*args, "--resume", str(journal), "--non-interactive"])
    assert resumed.exit_code == 0, resumed.output
    assert json.loads(resumed.stdout) == preview
    assert {path.name for path in tmp_path.iterdir()} == {journal.name}


def test_existing_project_checkpoint_without_a_form_can_continue(tmp_path: Path) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    journal = tmp_path / "project-journal"
    session = wizard.WizardSession.start(root, journal)
    session.answer("standalone")
    for path in journal.iterdir():
        legacy_record = json.loads(path.read_text())
        legacy_record.pop("form")
        path.write_text(json.dumps(legacy_record))
    resumed = wizard.WizardSession.resume(root, journal)
    resumed.answer("existing-project")
    assert wizard.WizardSession.resume(root, journal).question.label == "Specification provider"


def test_file_backed_agent_definition_does_not_emit_credentials(tmp_path: Path) -> None:
    marker = "synthetic-config-mission-marker"
    config = tmp_path / "definition.json"
    config.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "definitions": [
                    {
                        "kind": "role",
                        "identity": {"namespace": "studio", "id": "worker", "version": "1.0.0"},
                        "fields": {
                            "mission": "Review work",
                            "examples": [json.dumps({"token": marker})],
                        },
                    }
                ],
            }
        )
    )
    reviewed = CliRunner().invoke(
        app,
        ["agent", "create", "--root", str(tmp_path), "--config", config.name, "--non-interactive"],
    )
    assert reviewed.exit_code == 2
    assert not reviewed.stdout
    assert marker not in reviewed.stderr


def test_setup_init_matches_agent_and_ci_with_identical_inputs(tmp_path: Path) -> None:
    runner = CliRunner()
    common = ["--root", str(tmp_path), "--dry-run", "--json"]
    assisted = runner.invoke(
        app,
        [
            "bootstrap",
            "draft",
            "personal",
            "--kind",
            "standalone",
            "--runtime",
            "generic",
            "--provider",
            "none",
            "--root",
            str(tmp_path),
            "--preview",
        ],
    )
    assert assisted.exit_code == 0, assisted.output
    expected = json.loads(assisted.stdout)
    config = tmp_path / "approved.json"
    config.write_text(json.dumps(expected["manifest"]))
    ci = runner.invoke(app, ["setup", "--config", str(config), "--non-interactive", *common])
    assert ci.exit_code == 0, ci.output
    wizard = runner.invoke(app, ["init", *common], input=_personal())
    assert wizard.exit_code == 0, wizard.output
    assert json.loads(wizard.stdout) == json.loads(ci.stdout) == expected["preview"]
    assert not (tmp_path / ".alveo").exists()


def test_nondefault_wizard_policy_and_capacity_compile_as_ci_manifest(tmp_path: Path) -> None:
    config = tmp_path / "approved.json"
    config.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "project": {"id": "delivery", "kind": "software", "roots": ["."]},
                "runtime": {"default": "generic"},
                "specification": {"provider": "spec-kit"},
                "team": {
                    "mode": "fixed",
                    "scaling": "recommend",
                    "max_parallel_agents": 2,
                    "max_total_agents": 3,
                },
                "security": {"network": "deny"},
                "learning": {"enabled": True},
                "quality": {"max_repair_attempts": 2},
            }
        )
    )
    runner = CliRunner()
    common = ["--root", str(tmp_path), "--dry-run", "--json"]
    expected = runner.invoke(app, ["setup", "--config", str(config), "--non-interactive", *common])
    assert expected.exit_code == 0, expected.output
    result = runner.invoke(
        app,
        ["setup", *common],
        input=_input(
            "software",
            "delivery",
            "spec-kit",
            "generic",
            "fixed",
            "recommend",
            "2",
            "3",
            "deny",
            "enabled",
            "2",
        ),
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == json.loads(expected.stdout)


def test_interrupted_attach_resumes_valid_answers_and_can_go_back(tmp_path: Path) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    session = tmp_path / "setup-journal"
    runner = CliRunner()
    args = ["attach", "--root", str(root), "--dry-run", "--json"]
    interrupted = runner.invoke(
        app, [*args, "--session", str(session)], input=_input("standalone", "personal", "none")
    )
    assert interrupted.exit_code == 1, interrupted.output
    assert not (root / ".alveo").exists()
    assert stat.S_IMODE(session.stat().st_mode) == 0o700
    unfinished = runner.invoke(app, [*args, "--resume", str(session), "--non-interactive"])
    assert unfinished.exit_code == 2 and "incomplete" in unfinished.stderr
    after = runner.invoke(
        app,
        [*args, "--resume", str(session)],
        input=_input("back", "none", "generic", *("skip",) * 7),
    )
    assert after.exit_code == 0, after.output
    preview = json.loads(after.stdout)
    same = runner.invoke(app, [*args, "--resume", str(session), "--non-interactive"])
    assert same.exit_code == 0, same.output
    assert json.loads(same.stdout) == preview
    apply = runner.invoke(
        app,
        [
            "setup",
            "--root",
            str(root),
            "--resume",
            str(session),
            "--non-interactive",
            "--approve-plan",
            preview["digest"],
            "--json",
        ],
    )
    assert apply.exit_code == 0, apply.output
    assert json.loads(apply.stdout)["status"] == "created"


def test_wizard_never_echoes_or_persists_rejected_credential_shaped_input(tmp_path: Path):
    root = tmp_path / "workspace"
    root.mkdir()
    session = tmp_path / "setup-journal"
    marker = "sk-" + "syntheticcredentialmarkerforwizard"
    result = CliRunner().invoke(
        app,
        ["setup", "--root", str(root), "--session", str(session), "--dry-run", "--json"],
        input=_input("standalone", marker, "personal", "none", "generic", *("skip",) * 7),
    )
    assert result.exit_code == 0, result.output
    assert marker not in result.output
    for path in session.iterdir():
        assert marker.encode() not in path.read_bytes()
        assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_session_refuses_another_root_user_file_and_noninteractive_missing_input(tmp_path: Path):
    root = tmp_path / "workspace"
    other = tmp_path / "other"
    root.mkdir()
    other.mkdir()
    runner = CliRunner()
    session = tmp_path / "owner-file"
    session.write_text("owner data")
    args = ["setup", "--root", str(root), "--dry-run", "--json"]
    result = runner.invoke(app, [*args, "--session", str(session)], input=_personal())
    assert result.exit_code == 2 and session.read_text() == "owner data"
    result = runner.invoke(app, [*args, "--non-interactive"], input=_personal())
    assert result.exit_code == 2 and "requires --config or --resume" in result.stderr
    journal = tmp_path / "setup-journal"
    result = runner.invoke(app, [*args, "--session", str(journal)], input=_personal())
    assert result.exit_code == 0, result.output
    result = runner.invoke(
        app, ["setup", "--root", str(other), "--resume", str(journal), "--non-interactive"]
    )
    assert result.exit_code == 2 and "another" in result.stderr
    assert not (other / ".alveo").exists()


def test_initial_checkpoint_failure_leaves_the_requested_journal_available(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    session = tmp_path / "setup-journal"
    args = ["setup", "--root", str(root), "--session", str(session), "--dry-run", "--json"]

    def interrupted(*args, **kwargs):
        raise OSError("interrupted before checkpoint publication")

    with monkeypatch.context() as override:
        override.setattr(wizard, "_publish", interrupted)
        refused = CliRunner().invoke(app, args, input=_personal())
    assert refused.exit_code == 2
    assert not session.exists()
    assert CliRunner().invoke(app, args, input=_personal()).exit_code == 0


def test_late_answer_cannot_replace_the_latest_private_checkpoint(tmp_path: Path):
    root = tmp_path / "workspace"
    root.mkdir()
    location = tmp_path / "wizard-state"
    current = wizard.WizardSession.start(root, location)
    delayed = wizard.WizardSession.resume(root, location)
    current.answer("standalone")
    saved = {path.name: path.read_bytes() for path in location.iterdir()}
    with pytest.raises(wizard.BootstrapError, match="advanced"):
        delayed.answer("software")
    assert {path.name: path.read_bytes() for path in location.iterdir()} == saved
    resumed = wizard.WizardSession.resume(root, location)
    resumed.answer("back")
    assert resumed.suggested == "standalone"


def test_completed_checkpoint_can_revise_a_compilation_conflict(tmp_path: Path) -> None:
    root = tmp_path / "workspace"
    (root / ".specify" / "memory").mkdir(parents=True)
    (root / ".specify" / "memory" / "constitution.md").write_text("Project rules")
    (root / "openspec").mkdir()
    (root / "openspec" / "config.yaml").write_text("schema: spec-driven")
    session = tmp_path / "setup-journal"
    args = ["setup", "--root", str(root), "--dry-run", "--json"]
    runner = CliRunner()
    conflict = runner.invoke(
        app,
        [*args, "--session", str(session)],
        input=_input("software", "example", "auto", *("skip",) * 8),
    )
    assert conflict.exit_code == 2, conflict.output
    reviewed = runner.invoke(
        app,
        [*args, "--resume", str(session), "--revise"],
        input=_input(*("back",) * 8, "spec-kit", *("skip",) * 8),
    )
    assert reviewed.exit_code == 0, reviewed.output
    assert json.loads(reviewed.stdout)["provider"] == "spec-kit"


def test_interactive_plan_stays_bound_when_ancestor_alias_is_retargeted(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    (first / "project").mkdir(parents=True)
    (second / "project").mkdir(parents=True)
    alias = tmp_path / "alias"
    alias.symlink_to(first, target_is_directory=True)
    answers = iter(_personal().splitlines())

    def prompt(text, **kwargs):
        if text.startswith("Repair limit"):
            alias.unlink()
            alias.symlink_to(second, target_is_directory=True)
        return next(answers)

    monkeypatch.setattr(typer, "prompt", prompt)
    result = CliRunner().invoke(
        app, ["setup", "--root", str(alias / "project"), "--dry-run", "--json"]
    )
    assert result.exit_code == 0, result.output
    assert Path(json.loads(result.stdout)["root"]) == (first / "project").resolve()
