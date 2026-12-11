import pytest
from pydantic import ValidationError

from alveo.domain.roles import AgentInstance, TeamInstance, TeamTemplate


def ref(name):
    return {"namespace": "owner", "id": name, "version": "1.0.0"}


def team(project, *, parallel_limit=1):
    slots = [{"id": duty, "duty": duty, "role": ref(duty)} for duty in ("worker", "reviewer")]
    template = TeamTemplate.model_validate(
        {
            "schema_version": 1,
            "identity": ref("delivery"),
            "members": slots,
            "mission": "Deliver",
            "mode": "fixed",
            "default_workflow": "build",
            "review_policy": "independent-agent",
            "max_parallel_agents": 2,
            "max_total_agents": 2,
        }
    )
    scope = {"tenant": "owner", "project": project}
    agents = [
        {
            "slot": s["id"],
            "agent": {
                "schema_version": 1,
                "id": s["id"],
                "scope": scope,
                "role": s["role"],
                "runtime": None,
                "state": "active",
            },
        }
        for s in slots
    ]
    instance = {
        "schema_version": 1,
        "id": "delivery",
        "scope": scope,
        "template": ref("delivery"),
        "assignments": agents,
        "state": "active",
        "parallel_limit": parallel_limit,
        "provenance": {"source": "project-registry", "sha256": "a" * 64},
    }
    return template, instance


def test_scoped_instances_and_narrowing_overrides_preserve_template_and_review():
    template, left = team("first")
    _, right = team("second", parallel_limit=2)
    first, second = [TeamInstance.model_validate(raw) for raw in (left, right)]
    first.check_against(template)
    second.check_against(template)
    assert first.scope != second.scope
    assert (first.parallel_limit, second.parallel_limit, template.max_parallel_agents) == (1, 2, 2)
    assert first.provenance.sha256 == "a" * 64
    with pytest.raises(ValidationError, match="scope"):
        TeamInstance.model_validate(left | {"assignments": right["assignments"]})
    with pytest.raises(ValueError, match="parallel"):
        TeamInstance.model_validate(left | {"parallel_limit": 3}).check_against(template)
    left["assignments"][1]["agent"]["state"] = "planned"
    with pytest.raises(ValueError, match="reviewer"):
        TeamInstance.model_validate(left).check_against(template)


@pytest.mark.parametrize("kind", ["permanent", "temporary", "component"])
def test_scoped_role_override_adds_obligations_without_granting_permissions(kind):
    _, data = team("demo")
    raw = data["assignments"][0]["agent"] | {
        "kind": kind,
        "component": "api" if kind == "component" else None,
        "additional_constraints": ["Require owner review."],
    }
    agent = AgentInstance.model_validate(raw)
    assert agent.kind == kind and agent.additional_constraints == ("Require owner review.",)
    assert agent.requested_permissions == ()
    with pytest.raises(ValidationError):
        AgentInstance.model_validate(raw | {"approved": True})


def test_approval_slots_must_have_distinct_scoped_instances():
    template, data = team("demo")
    worker, reviewer = data["assignments"]
    reviewer["agent"]["id"] = worker["agent"]["id"]
    with pytest.raises(ValidationError, match="distinct agents"):
        TeamInstance.model_validate(data)
    reviewer["agent"]["id"] = "independent"
    reviewer["agent"]["role"] = worker["agent"]["role"]
    with pytest.raises(ValueError, match="role"):
        TeamInstance.model_validate(data).check_against(template)


def test_retired_team_preserves_historical_bindings_without_available_actors():
    template, data = team("demo")
    data["state"] = "retired"
    for assignment in data["assignments"]:
        assignment["agent"]["state"] = "retired"
    retired = TeamInstance.model_validate(data)
    retired.check_against(template)
    data["assignments"][0]["agent"]["role"] = ref("different")
    with pytest.raises(ValueError, match="role"):
        TeamInstance.model_validate(data).check_against(template)
