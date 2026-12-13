"""Scenario 11 record completeness. These artifacts are synthetic contract inputs."""

import hashlib

import pytest

from alveo.quality.release import ReleasePlan

ROLES = (
    "wheel",
    "sdist",
    "sbom",
    "license",
    "notices",
    "instructions",
    "changes",
    "limits",
    "security-policy",
    "api-reference",
    "catalog",
    "ci",
    "examples",
    "recovery",
    "checklist",
)


def inventory():
    def pin(name):
        return {"path": name + ".bin", "sha256": hashlib.sha256(name.encode()).hexdigest()}

    return {
        "schema_version": 1,
        "version": "1.0.0",
        "project_scope": "f" * 64,
        "revision": "a" * 40,
        "owner_key": "1" * 64,
        "artifacts": [dict(kind=role, **pin(role)) for role in ROLES],
        "checks": [
            {
                "id": name,
                "category": name,
                "requirement": "FR-011-007",
                "review_id": "consistency-" + "a" * 64,
                "report": pin(name),
            }
            for name in ("deterministic", "security")
        ],
    }


@pytest.mark.parametrize("role", ROLES)
def test_incomplete_record_is_rejected(role):
    plan = inventory()
    ReleasePlan.model_validate(plan)
    plan["artifacts"] = [row for row in plan["artifacts"] if row["kind"] != role]
    with pytest.raises(ValueError):
        ReleasePlan.model_validate(plan)


@pytest.mark.parametrize(
    "field", ["facts", "published", "status", "capabilities", "verified_checks"]
)
def test_operator_cannot_insert_publication_or_capability_claims(field):
    with pytest.raises(ValueError):
        ReleasePlan.model_validate(inventory() | {field: True})


@pytest.mark.parametrize("bad", ["duplicate", "missing-security", "duplicate-path", "escape"])
def test_missing_or_ambiguous_proof_never_prepares_a_release(bad):
    plan = inventory()
    if bad == "duplicate":
        plan["checks"].append(plan["checks"][0])
    elif bad == "missing-security":
        plan["checks"].pop()
    elif bad == "duplicate-path":
        plan["artifacts"][0]["path"] = plan["checks"][0]["report"]["path"]
    else:
        plan["artifacts"][0]["path"] = "../foreign"
    with pytest.raises(ValueError):
        ReleasePlan.model_validate(plan)
