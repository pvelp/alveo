import json
from dataclasses import replace
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.cli import app
from alveo.config import BootstrapManifest
from alveo.providers.specs import aidlc_bridge

FEATURE = "delivery/custom launch"


@pytest.fixture
def product(tmp_path: Path) -> Path:
    sources = {
        ".specify/memory/constitution.md": b"# Rules\n",
        f"{FEATURE}/spec.md": b"# Private feature requirements\n",
        f"{FEATURE}/plan.md": b"# Private architecture\n",
        f"{FEATURE}/tasks.md": b"- [ ] T001 [P] [US1] Private task description\r\n",
    }
    for relative, content in sources.items():
        file = tmp_path / relative
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content)
    manifest = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "delivery", "kind": "software", "roots": ["."]}}
    )
    plan = compile_plan(manifest, tmp_path)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    return tmp_path


def test_cli_binds_to_the_existing_feature_and_does_not_create_shadow_state(product: Path) -> None:
    before = {item: item.read_bytes() for item in product.rglob("*") if item.is_file()}
    result = CliRunner().invoke(
        app, ["workflow", "bind", "--root", str(product), "--feature", FEATURE, "--task", "T001"]
    )
    assert result.exit_code == 0, result.output
    binding = json.loads(result.stdout)
    assert binding["feature"] == FEATURE
    assert binding["canonical_provider"] == "spec-kit"
    assert binding["checkpoint_owner"] == "alveo"
    assert binding["execution_available"] is False
    assert binding["task"]["id"] == "T001"
    assert binding["task"]["source"]["path"] == f"{FEATURE}/tasks.md"
    stages = {stage["id"]: stage for stage in binding["stages"]}
    assert stages["requirements-analysis"]["approval_required"]
    assert stages["code-generation"]["task_ids"] == ["T001"]
    assert stages["workspace-detection"]["task_ids"] == []
    assert "Private" not in result.stdout
    assert before == {item: item.read_bytes() for item in product.rglob("*") if item.is_file()}


def native_export(binding):
    return aidlc_bridge.NativeHandoff(
        upstream_revision=binding.upstream_revision,
        binding_sha256=binding.digest,
        source_sha256="b" * 64,
        owner="aidlc-native",
        writable=False,
        stages=tuple(
            aidlc_bridge.NativeStageEvidence(
                stage=stage.id,
                status="skipped" if stage.skip_reason else "completed",
                skip_reason=stage.skip_reason,
                artifacts=stage.canonical_refs,
                check_sha256="c" * 64 if not stage.skip_reason else None,
                approval_sha256="d" * 64 if stage.approval_required else None,
            )
            for stage in binding.stages
            if stage.phase != "evolution"
        ),
    )


def test_native_export_parity_requires_separately_verified_evidence(product: Path) -> None:
    binding = aidlc_bridge.bind_speckit_lifecycle(product, FEATURE, "T001")
    export = native_export(binding)
    report = aidlc_bridge.preview_handoff(binding, export, verified=None)
    assert "unverified-source" in report.issues
    assert report.authorizes_handoff is False
    result = aidlc_bridge.preview_handoff(binding, export, verified=export)
    assert result.issues == ()
    assert result.authorizes_handoff is False


def test_native_preview_rechecks_a_held_binding_after_a_spec_change(product: Path) -> None:
    binding = aidlc_bridge.bind_speckit_lifecycle(product, FEATURE, "T001")
    export = native_export(binding)
    (product / FEATURE / "spec.md").write_text("# Changed requirement\n")
    result = aidlc_bridge.preview_handoff(binding, export, verified=export)
    assert "stale-binding" in result.issues


def test_cli_inspects_pinned_native_state_with_open_gate_and_custom_stage(product: Path) -> None:
    snapshot = product / "aidlc-state.md"
    snapshot.write_text(
        "# AI-DLC State Tracking\n"
        "\n## Project Information\n"
        "- **Project**: Private upstream project\n"
        "- **State Version**: 8\n"
        "\n## Stage Progress\n"
        "<!-- Checkbox states -->\n"
        "\n### INITIALIZATION PHASE\n"
        "- [x] workspace-scaffold — EXECUTE\n"
        "\n### IDEATION PHASE\n"
        "- [ ] market-research — SKIP\n"
        "\n### INCEPTION PHASE\n"
        "- [?] requirements-analysis — EXECUTE\n"
        "- [S] custom-review — SKIP (Private skip explanation)\n"
        "\n## Current Status\n"
        "- **Status**: Running\n"
    )
    before = snapshot.read_bytes()
    result = CliRunner().invoke(
        app,
        [
            "workflow",
            "bind",
            "--root",
            str(product),
            "--feature",
            FEATURE,
            "--task",
            "T001",
            "--native-state",
            "aidlc-state.md",
        ],
    )
    assert result.exit_code == 0, result.output
    handoff = json.loads(result.stdout)["native_handoff"]
    assert handoff["state"]["path"] == "aidlc-state.md"
    assert handoff["stages"]["requirements-analysis"] == "awaiting-approval"
    assert handoff["stages"]["market-research"] == "pending"
    assert handoff["planned_actions"]["market-research"] == "skip"
    assert "overlapping-writable-owner" in handoff["issues"]
    assert "unmapped-stage:custom-review" in handoff["issues"]
    assert "unverified-source" in handoff["issues"]
    assert handoff["authorizes_handoff"] is False
    assert "Private" not in result.stdout
    assert snapshot.read_bytes() == before


@pytest.mark.parametrize(
    ("name", "unit_statuses", "running"),
    [
        ("state-completed.md", ["completed"], False),
        ("state-construction.md", ["completed", "active"], True),
    ],
)
def test_pinned_upstream_fixture_preserves_unmapped_unit_progress(
    product: Path, name: str, unit_statuses: list[str], running: bool
) -> None:
    fixture = Path(__file__).parents[1] / "fixtures/aidlc" / name
    snapshot = product / "aidlc-state.md"
    snapshot.write_bytes(fixture.read_bytes())
    binding = aidlc_bridge.bind_speckit_lifecycle(product, FEATURE, "T001", depth="mission")
    handoff = aidlc_bridge.inspect_native_state(binding, snapshot.name)
    assert "functional-design" not in handoff["stages"]
    assert [unit["functional-design"] for unit in handoff["unit_progress"]] == unit_statuses
    assert ("overlapping-writable-owner" in handoff["issues"]) == running
    assert "unmapped-unit-progress" in handoff["issues"]
    assert handoff["authorizes_handoff"] is False


@pytest.mark.parametrize(
    ("failure", "issue"),
    [
        ("writable", "overlapping-writable-owner"),
        ("custom", "unmapped-stage:custom-stage"),
        ("missing", "missing-stage:requirements-analysis"),
        ("status", "unsupported-status:requirements-analysis"),
        ("source", "canonical-refs:requirements-analysis"),
        ("check", "unverified-check:requirements-analysis"),
        ("approval", "unverified-approval:requirements-analysis"),
        ("skip", "skip-reason:market-research"),
        ("stale", "stale-binding"),
    ],
)
def test_lossy_or_conflicting_export_requires_reconciliation(
    product: Path, failure: str, issue: str
) -> None:
    binding = aidlc_bridge.bind_speckit_lifecycle(product, FEATURE, "T001")
    verified = native_export(binding)
    export = verified
    if failure == "writable":
        export = replace(export, writable=True)
    elif failure == "custom":
        extra = aidlc_bridge.NativeStageEvidence(stage="custom-stage", status="completed")
        export = replace(export, stages=(*export.stages, extra))
    elif failure == "missing":
        export = replace(
            export,
            stages=tuple(
                stage for stage in export.stages if stage.stage != "requirements-analysis"
            ),
        )
    elif failure == "stale":
        (product / FEATURE / "spec.md").write_text("# Changed requirement\n")
        binding = aidlc_bridge.bind_speckit_lifecycle(product, FEATURE, "T001")
    else:
        target = "market-research" if failure == "skip" else "requirements-analysis"
        changes = {
            "status": {"status": "needs-information"},
            "source": {"artifacts": ()},
            "check": {"check_sha256": None},
            "approval": {"approval_sha256": "e" * 64},
            "skip": {"skip_reason": "Unreviewed"},
        }
        export = replace(
            export,
            stages=tuple(
                replace(stage, **changes[failure]) if stage.stage == target else stage
                for stage in export.stages
            ),
        )
    report = aidlc_bridge.preview_handoff(binding, export, verified=verified)
    assert issue in report.issues
    assert report.authorizes_handoff is False


@pytest.fixture
def native_workspace(product):
    import hashlib

    from alveo.domain.canonical import ArtifactRef
    from alveo.orchestration.runs import _project
    from alveo.security.authority import (
        AuthorityAssignment,
        AuthorityRole,
        AuthorityRoster,
        IdentityKind,
    )
    from alveo.security.policy import Principal

    binding = aidlc_bridge.bind_speckit_lifecycle(product, FEATURE, "T001", depth="mission")
    fixture = Path(__file__).parents[1] / "fixtures/aidlc/state-completed.md"
    snapshot = product / "native/aidlc-state.md"
    snapshot.parent.mkdir()
    snapshot.write_bytes(fixture.read_bytes().replace(b"[unit-name]", b"shopping-cart"))
    pins = []

    def receipt(stage, kind):
        data = f"Reviewed {stage} {kind}".encode()
        relative = f"native/{stage}.{kind}"
        (product / relative).write_bytes(data)
        pins.append(ArtifactRef(kind, relative, hashlib.sha256(data).hexdigest()))
        return pins[-1].sha256

    exported = native_export(binding)
    reviewed = replace(
        exported,
        unit="shopping-cart",
        source_sha256=hashlib.sha256(snapshot.read_bytes()).hexdigest(),
        stages=tuple(
            replace(
                stage,
                check_sha256=receipt(stage.stage, "check"),
                approval_sha256=receipt(stage.stage, "approval") if stage.approval_sha256 else None,
            )
            for stage in exported.stages
        ),
    )
    scope = _project(product).scope
    ids = {"tenant_id": scope.tenant_id, "project_id": scope.project_id}
    reviewer = Principal(actor_id="reviewer", **ids)
    roster = AuthorityRoster(
        **ids,
        assignments=(AuthorityAssignment(reviewer, AuthorityRole.REVIEWER, IdentityKind.SERVICE),),
    )
    return (
        binding,
        snapshot,
        reviewed,
        {"verified": reviewed, "reviewer": reviewer, "roster": roster, "receipts": tuple(pins)},
    )


def test_native_workspace_parity_checks_independent_receipts_and_never_switches_owner(
    native_workspace,
):
    binding, snapshot, export, review = native_workspace
    root = binding.feature.cwd
    before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    report = aidlc_bridge.validate_native_workspace(
        binding, "native/aidlc-state.md", export, **review
    )
    assert report.issues == ()
    assert not report.authorizes_handoff
    assert {p: p.read_bytes() for p in root.rglob("*") if p.is_file()} == before
    (snapshot.parent / "requirements-analysis.approval").write_text("replaced approval")
    stale = aidlc_bridge.validate_native_workspace(
        binding, "native/aidlc-state.md", export, **review
    )
    assert "stale-receipt:requirements-analysis:approval" in stale.issues


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("Completed\n- **Last Updated", "Running\n- **Last Updated", "overlapping-writable-owner"),
        ("shopping-cart", "different-unit", "unmapped-unit-progress"),
        ("[x] code-generation", "[?] code-generation", "native-status:code-generation"),
        ("[x] code-generation", "[x] custom-stage", "unmapped-stage:custom-stage"),
        (
            "[x] code-generation — EXECUTE",
            "[x] code-generation — SKIP",
            "native-action:code-generation",
        ),
        ("### CONSTRUCTION PHASE", "### OPERATION PHASE", "native-phase:code-generation"),
    ],
)
def test_even_reviewed_exports_cannot_hide_loss_in_native_state(
    native_workspace, old, new, expected
):
    import hashlib

    binding, snapshot, export, review = native_workspace
    snapshot.write_text(snapshot.read_text().replace(old, new))
    changed = replace(export, source_sha256=hashlib.sha256(snapshot.read_bytes()).hexdigest())
    review["verified"] = changed
    report = aidlc_bridge.validate_native_workspace(
        binding, "native/aidlc-state.md", changed, **review
    )
    assert expected in report.issues


def test_native_workspace_blocks_unverified_actor_and_incomplete_pin_set(native_workspace):
    binding, snapshot, export, review = native_workspace
    review["reviewer"] = replace(review["reviewer"], actor_id="worker")
    review["receipts"] = ()
    report = aidlc_bridge.validate_native_workspace(
        binding, "native/aidlc-state.md", export, **review
    )
    assert "independent-review-required" in report.issues
    assert "stale-receipt:requirements-analysis:approval" in report.issues


def test_review_cannot_silently_drop_a_skipped_stage(product):
    binding = aidlc_bridge.bind_speckit_lifecycle(product, FEATURE, "T001")
    export = native_export(binding)
    reviewed = replace(
        export, stages=tuple(s for s in export.stages if s.stage != "market-research")
    )
    report = aidlc_bridge.preview_handoff(binding, export, verified=reviewed)
    assert "unverified-stage:market-research" in report.issues


def test_workspace_requires_distinct_receipt_bytes_per_claim(native_workspace):
    binding, _, export, review = native_workspace
    original = export.stages[0].check_sha256
    changed = replace(
        export,
        stages=(
            replace(export.stages[0], check_sha256=export.stages[1].check_sha256),
            *export.stages[1:],
        ),
    )
    review.update(
        verified=changed,
        receipts=tuple(pin for pin in review["receipts"] if pin.sha256 != original),
    )
    report = aidlc_bridge.validate_native_workspace(
        binding, "native/aidlc-state.md", changed, **review
    )
    assert "reused-receipt" in report.issues


def test_native_stage_cannot_append_an_ambiguous_second_action(native_workspace):
    binding, snapshot, _, _ = native_workspace
    snapshot.write_text(snapshot.read_text().replace(" — EXECUTE", " — EXECUTE SKIP"))
    with pytest.raises(ValueError, match="unsupported"):
        aidlc_bridge.inspect_native_state(binding, "native/aidlc-state.md")
