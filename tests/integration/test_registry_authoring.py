import hashlib
import json

import pytest
from typer.testing import CliRunner

from alveo.cli import app
from alveo.config.registry_authoring import (
    AuthoringProposal,
    compile_registry_authoring,
    preview_registry_authoring,
)
from alveo.registry._local import RegistryError


def ref(name, namespace="studio", version="1.0.0"):
    return {"namespace": namespace, "id": name, "version": version}


def proposal(tmp_path, definitions):
    path = tmp_path / "proposal.json"
    path.write_text(json.dumps({"schema_version": 1, "definitions": definitions}))
    return path


def role(name, *, parents=(), **fields):
    return {"kind": "role", "identity": ref(name), "extends": list(parents), "fields": fields}


def test_agent_and_cli_share_exact_preview_of_two_immutable_roles_and_team(tmp_path):
    entry = role(
        "delivery",
        parents=[ref("lead", "alveo"), ref("analyst", "alveo")],
        mission="Deliver owner-reviewed work.",
        capabilities=["review-context"],
    )
    team = {
        "kind": "team",
        "identity": ref("delivery-team"),
        "fields": {
            "mission": "Coordinate delivery.",
            "members": [{"id": "worker", "role": entry["identity"], "duty": "worker"}],
            "mode": "solo",
            "default_workflow": "manual-review",
            "review_policy": "human",
            "max_parallel_agents": 1,
            "max_total_agents": 1,
        },
    }
    path = proposal(tmp_path, [team, entry])
    before = path.read_bytes()
    expected = preview_registry_authoring(tmp_path, path.name, capabilities=("review-context",))
    assert (
        compile_registry_authoring(
            tmp_path,
            AuthoringProposal.model_validate_json(before),
            capabilities=("review-context",),
        )
        == expected
    )
    exposed = CliRunner().invoke(
        app,
        [
            "registry",
            "author",
            "preview",
            path.name,
            "--root",
            str(tmp_path),
            "--capability",
            "review-context",
        ],
    )
    assert exposed.exit_code == 0, exposed.output
    assert json.loads(exposed.stdout) == expected.to_dict()
    assert expected.status == "preview"
    assert len(expected.to_dict()["definitions"][0]["definition"]["prohibited_actions"]) == 2
    assert expected.to_dict()["granted_permissions"] == []
    assert path.read_bytes() == before and list(tmp_path.iterdir()) == [path]
    blocked = preview_registry_authoring(tmp_path, path.name)
    assert blocked.status == "blocked"
    assert blocked.to_dict()["definitions"][0]["missing_capabilities"] == ["review-context"]
    blocked_cli = CliRunner().invoke(
        app, ["registry", "author", "preview", path.name, "--root", str(tmp_path)]
    )
    assert blocked_cli.exit_code == 1, blocked_cli.output
    assert json.loads(blocked_cli.stdout) == blocked.to_dict()
    path = proposal(tmp_path, [entry, team])
    assert (
        preview_registry_authoring(tmp_path, path.name, capabilities=("review-context",)).digest
        == expected.digest
    )


@pytest.mark.parametrize(
    ("definitions", "error"),
    [
        ([role("a", parents=[ref("b")]), role("b", parents=[ref("a")])], "cycle"),
        ([role("a", parents=[ref("absent")], mission="A")], "exact"),
        ([role("a", mission="A"), role("a", mission="Conflicting A")], "revision"),
        ([role("a", mission="A", permissions=["external-write"])], "field"),
        ([role("a", parents=[ref("lead", "alveo")], prohibited_actions=[])], "prohibition"),
        (
            [role("a", parents=[ref("lead", "alveo"), ref("analyst", "alveo")])],
            "mission",
        ),
    ],
)
def test_refuses_unresolved_or_weakening_inheritance(tmp_path, definitions, error):
    path = proposal(tmp_path, definitions)
    with pytest.raises(RegistryError, match=error):
        preview_registry_authoring(tmp_path, path.name)


def test_local_parent_requires_separate_scoped_exact_pin_and_current_bytes(tmp_path):
    portion = tmp_path / "approved"
    portion.mkdir()
    parent = ref("parent", "external")
    pinned = portion / "role.json"
    pinned.write_text(
        json.dumps({"schema_version": 1, "identity": parent, "mission": "Approved parent."})
    )
    sha256 = hashlib.sha256(pinned.read_bytes()).hexdigest()
    document = tmp_path / "catalog.json"
    manifest = {
        "schema_version": 1,
        "audience": {"tenant": "local", "project": "project-a", "user": "owner"},
        "sources": [
            {
                "id": "approved",
                "namespace": "external",
                "visibility": "project",
                "root": "approved",
                "tenant": "local",
                "project": "project-a",
            }
        ],
        "pins": [
            {
                "source": "approved",
                "kind": "role",
                "path": pinned.name,
                "identity": parent,
                "sha256": sha256,
            }
        ],
    }
    document.write_text(json.dumps(manifest))
    path = proposal(tmp_path, [role("child", parents=[parent])])
    with pytest.raises(RegistryError, match="reviewed definition"):
        preview_registry_authoring(tmp_path, path.name)
    checked = preview_registry_authoring(tmp_path, path.name, catalog=document.name).to_dict()
    assert checked["definitions"][0]["definition"]["mission"] == "Approved parent."
    assert checked["reviewed_dependencies"] == [
        {"source": "approved", "kind": "role", "identity": parent, "sha256": sha256}
    ]
    assert len(checked["local_resolutions"]) == 1
    cli = CliRunner().invoke(
        app,
        [
            "registry",
            "author",
            "preview",
            path.name,
            "--root",
            str(tmp_path),
            "--catalog",
            document.name,
        ],
    )
    assert cli.exit_code == 0, cli.output
    assert json.loads(cli.stdout) == checked
    pinned.write_text(pinned.read_text().replace("Approved parent.", "A changed parent."))
    with pytest.raises(RegistryError, match="immutable digest"):
        preview_registry_authoring(tmp_path, path.name, catalog=document.name)
    manifest["sources"][0]["project"] = "project-b"
    document.write_text(json.dumps(manifest))
    with pytest.raises(RegistryError, match="exact reviewed pin"):
        preview_registry_authoring(tmp_path, path.name, catalog=document.name)


@pytest.mark.parametrize(
    ("fields", "error"),
    [
        ({"max_parallel_agents": 5}, "limit"),
        ({"review_policy": "human"}, "independent-agent review"),
        ({"review_gates": []}, "review gate"),
        (
            {"members": [{"id": "worker", "role": ref("backend", "alveo"), "duty": "worker"}]},
            "definition constraints",
        ),
    ],
)
def test_team_cannot_weaken_inherited_review_or_agent_limits(tmp_path, fields, error):
    entry = {
        "kind": "team",
        "identity": ref("custom-team"),
        "extends": [ref("software-engineering", "alveo")],
        "fields": fields,
    }
    path = proposal(tmp_path, [entry])
    with pytest.raises(RegistryError, match=error):
        preview_registry_authoring(tmp_path, path.name)


@pytest.mark.parametrize("requested_policy", [None, "human", "independent-agent"])
def test_incompatible_review_policy_parents_are_always_refused(tmp_path, requested_policy):
    parents = [
        _review_team("human-parent", "human"),
        _review_team("agent-parent", "independent-agent"),
    ]
    child = {
        "kind": "team",
        "identity": ref("child"),
        "extends": [base["identity"] for base in parents],
        "fields": {"review_policy": requested_policy} if requested_policy else {},
    }
    path = proposal(tmp_path, [*parents, child])
    with pytest.raises(RegistryError, match="incompatible.*review polic"):
        preview_registry_authoring(tmp_path, path.name)


def test_an_independent_agent_cannot_replace_inherited_human_review(tmp_path):
    base = _review_team("human-parent", "human")
    child = {
        "kind": "team",
        "identity": ref("child"),
        "extends": [base["identity"]],
        "fields": {"review_policy": "independent-agent"},
    }
    path = proposal(tmp_path, [base, child])
    with pytest.raises(RegistryError, match="human.review"):
        preview_registry_authoring(tmp_path, path.name)


def test_solo_inheritance_cannot_switch_to_a_delegating_mode(tmp_path):
    path = proposal(
        tmp_path,
        [
            {
                "kind": "team",
                "identity": ref("child"),
                "extends": [ref("personal-finance-solo", "alveo")],
                "fields": {"mode": "fixed"},
            }
        ],
    )
    with pytest.raises(RegistryError, match="inherited team mode"):
        preview_registry_authoring(tmp_path, path.name)


def _review_team(name, policy):
    return {
        "kind": "team",
        "identity": ref(name),
        "fields": {
            "mission": "Review work.",
            "members": [
                {"id": "worker", "role": ref("backend", "alveo"), "duty": "worker"},
                {"id": "reviewer", "role": ref("qa", "alveo"), "duty": "reviewer"},
            ],
            "mode": "fixed",
            "default_workflow": "manual-review",
            "review_policy": policy,
            "max_parallel_agents": 2,
            "max_total_agents": 2,
        },
    }
