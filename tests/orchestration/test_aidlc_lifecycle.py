from pathlib import Path

import pytest

from alveo.orchestration.lifecycle import LifecycleError, resolve_lifecycle
from alveo.providers.specs.speckit import read_speckit_context


def test_software_routes_pinned_stage_graph_with_explicit_depth() -> None:
    selection = resolve_lifecycle("software", canonical_provider="spec-kit", depth="standard")
    assert selection.id == "ai-dlc"
    assert selection.source == "software-default"
    assert selection.canonical_provider == "spec-kit"
    assert selection.checkpoint_owner == "alveo"
    by_id = {stage.id: stage for stage in selection.stages}
    assert len(by_id) == 34
    assert selection.stages[:3] == (
        by_id["workspace-scaffold"],
        by_id["workspace-detection"],
        by_id["state-init"],
    )
    index = {stage.id: position for position, stage in enumerate(selection.stages)}
    for stage in selection.stages:
        assert all(index[parent] < index[stage.id] for parent in stage.requires_stages)
    assert by_id["market-research"].skip_reason == "Outside standard workflow depth."
    assert by_id["requirements-analysis"].skip_reason is None
    assert set(by_id["approval-handoff"].requires_skip_evidence) == {
        "feasibility",
        "team-formation",
        "rough-mockups",
    }
    assert by_id["deployment-execution"].skip_reason == "Outside standard workflow depth."
    assert selection.stages[-1].id == "evolution"
    assert selection.stages[-1].source == "alveo"


def test_context_routes_refs_without_mutating_the_canonical_provider(tmp_path: Path) -> None:
    constitution = tmp_path / ".specify/memory/constitution.md"
    constitution.parent.mkdir(parents=True)
    constitution.write_text("# Rules\n")
    feature = tmp_path / "specs/001-feature"
    feature.mkdir(parents=True)
    for file in ("spec.md", "plan.md", "tasks.md"):
        (feature / file).write_text("# Provider-owned\n")
    context = read_speckit_context(tmp_path, "specs/001-feature")
    before = {item: item.read_bytes() for item in tmp_path.rglob("*.md")}
    selection = resolve_lifecycle(
        "software",
        canonical_provider="spec-kit",
        context=context,
        depth="mission",
        skips={"market-research": "The project is an internal tool."},
    )
    stages = {stage.id: stage for stage in selection.stages}
    assert stages["market-research"].skip_reason == "The project is an internal tool."
    assert stages["workspace-detection"].approval_required is False
    assert stages["requirements-analysis"].approval_required is True
    assert set(stages["requirements-analysis"].canonical_refs) == {
        ref for ref in context.artifacts if ref.kind in {"constitution", "spec", "plan", "tasks"}
    }
    assert selection.to_dict()["execution"] == {
        "owner": "alveo",
        "available": False,
        "reason": "No executor has qualified for this run.",
        "fallback": "Use the canonical provider manually with its required approvals and evidence.",
    }
    assert before == {item: item.read_bytes() for item in tmp_path.rglob("*.md")}
    assert not (tmp_path / "aidlc").exists()


@pytest.mark.parametrize(
    "skips",
    [
        {"arbitrary-stage": "Unknown stage."},
        {"requirements-analysis": "Needed anyway."},
        {"market-research": " "},
    ],
)
def test_rejects_reasons_for_unknown_or_required_stages(skips: dict[str, str]) -> None:
    with pytest.raises(LifecycleError):
        resolve_lifecycle("software", canonical_provider="spec-kit", depth="mission", skips=skips)


def test_profile_preferences_and_standalone_are_preserved() -> None:
    standalone = resolve_lifecycle("standalone", canonical_provider="none")
    direct = resolve_lifecycle("software", canonical_provider="spec-kit", configured="direct")
    previous = resolve_lifecycle("standalone", canonical_provider="none", configured="plan-execute")
    assert standalone.id == "direct"
    assert direct.id == "direct"
    assert previous.id == "plan-execute"
    assert all(not selected.stages for selected in (standalone, direct, previous))
    with pytest.raises(LifecycleError, match="Spec Kit"):
        resolve_lifecycle("software", canonical_provider="spec-kit", executor="aidlc-native")
    with pytest.raises(LifecycleError, match="qualification"):
        resolve_lifecycle("software", canonical_provider="native", executor="aidlc-native")
