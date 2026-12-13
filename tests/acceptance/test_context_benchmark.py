"""Reproduce the six paired synthetic context measurements without a model."""

import json
from pathlib import Path

from alveo.context.resolver import PRESETS


def test_paired_context_measurements(tmp_path):
    from benchmark_context import run

    report = run(tmp_path)
    assert {row["preset"] for row in report["pairs"]} == set(PRESETS)
    assert len(report["pairs"]) == 6
    for case in report["pairs"]:
        for run_result in (case["baseline"], case["selected"]):
            assert run_result["estimated_tokens"] <= case["budget"]
            assert run_result["quality"]["missing"] == []
            assert run_result["quality"]["invalid_citations"] == 0
            assert run_result["cost_usd_micros"] is None
            assert run_result["model_calls"] == 0
        assert (
            case["selected"]["quality"]["constraints"] == case["baseline"]["quality"]["constraints"]
        )
    assert report["median_reduction"] >= 0.40


def test_benchmark_rubric_detects_wrong_source_and_missing_constraint():
    from benchmark_context import grade

    assert (
        grade(
            {"rule": "Do not publish."}, {"rule": "Do not publish."}, [("rule", 1, 1, "Publish.")]
        )["invalid_citations"]
        == 1
    )
    assert grade({"rule": "Do not publish."}, {"rule": "Do not publish."}, [])["missing"] == [
        "rule"
    ]


def test_retained_measurements_are_reproducible(tmp_path):
    from benchmark_context import run

    source = Path(__file__).parents[2] / "specs/008-knowledge/evidence/context-benchmark.json"
    previous = json.loads(source.read_text())
    current = run(tmp_path)
    for result in (previous, current):
        for case in result["pairs"]:
            for name in ("selected", "baseline"):
                assert case[name].pop("assembly_ns") > 0
    assert previous == current
