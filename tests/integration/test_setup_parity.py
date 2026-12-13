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


def test_project_wizard_fills_remaining_defaults_in_one_resumable_step(tmp_path: Path) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    session = tmp_path / "setup-journal"
    runner = CliRunner()
    command = ["setup", "--root", str(root), "--dry-run", "--json"]
    short = runner.invoke(
        app,
        [*command, "--session", str(session)],
        input=_input("software", "delivery", "spec-kit", "defaults"),
    )
    assert short.exit_code == 0, short.output
    long = runner.invoke(
        app, command, input=_input("software", "delivery", "spec-kit", *("skip",) * 8)
    )
    assert long.exit_code == 0, long.output
    assert json.loads(short.stdout) == json.loads(long.stdout)
    resumed = runner.invoke(app, [*command, "--resume", str(session), "--non-interactive"])
    assert resumed.exit_code == 0, resumed.output
    assert json.loads(resumed.stdout) == json.loads(short.stdout)
    assert len(list(session.glob("step-*.json"))) == 5
    assert not (root / ".alveo").exists()


def test_defaults_preserves_saved_answers_and_uses_checkpoint_cas(tmp_path: Path) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    location = tmp_path / "wizard-state"
    active = wizard.WizardSession.start(root, location)
    for value in ("software", "defaults", "spec-kit", "generic", "fixed", "recommend"):
        active.answer(value)
    active.answer("back")
    active.answer("back")
    delayed = wizard.WizardSession.resume(root, location)
    active.answer("defaults")
    saved = {path.name: path.read_bytes() for path in location.iterdir()}
    with pytest.raises(wizard.BootstrapError, match="advanced"):
        delayed.answer("defaults")
    assert {path.name: path.read_bytes() for path in location.iterdir()} == saved
    manifest = wizard.WizardSession.resume(root, location).manifest()
    assert manifest.project.id == "defaults"
    assert manifest.runtime.default == "generic"
    assert manifest.team.mode == "fixed"
    assert manifest.team.scaling == "recommend"


@pytest.mark.parametrize("provider", ["none", "spec-kit"])
def test_starter_setup_previews_catalog_team_with_or_without_sdd(
    tmp_path: Path, provider: str
) -> None:
    runner = CliRunner()
    common = ["--root", str(tmp_path), "--dry-run", "--json"]
    result = runner.invoke(
        app, ["setup", *common], input=_input("software", "delivery", provider, "starter")
    )
    assert result.exit_code == 0, result.output
    plan = json.loads(result.stdout)
    assert plan["provider"] == provider
    assert plan["team_preview"]["template"] == {
        "namespace": "alveo",
        "id": "software-engineering",
        "version": "1.0.0",
    }
    members = plan["team_preview"]["members"]
    assert {member["duty"] for member in members} == {"lead", "worker", "reviewer", "support"}
    assert all(member["role"]["version"] == "1.0.0" for member in members)
    assert plan["team_preview"]["max_parallel_agents"] == 4
    assert plan["team_preview"]["max_total_agents"] == 12
    assert plan["team_preview"]["template_review_policy"] == "independent-agent"
    assert plan["team_preview"]["independent_review_required"] is True
    assert plan["team_preview"]["granted_permissions"] == []
    assert not (tmp_path / ".alveo").exists()
    assert not (tmp_path / ".specify").exists()

    manifest = json.loads(plan["changes"][0]["content"])["manifest"]
    assert manifest["team"]["template"] == "software-engineering"
    config = tmp_path / "manifest.json"
    config.write_text(json.dumps(manifest))
    ci = runner.invoke(app, ["setup", "--config", str(config), "--non-interactive", *common])
    assert ci.exit_code == 0, ci.output
    assert json.loads(ci.stdout) == plan


@pytest.mark.parametrize("observed", [False, True])
def test_starter_selects_existing_provider_only_when_present(
    tmp_path: Path, observed: bool
) -> None:
    if observed:
        constitution = tmp_path / ".specify/memory/constitution.md"
        constitution.parent.mkdir(parents=True)
        constitution.write_text("# Existing rules\n")
    result = CliRunner().invoke(
        app,
        ["setup", "--root", str(tmp_path), "--dry-run", "--json"],
        input=_input("software", "delivery", "starter"),
    )
    assert result.exit_code == 0, result.output
    plan = json.loads(result.stdout)
    assert plan["provider"] == ("spec-kit" if observed else "none")
    assert plan["team_preview"]["template"]["id"] == "software-engineering"
    assert not (tmp_path / ".alveo").exists()


def test_starter_asks_which_existing_provider_owns_the_project(tmp_path: Path) -> None:
    constitution = tmp_path / ".specify/memory/constitution.md"
    constitution.parent.mkdir(parents=True)
    constitution.write_text("# Existing rules\n")
    (tmp_path / "openspec").mkdir()
    (tmp_path / "openspec/config.yaml").write_text("schema: spec-driven\n")
    result = CliRunner().invoke(
        app,
        ["setup", "--root", str(tmp_path), "--dry-run", "--json"],
        input=_input("software", "delivery", "starter", "openspec", "starter"),
    )
    assert result.exit_code == 0, result.output
    assert "Select the specification provider" in result.stderr
    assert json.loads(result.stdout)["provider"] == "openspec"
    assert not (tmp_path / ".alveo").exists()


def test_starter_asks_for_provider_when_discovery_cannot_inspect_a_link(tmp_path: Path) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    target = tmp_path / "linked-provider"
    target.mkdir()
    (root / ".specify").symlink_to(target, target_is_directory=True)
    result = CliRunner().invoke(
        app,
        ["setup", "--root", str(root), "--dry-run", "--json"],
        input=_input("software", "delivery", "starter", "spec-kit", "starter"),
    )
    assert result.exit_code == 0, result.output
    plan = json.loads(result.stdout)
    assert plan["provider_inventory_complete"] is False
    assert plan["provider"] == "spec-kit"
    assert "Select the specification provider" in result.stderr
    assert (root / ".specify").is_symlink()


def test_starter_reuses_registration_owner_without_specification_files(tmp_path: Path) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    runner = CliRunner()
    command = ["setup", "--root", str(root)]
    created = runner.invoke(
        app, command, input=_input("software", "delivery", "spec-kit", "starter", "y")
    )
    assert created.exit_code == 0, created.output
    before = (root / ".alveo/project.json").read_bytes()
    assert not (root / ".specify").exists()

    rerun = runner.invoke(
        app, [*command, "--dry-run", "--json"], input=_input("software", "delivery", "starter")
    )
    assert rerun.exit_code == 0, rerun.output
    preview = json.loads(rerun.stdout)
    assert preview["provider"] == "spec-kit"
    assert preview["changes"] == []
    assert (root / ".alveo/project.json").read_bytes() == before


def test_manifest_preview_distinguishes_template_defaults_from_selected_limits(
    tmp_path: Path,
) -> None:
    config = tmp_path / "project.json"
    config.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "project": {"id": "delivery", "kind": "software", "roots": ["."]},
                "team": {
                    "template": "software-engineering",
                    "mode": "elastic",
                    "max_parallel_agents": 2,
                },
            }
        )
    )
    result = CliRunner().invoke(
        app,
        [
            "setup",
            "--root",
            str(tmp_path),
            "--config",
            str(config),
            "--dry-run",
            "--non-interactive",
            "--json",
        ],
    )
    assert result.exit_code == 0, result.output
    team = json.loads(result.stdout)["team_preview"]
    assert team["template_review_policy"] == "independent-agent"
    assert team["independent_review_required"] is False
    assert team["max_parallel_agents"] == 2
    assert team["max_total_agents"] is None
    assert team["template_limits"] == {"max_parallel_agents": 4, "max_total_agents": 12}


def test_starter_preview_rejects_changes_to_reviewed_role_bytes(
    tmp_path: Path, monkeypatch
) -> None:
    from dataclasses import replace

    import alveo.bootstrap.team as team_module
    from alveo.bootstrap.project import apply_plan, compile_plan

    checkout = wizard.WizardSession.start(tmp_path)
    for value in ("software", "delivery", "starter"):
        checkout.answer(value)
    plan = compile_plan(checkout.manifest(), tmp_path)
    digest = str(plan.to_dict()["digest"])
    catalog = team_module.load_builtin_catalog()
    changed = tuple(
        role.model_copy(update={"mission": "Changed packaged role content."})
        if role.identity.id == "lead"
        else role
        for role in catalog.roles
    )
    with monkeypatch.context() as override:
        override.setattr(
            team_module, "load_builtin_catalog", lambda: replace(catalog, roles=changed)
        )
        with pytest.raises(wizard.BootstrapError, match="packaged team changed"):
            apply_plan(plan, digest)
    assert not (tmp_path / ".alveo").exists()
    assert apply_plan(plan, digest)
    assert not apply_plan(compile_plan(checkout.manifest(), tmp_path), digest)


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


def test_advanced_setup_resumes_and_matches_agent_and_ci_budget(tmp_path: Path) -> None:
    from alveo.bootstrap.agent import draft_manifest, draft_report

    root = tmp_path / "workspace"
    root.mkdir()
    journal = tmp_path / "setup-journal"
    runner = CliRunner()
    common = ["--root", str(root), "--dry-run", "--json"]
    marker = "sk-" + "syntheticcredentialmarkerforbudget"
    interrupted = runner.invoke(
        app,
        ["attach", "--advanced", "--session", str(journal), *common],
        input=_input(
            "software", "billing", "none", "codex", *("skip",) * 7, "headless", "12", marker, "-1"
        ),
    )
    assert interrupted.exit_code == 1, interrupted.output
    assert marker not in interrupted.output
    assert all(marker.encode() not in item.read_bytes() for item in journal.iterdir())
    resumed = runner.invoke(
        app,
        ["init", "--resume", str(journal), *common],
        input=_input("back", "8", "50000", "2000000", "180000"),
    )
    assert resumed.exit_code == 0, resumed.output
    preview = json.loads(resumed.stdout)
    expected_budget = {
        "max_steps": 8,
        "max_tokens": 50000,
        "max_cost_micros": 2000000,
        "max_time_ms": 180000,
    }
    manifest = json.loads(preview["changes"][0]["content"])["manifest"]
    assert manifest["dispatch_budget"] == expected_budget
    assert manifest["runtime"]["overrides"] == {"codex": {"mode": "headless"}}
    assisted = draft_manifest(
        "billing",
        "software",
        provider="none",
        runtime="codex",
        mode="headless",
        dispatch_budget=expected_budget,
    )
    config = root / "proposed.json"
    config.write_text(json.dumps(draft_report(assisted)["manifest"]))
    for args in (["--config", str(config)], ["--resume", str(journal)]):
        ci = runner.invoke(app, ["setup", *args, "--non-interactive", *common])
        assert ci.exit_code == 0, ci.output
        draft = draft_report(assisted, preview_root=root)
        assert json.loads(ci.stdout) == preview == json.loads(json.dumps(draft["preview"]))
    assert not (root / ".alveo").exists()
    revised = runner.invoke(
        app, ["setup", "--resume", str(journal), "--revise", *common], input=_input("0")
    )
    assert revised.exit_code == 0
    assert json.loads(revised.stdout)["digest"] != preview["digest"]
    stale = runner.invoke(
        app,
        [
            "setup",
            "--root",
            str(root),
            "--resume",
            str(journal),
            "--non-interactive",
            "--approve-plan",
            preview["digest"],
        ],
    )
    assert stale.exit_code == 2 and not (root / ".alveo").exists()


def test_starter_budget_is_optional_and_a_zero_ceiling_survives_export(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    journal = tmp_path / "starter"
    runner = CliRunner()
    setup = ["setup", "--root", str(root), "--json"]
    result = runner.invoke(
        app,
        [*setup, "--session", str(journal), "--dry-run", "--advanced"],
        input=_input("software", "billing", "starter", "skip", "0", "defaults"),
    )
    assert result.exit_code == 0, result.output
    assert "Runtime automation" not in result.stderr
    plan = json.loads(result.stdout)
    assert plan["team_preview"]["template"]["id"] == "software-engineering"
    applied = runner.invoke(
        app,
        [*setup, "--resume", str(journal), "--non-interactive", "--approve-plan", plan["digest"]],
    )
    assert applied.exit_code == 0, applied.output
    exported = runner.invoke(app, ["export", "--root", str(root)])
    assert exported.exit_code == 0, exported.output
    manifest = json.loads(exported.stdout)["manifest"]
    assert manifest["dispatch_budget"] == {"max_tokens": 0}
    assert "runtime" not in manifest


def test_project_dispatch_budget_rejects_missing_or_excessive_package_bounds(
    tmp_path: Path,
) -> None:
    root = tmp_path / "project"
    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    for name, content in {
        ".specify/memory/constitution.md": "# Rules",
        "specs/001-app/spec.md": "# Application",
        "specs/001-app/plan.md": "# Delivery",
        "specs/001-app/tasks.md": "- [ ] T001 Build application\n",
        "policy.json": "{}",
        "skills.json": "{}",
        "criteria.md": "Test the application",
    }.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    runner = CliRunner()
    config = tmp_path / "config.json"
    config.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "project": {"id": "app", "kind": "software", "roots": ["."]},
                "dispatch_budget": {
                    "max_steps": 3,
                    "max_tokens": 5,
                    "max_cost_micros": 0,
                    "max_time_ms": 1000,
                },
            }
        )
    )
    setup = ["setup", "--config", str(config), "--root", str(root), "--non-interactive", "--json"]
    preview = runner.invoke(app, [*setup, "--dry-run"])
    assert preview.exit_code == 0, preview.output
    result = runner.invoke(app, [*setup, "--approve-plan", json.loads(preview.stdout)["digest"]])
    assert result.exit_code == 0, result.output
    request = tmp_path / "request.json"
    bounds = {"steps": 3, "token_bound": 5, "cost_micros_bound": 0, "time_ms_bound": 1000}

    def package(limits):
        request.write_text(
            json.dumps(
                {
                    "policy_lock": "policy.json",
                    "skill_lock": "skills.json",
                    "criteria": ["criteria.md"],
                    "resources": ["app"],
                    "budget_units": 1,
                    "timeout_seconds": 1,
                    "dispatch_bounds": limits,
                }
            )
        )
        return runner.invoke(
            app,
            [
                "run",
                "package",
                str(request),
                "--root",
                str(root),
                "--store",
                str(store),
                "--feature",
                "specs/001-app",
                "--task",
                "T001",
            ],
        )

    accepted = package(bounds)
    assert accepted.exit_code == 0, accepted.output
    for field in bounds:
        for value in (bounds[field] + 1, None):
            if field == "steps" and value is None:
                continue
            denied = package({**bounds, field: value})
            assert denied.exit_code == 2 and "budget" in denied.output.lower(), denied.output
    assert not list(store.iterdir())


@pytest.mark.parametrize("form", ["agent", "team"])
def test_creation_accepts_ci_preview_options_on_resume(tmp_path: Path, form: str) -> None:
    journal = tmp_path / "wizard"
    runner = CliRunner()
    command = [form, "create", "--root", str(tmp_path)]
    result = runner.invoke(
        app, [*command, "--session", str(journal)], input=_input(*("skip",) * 10)
    )
    assert result.exit_code == 0, result.output
    resumed = runner.invoke(
        app, [*command, "--resume", str(journal), "--non-interactive", "--dry-run", "--json"]
    )
    assert resumed.exit_code == 0, resumed.output
    assert json.loads(result.stdout) == json.loads(resumed.stdout)
    assert list(tmp_path.iterdir()) == [journal]


def test_advanced_wizard_back_and_skip_keep_automation_bound_to_one_runtime(tmp_path: Path):
    session = wizard.WizardSession.start(tmp_path, advanced=True)
    for answer in ("software", "product", "none", "codex", *("skip",) * 7, "headless"):
        session.answer(answer)
    assert session.question.label.startswith("Steps")
    for _ in range(9):
        session.answer("back")
    assert session.question.label == "Default runtime"
    session.answer("claude-code")
    session.answer("defaults")
    manifest = session.manifest()
    assert manifest.runtime.default == "claude-code"
    assert manifest.runtime.overrides == {}
    assert manifest.dispatch_budget is None


def test_budget_input_is_strict_and_secret_free_on_file_validation(tmp_path: Path):
    marker = "sk-" + "syntheticcredentialmarkerforbudget"
    for value in (marker, -1, True, 3.14, "12"):
        config = tmp_path / "input.json"
        config.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "project": {"id": "delivery", "kind": "software", "roots": ["."]},
                    "dispatch_budget": {"max_tokens": value},
                }
            )
        )
        result = CliRunner().invoke(
            app, ["setup", "--root", str(tmp_path), "--config", str(config), "--dry-run", "--json"]
        )
        assert result.exit_code == 2, result.output
        assert marker not in result.output
    assert not (tmp_path / ".alveo").exists()
