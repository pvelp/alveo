"""Owner-authored profiles and live assignment constraints in a synthetic Workspace."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from test_workspace_employees import declaration
from typer.testing import CliRunner

from alveo.bootstrap.workspace import bind_workspace, export_workspace
from alveo.cli import app
from alveo.config.workspace import WorkspaceManifest
from alveo.security.network import Access
from alveo.security.policy import Disposition, PolicyContext, PolicyRule


def authored():
    data = declaration()
    data["employees"]["sam"] = data["employees"]["alex"].copy()
    data["projects"]["site"]["assignments"]["peer"] = {"employee": "sam", "runtime": "codex"}
    data["employees"]["alex"]["professional"] = {
        "source": "studio-registry",
        "instructions": ["Compare schema versions."],
        "quality_criteria": ["Check the migration plan."],
        "skills": [{"namespace": "studio", "id": "inspect", "version": "2.0.0"}],
        "experience": [
            {
                "approved_on": "2026-04-02",
                "source": "review-panel",
                "sha256": "b" * 64,
                "applicability": "schema-review",
            }
        ],
    }
    return data


@pytest.fixture
def workspace(tmp_path):
    store = tmp_path / "store"
    notes = tmp_path / "notes"
    store.mkdir(mode=0o700)
    notes.mkdir()
    original = notes / "AGENTS.md"
    original.write_bytes(b"Keep this exact file.")

    def apply(data):
        args = WorkspaceManifest.model_validate(data), store, {"notes": notes}
        preview = bind_workspace(*args)
        bind_workspace(*args, approval=preview["digest"])
        assert original.read_bytes() == b"Keep this exact file."

    return store, apply


def test_reuse_custom_profile_exact_skill_and_revision(workspace):
    store, apply = workspace
    data = authored()
    apply(data)
    runner = CliRunner(env={"ALVEO_WORKSPACE_STORE": str(store)})
    args = [
        "workspace",
        "show",
        "studio",
        "--project",
        "site",
        "--json",
        "--skill",
        "studio/inspect@2.0.0",
    ]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    match = json.loads(result.stdout)
    assert match["employee"] == "alex" and match["runtime"] == "claude-code"
    assert match["granted_permissions"] == []
    assert "Compare schema versions." in match["role"]["responsibilities"]
    assert "Check the migration plan." in match["role"]["quality_criteria"]
    assert "Make unapproved contract changes" in match["role"]["prohibited_actions"]
    assert match["role"]["skills"] == data["employees"]["alex"]["professional"]["skills"]
    for change in (
        ["--employee", "sam"],
        ["--skill", "studio/inspect@3.0.0"],
        ["--skill", "inspect"],
    ):
        missing = runner.invoke(app, args + change)
        assert missing.exit_code == 2 and "skill" in missing.output.lower()
    self_review = runner.invoke(app, [*args, "--review-of", "app/alex"])
    assert self_review.exit_code == 2 and "independent" in self_review.output.lower()
    portable = export_workspace(store, "studio")
    assert (
        portable["employees"]["alex"]["professional"] == data["employees"]["alex"]["professional"]
    )
    changed = data["employees"]["alex"]
    changed["professional"]["quality_criteria"] = ["Check error handling."]
    with pytest.raises(ValueError, match="revision"):
        apply(data)
    changed["revision"] = "2.0.0"
    apply(data)


@pytest.mark.parametrize("change", ["conflict", "skill", "secret", "date", "authority"])
def test_profile_conflict_or_invalid_provenance_blocks_binding(workspace, change):
    store, apply = workspace
    data = authored()
    content = data["employees"]["alex"]["professional"]
    if change == "conflict":
        content["instructions"] = ["Make UNAPPROVED contract changes."]
    elif change == "secret":
        content["instructions"] = ["token=PRIVATE"]
    elif change == "date":
        content["experience"][0]["approved_on"] = "2026-02-31"
    elif change == "authority":
        content["permissions"] = ["write"]
    else:
        content["skills"].append({**content["skills"][0], "version": "1.0.0"})
    with pytest.raises(ValueError) as caught:
        apply(data)
    assert "PRIVATE" not in str(caught.value) and not list(store.iterdir())


def grant(item):
    rule = PolicyRule("reviewed", item.scope, Disposition.ALLOW, ())
    policy = PolicyContext(
        revision=item.revision,
        platform=(rule,),
        user_org=(rule,),
        project=(rule,),
        role=(rule,),
        skills_powers=(rule,),
        task=(rule,),
    )
    classes = frozenset({"private"})
    return Access(item, policy, datetime.now(UTC) + timedelta(minutes=5), classes, classes)


@pytest.mark.parametrize("operation", ["output", "export"])
def test_current_grant_required_and_withdrawal_only_blocks_one_assignment(workspace, operation):
    store, apply = workspace
    data = authored()
    apply(data)
    from alveo.registry.employees import assigned_profile, disclose_profile

    app_profile, site = [assigned_profile(store, "studio", p, "alex") for p in ("app", "site")]
    grants = [grant(x.disclosure("task", operation)) for x in (app_profile, site)]

    def read(record, access):
        return json.loads(disclose_profile(store, record, access.item, lambda: access))

    with pytest.raises(PermissionError):
        read(app_profile, grants[1])
    payload = read(app_profile, grants[0])
    assert payload["professional"]["source"] == "studio-registry"
    assert "experience" not in payload["professional"]
    assert "projects" not in payload and "assignments" not in payload
    if operation == "export":
        with pytest.raises(PermissionError):
            disclose_profile(
                store,
                app_profile,
                grants[0].item,
                lambda: grant(app_profile.disclosure("task", "output")),
            )
    data["projects"]["app"]["assignments"].clear()
    apply(data)
    with pytest.raises(PermissionError):
        read(app_profile, grants[0])
    assert read(site, grants[1]) == payload
    apply(authored())
    with pytest.raises(PermissionError):
        read(app_profile, grants[0])


def test_trusted_review_uses_employee_identity_across_projects_and_slots(workspace):
    store, apply = workspace
    data = authored()
    data["projects"]["app"]["assignments"]["author"] = data["projects"]["app"]["assignments"].pop(
        "design"
    )
    apply(data)
    from alveo.registry.employees import assigned_profile, require_independent_reviewer

    author = assigned_profile(store, "studio", "app", "alex")
    reviewer = assigned_profile(store, "studio", "site", "sam")
    same = assigned_profile(store, "studio", "site", "alex")
    require_independent_reviewer(store, reviewer, (author,))
    for authors in ((), (author,), (reviewer, author)):
        with pytest.raises(PermissionError):
            require_independent_reviewer(store, same, authors)
    data["projects"]["site"]["assignments"].pop("peer")
    apply(data)
    with pytest.raises(PermissionError):
        require_independent_reviewer(store, reviewer, (author,))


def test_professional_revision_change_and_restore_require_new_grants(workspace):
    from alveo.registry.employees import assigned_profile, disclose_profile

    store, apply = workspace
    data = authored()
    apply(data)
    original = assigned_profile(store, "studio", "site", "alex")
    access = grant(original.disclosure("task", "output"))
    data["employees"]["alex"].update(revision="2.0.0")
    data["employees"]["alex"].pop("professional")
    for changed in (data, authored()):
        apply(changed)
        with pytest.raises(PermissionError):
            disclose_profile(store, original, access.item, lambda: access)
