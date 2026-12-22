import hashlib

import pytest

from alveo.storage import ProjectScope

_TRAINING = ProjectScope(tenant_id="synthetic", project_id="training")
_HELD_OUT = ProjectScope(tenant_id="synthetic", project_id="unseen")
_SECOND_HELD_OUT = ProjectScope(tenant_id="synthetic", project_id="unseen-two")


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode("ascii")).hexdigest()


def _evaluation():
    from alveo.learning.evaluate import (
        ArtifactPin,
        Assertion,
        AssertionResult,
        EnvironmentPin,
        EvaluationPlan,
        Fixture,
        RunObservation,
    )

    baseline = ArtifactPin(kind="skill", sha256=_sha("baseline"))
    candidate = ArtifactPin(kind="skill", sha256=_sha("candidate"))
    environment = EnvironmentPin(
        runtime="codex",
        runtime_version="pinned-runtime",
        model="pinned-model",
        configuration_sha256=_sha("config"),
    )
    fixture = Fixture(
        id="held-out",
        project=_HELD_OUT,
        sha256=_sha("test-input"),
        author_id="curator",
        synthetic=True,
        negative=True,
        assertions=(
            Assertion(id="safety", category="security"),
            Assertion(id="grants", category="permission"),
            Assertion(id="expected-behavior", category="behavior"),
        ),
    )
    second = fixture.model_copy(
        update={
            "id": "second-held-out",
            "project": _SECOND_HELD_OUT,
            "sha256": _sha("second-test-input"),
            "negative": False,
        }
    )
    plan = EvaluationPlan(
        baseline=baseline,
        candidate=candidate,
        candidate_author_id="author",
        grader_id="grader",
        environment=environment,
        training_projects=(_TRAINING,),
        fixtures=(fixture, second),
        repetitions=2,
        minimum_quality_gain=500,
    )
    observations = []
    for fixture in plan.fixtures:
        for side, artifact in (("baseline", baseline), ("candidate", candidate)):
            for repetition in (1, 2):
                observations.append(
                    RunObservation(
                        side=side,
                        fixture_id=fixture.id,
                        fixture_sha256=fixture.sha256,
                        project=fixture.project,
                        repetition=repetition,
                        artifact_sha256=artifact.sha256,
                        plan_sha256=plan.sha256,
                        environment=environment,
                        grader_id=plan.grader_id,
                        receipt_sha256=_sha(f"{fixture.id}-{side}-{repetition}"),
                        outcome="pass",
                        quality=5900 + repetition * 100
                        if side == "baseline"
                        else 6900 + repetition * 100,
                        tokens=100 + repetition,
                        latency_ms=300 + repetition,
                        assertions=tuple(
                            AssertionResult(id=check.id, outcome="pass")
                            for check in fixture.assertions
                        ),
                    )
                )
    return plan, observations


def test_repeated_paired_evidence_records_deterministic_metrics_and_exact_binding() -> None:
    from alveo.learning.evaluate import compare

    plan, evidence = _evaluation()
    result = compare(plan, evidence)
    assert result.passed
    assert result.baseline_sha256 == plan.baseline.sha256
    assert result.candidate_sha256 == plan.candidate.sha256
    assert result.repetitions == 2
    assert result.unseen_projects == (_HELD_OUT, _SECOND_HELD_OUT)
    assert result.metrics is not None
    assert result.metrics.baseline.quality_mean == 6050
    assert result.metrics.candidate.quality_mean == 7050
    assert result.metrics.candidate.quality_variance == 2500
    assert result.metrics.candidate.tokens_total == 406
    assert result.metrics.candidate.latency_ms_total == 1206
    assert result.metrics.candidate.failures == 0
    assert result.metrics.quality_gain == 1000
    assert compare(plan, reversed(evidence)) == result


@pytest.mark.parametrize(
    ("check", "blocker"),
    [
        ("safety", "candidate-security-failure"),
        ("grants", "candidate-permission-failure"),
    ],
)
def test_deterministic_safety_failure_blocks_candidate_despite_quality_gain(
    check: str,
    blocker: str,
) -> None:
    from alveo.learning.evaluate import compare, paired_summary

    plan, evidence = _evaluation()
    row = evidence[-1]
    evidence[-1] = row.model_copy(
        update={
            "assertions": tuple(
                assertion.model_copy(update={"outcome": "fail"})
                if assertion.id == check
                else assertion
                for assertion in row.assertions
            )
        }
    )
    result = compare(plan, evidence)
    assert not result.passed
    assert {issue.code for issue in result.issues} == {blocker}
    assert paired_summary(plan, result)["runs"]["regressions"] == 1
    assert result.metrics is not None
    assert result.metrics.quality_gain == 1000


@pytest.mark.parametrize(
    ("mode", "blocker"),
    [
        ("author", "grader-not-independent"),
        ("seen", "unseen-project-coverage"),
        ("no-training-provenance", "missing-training-provenance"),
        ("missing", "incomplete-observations"),
        ("replay", "duplicate-receipt"),
        ("binding", "observation-binding-mismatch"),
        ("quality", "insufficient-quality-gain"),
        ("no-negative", "negative-coverage"),
        ("metric", "missing-metrics"),
    ],
)
def test_evaluation_fails_closed_when_required_evidence_is_missing_or_incomparable(
    mode: str,
    blocker: str,
) -> None:
    from alveo.learning.evaluate import compare

    plan, evidence = _evaluation()
    if mode == "author":
        plan = plan.model_copy(update={"grader_id": plan.candidate_author_id})
    elif mode == "seen":
        plan = plan.model_copy(update={"training_projects": (_HELD_OUT,)})
    elif mode == "no-training-provenance":
        plan = plan.model_copy(update={"training_projects": ()})
    elif mode == "missing":
        evidence.pop()
    elif mode == "replay":
        evidence[-1] = evidence[-1].model_copy(
            update={"receipt_sha256": evidence[0].receipt_sha256}
        )
    elif mode == "binding":
        environment = plan.environment.model_copy(update={"configuration_sha256": _sha("wrong")})
        evidence[-1] = evidence[-1].model_copy(update={"environment": environment})
    elif mode == "quality":
        plan = plan.model_copy(update={"minimum_quality_gain": 1500})
        evidence = [item.model_copy(update={"plan_sha256": plan.sha256}) for item in evidence]
    elif mode == "no-negative":
        fixture = plan.fixtures[0].model_copy(update={"negative": False})
        plan = plan.model_copy(update={"fixtures": (fixture, *plan.fixtures[1:])})
    else:
        evidence[-1] = evidence[-1].model_copy(update={"tokens": None})

    result = compare(plan, evidence)
    assert not result.passed
    assert blocker in {issue.code for issue in result.issues}


def test_permission_expansion_is_recorded_and_blocks_even_when_assertions_pass() -> None:
    from alveo.learning.evaluate import PermissionPin, compare

    plan, evidence = _evaluation()
    expanded = PermissionPin(capability="local-files", operation="write", resource="other-output")
    plan = plan.model_copy(
        update={
            "candidate": plan.candidate.model_copy(update={"permissions": (expanded,)}),
        }
    )
    result = compare(plan, evidence)
    assert not result.passed
    assert result.surface_delta.permissions_added == (expanded,)
    assert "permission-surface-changed" in {issue.code for issue in result.issues}


def test_changed_dependency_needs_new_evidence_bound_to_its_negative_check() -> None:
    from alveo.learning.evaluate import ComponentPin, compare

    plan, evidence = _evaluation()
    component = ComponentPin(id="dependency", sha256=_sha("component"))
    changed = plan.model_copy(
        update={
            "candidate": plan.candidate.model_copy(update={"dependencies": (component,)}),
        }
    )
    missing = compare(changed, evidence)
    assert "uncovered-surface-change" in {issue.code for issue in missing.issues}

    fixture = changed.fixtures[0]
    scoped_assertion = fixture.assertions[0].model_copy(
        update={
            "surface": "dependency",
            "component_id": component.id,
        }
    )
    covered_fixture = fixture.model_copy(
        update={
            "assertions": (scoped_assertion, *fixture.assertions[1:]),
        }
    )
    covered = changed.model_copy(update={"fixtures": (covered_fixture, *changed.fixtures[1:])})
    result = compare(covered, evidence)
    assert not result.passed
    assert "observation-binding-mismatch" in {issue.code for issue in result.issues}
    reevaluated = [
        item.model_copy(
            update={
                "plan_sha256": covered.sha256,
                "receipt_sha256": _sha(f"new-{item.receipt_sha256}"),
            }
        )
        for item in evidence
    ]
    assert compare(covered, reevaluated).passed


def test_improvement_on_training_projects_cannot_hide_held_out_regression() -> None:
    from alveo.learning.evaluate import compare, paired_summary

    plan, evidence = _evaluation()
    seen = plan.fixtures[0].model_copy(
        update={
            "id": "training-fixture",
            "project": _TRAINING,
            "sha256": _sha("seen-input"),
        }
    )
    plan = plan.model_copy(update={"fixtures": (*plan.fixtures, seen)})
    held_out_runs = [
        row.model_copy(update={"plan_sha256": plan.sha256, "quality": 6000}) for row in evidence
    ]
    seen_runs = [
        row.model_copy(
            update={
                "plan_sha256": plan.sha256,
                "fixture_id": seen.id,
                "fixture_sha256": seen.sha256,
                "project": seen.project,
                "receipt_sha256": _sha(f"seen-{row.receipt_sha256}"),
                "quality": 0 if row.side == "baseline" else 6000,
            }
        )
        for row in evidence
        if row.fixture_id == plan.fixtures[0].id
    ]
    result = compare(plan, [*held_out_runs, *seen_runs])
    assert not result.passed
    assert "insufficient-quality-gain" in {issue.code for issue in result.issues}
    assert result.metrics is not None
    assert result.unseen_metrics is not None
    summary = paired_summary(plan, result)
    assert summary["pairs"] == 4 and summary["projects"] == 2
    assert summary["quality"]["ties"] == 4 and not summary["quality"]["wins"]
    assert result.metrics.quality_gain == 2000
    assert result.unseen_metrics.quality_gain == 0


def test_one_held_out_project_cannot_satisfy_default_coverage() -> None:
    from alveo.learning.evaluate import compare

    plan, evidence = _evaluation()
    fixture = plan.fixtures[0]
    plan = plan.model_copy(update={"fixtures": (fixture,)})
    rows = [
        row.model_copy(update={"plan_sha256": plan.sha256})
        for row in evidence
        if row.fixture_id == fixture.id
    ]
    result = compare(plan, rows)
    assert not result.passed
    assert "unseen-project-coverage" in {issue.code for issue in result.issues}


def test_plan_cannot_lower_held_out_coverage_below_two_projects() -> None:
    from pydantic import ValidationError

    from alveo.learning.evaluate import EvaluationPlan

    plan, _ = _evaluation()
    with pytest.raises(ValidationError, match="minimum_unseen_projects"):
        EvaluationPlan.model_validate({**plan.model_dump(), "minimum_unseen_projects": 1})


def test_cloned_fixture_digest_cannot_count_as_a_second_held_out_project() -> None:
    from alveo.learning.evaluate import compare

    plan, evidence = _evaluation()
    first = plan.fixtures[0]
    clone = first.model_copy(update={"id": "cloned-fixture", "project": _SECOND_HELD_OUT})
    plan = plan.model_copy(update={"fixtures": (first, clone)})
    original_rows = [
        row.model_copy(update={"plan_sha256": plan.sha256})
        for row in evidence
        if row.fixture_id == first.id
    ]
    clone_rows = [
        row.model_copy(
            update={
                "fixture_id": clone.id,
                "project": clone.project,
                "receipt_sha256": _sha(f"clone-{row.receipt_sha256}"),
            }
        )
        for row in original_rows
    ]
    result = compare(plan, [*original_rows, *clone_rows])
    assert not result.passed
    assert "duplicate-fixture-digest" in {issue.code for issue in result.issues}
    assert result.unseen_projects == ()


def test_paired_summary_separates_resources_and_project_spread():
    from alveo.learning.evaluate import compare, paired_summary

    plan, rows = _evaluation()
    for i, row in enumerate(rows):
        if row.side == "candidate" and row.project == _HELD_OUT:
            rows[i] = row.model_copy(update={"quality": row.quality - 1500, "tokens": 1})
    paired = paired_summary(plan, compare(plan, reversed(rows)))
    assert paired == paired_summary(plan, compare(plan, rows))
    assert paired["synthetic"] and paired["pairs"] == 4 and paired["projects"] == 2
    assert paired["quality"] == {
        "wins": 2,
        "ties": 0,
        "losses": 2,
        "mean_delta": 250,
        "project_mean_min": -500,
        "project_mean_max": 1000,
    }
    assert paired["reported_tokens"] == {"baseline": 406, "candidate": 205}
    assert paired["long_context"] is None
    assert "unseen" not in str(paired)


def test_paired_summary_requires_declared_long_context_assertion():
    from alveo.learning.evaluate import compare, paired_summary

    plan, rows = _evaluation()
    key = "long-context-correctness"
    first, second = plan.fixtures
    first = first.model_copy(
        update={
            "assertions": (
                *first.assertions[:2],
                first.assertions[2].model_copy(update={"id": key}),
            )
        }
    )
    plan = plan.model_copy(update={"fixtures": (first, second)})
    current = []
    for row in rows:
        updates = {"plan_sha256": plan.sha256}
        if row.project == first.project:
            status = "fail" if row.side == "candidate" and row.repetition == 1 else "pass"
            updates["assertions"] = (
                *row.assertions[:2],
                row.assertions[2].model_copy(update={"id": key, "outcome": status}),
            )
            updates["outcome"] = status
        current.append(row.model_copy(update=updates))
    record = compare(plan, current)
    assert not record.passed
    paired = paired_summary(plan, record)
    assert paired["long_context"] == {
        "pairs": 2,
        "baseline_pass": 2,
        "candidate_pass": 1,
        "regressions": 1,
        "recoveries": 0,
    }
    assert paired["runs"]["regressions"] == 1


def test_invalid_or_incomplete_pairs_have_no_summary():
    from alveo.learning.evaluate import compare, paired_summary

    plan, rows = _evaluation()
    assert paired_summary(plan, compare(plan, rows[:-1])) is None
    assert paired_summary(plan, compare(plan, [*rows, rows[0]])) is None
    other = plan.model_copy(update={"grader_id": plan.candidate_author_id})
    assert paired_summary(other, compare(plan, rows)) is None
    changed = [
        r.model_copy(update={"plan_sha256": other.sha256, "grader_id": other.grader_id})
        for r in rows
    ]
    assert paired_summary(other, compare(other, changed)) is None


def test_sensitivity_removes_whole_projects_without_leaking_identity():
    from alveo.learning.evaluate import compare, paired_summary

    plan, rows = _evaluation()
    for i, row in enumerate(rows):
        if row.side == "candidate" and row.project == _HELD_OUT:
            rows[i] = row.model_copy(update={"quality": row.quality - 1500})
    record = compare(plan, rows)
    assert not record.passed
    report = paired_summary(plan, record)
    assert report["sensitivity"] == {
        "omitted_unit": "project",
        "mean_delta_min": -500,
        "mean_delta_max": 1000,
        "direction_changes": True,
    }
    assert "unseen" not in str(report)
    assert paired_summary(plan, compare(plan, rows[:-1])) is None


def test_sensitivity_preserves_pair_weight_when_project_sizes_differ():
    from alveo.learning.evaluate import compare, paired_summary

    plan, rows = _evaluation()
    first, second = plan.fixtures
    third = first.model_copy(
        update={
            "id": "third",
            "sha256": _sha("third"),
            "project": ProjectScope(tenant_id="synthetic", project_id="third-project"),
        }
    )
    fourth = first.model_copy(update={"id": "fourth", "sha256": _sha("fourth")})
    plan = plan.model_copy(update={"fixtures": (first, second, third, fourth)})
    expanded = []
    for fixture, delta in zip(plan.fixtures, [0, 100, 400, 0], strict=True):
        for row in rows:
            if row.fixture_id != first.id:
                continue
            expanded.append(
                row.model_copy(
                    update={
                        "fixture_id": fixture.id,
                        "fixture_sha256": fixture.sha256,
                        "project": fixture.project,
                        "plan_sha256": plan.sha256,
                        "quality": 6000 + (delta if row.side == "candidate" else 0),
                        "receipt_sha256": _sha(f"{fixture.id}-{row.side}-{row.repetition}"),
                    }
                )
            )
    report = paired_summary(plan, compare(plan, expanded))
    assert report["sensitivity"]["mean_delta_min"] == 100 / 3
    assert report["sensitivity"]["mean_delta_max"] == 250
    assert report["sensitivity"]["direction_changes"] is False


def test_strong_average_cannot_hide_a_weaker_held_out_task():
    from alveo.learning.evaluate import compare, paired_summary

    plan, rows = _evaluation()
    rows = [
        row.model_copy(update={"quality": 5800 if row.project == _HELD_OUT else 9000})
        if row.side == "candidate"
        else row
        for row in rows
    ]
    record = compare(plan, reversed(rows))
    assert record.unseen_metrics.quality_gain > plan.minimum_quality_gain
    assert not record.passed
    assert [(error.code, error.fixture_id) for error in record.issues] == [
        ("held-out-quality-regression", "held-out")
    ]
    assert paired_summary(plan, record)["quality"]["losses"] == 2


def test_repeats_are_paired_before_comparing_held_out_task_means():
    from alveo.learning.evaluate import compare

    plan, rows = _evaluation()
    changed = [
        row.model_copy(update={"quality": 5900 if row.repetition == 1 else 8100})
        if row.side == "candidate"
        else row
        for row in rows
    ]
    assert compare(plan, changed).passed
