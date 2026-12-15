"""Regression checks for the paired local context stress experiment."""

import json
from itertools import product
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    from benchmark_rot import run

    return run(tmp_path_factory.mktemp("rot").resolve())


def test_complete_matrix_preserves_core_and_enforces_budget(report):
    rows = report["cases"]
    assert len(rows) == 24
    assert {(c["noise"], c["position"], c["summary"]) for c in rows} == set(
        product((1, 9, 41, 161), ("early", "middle", "late"), (False, True))
    )
    for row in rows:
        assert (row["full"] is None) == (row["required_tokens"] > 4000)
        if row["noise"] <= 9:
            assert row["full"]["current"] == row["full"]["retired"] == 3
            assert row["full"]["tokens"] == row["required_tokens"]
        if row["noise"] == 161:
            assert row["full"] is None
            assert row["tail"]["current"] == (3 if row["position"] == "late" else 0)
        for arm in (row["full"], row["tail"], row["selected"]):
            if arm is not None:
                assert arm["core"] == 4 and arm["invalid"] == 0
                assert 0 < arm["tokens"] <= 4000


def test_history_can_hide_a_current_fact_even_when_the_full_input_fits(report):
    rows = report["cases"]
    assert rows
    for row in rows:
        arm = row["selected"]
        if row["summary"] or row["noise"] == 1 or row["position"] == "early":
            assert arm["current"] == 3
        if row["noise"] == 1:
            assert arm["retired"] == 3
    assert any(c["full"] and not c["summary"] and c["selected"]["current"] == 0 for c in rows)


def test_stale_pins_cannot_replay_cached_passages(report):
    assert len(report["cases"]) == 24
    for row in report["cases"]:
        assert row["warm_hits"] == 3
        assert row["rejected"] == 3
        assert row["recovered"] == row["selected"]["current"]


def test_retained_context_rot_measurements_reproduce(report):
    source = Path(__file__).parents[2] / "specs/008-knowledge/evidence/context-rot.json"
    assert report["cases"]
    assert json.loads(source.read_text()) == report
