"""Anonymous active time, setup and operator intervention accounting."""

import json

import pytest
from benchmark_delivery import compare
from test_delivery_metrics import sample

from alveo.ui.measurements import measurements


def tracked(**edits):
    row = sample()
    for name in ("commands", "questions", "approvals", "corrections", "human_ms"):
        del row[name]
    return dict(
        row,
        attention=dict(
            setup_ms=20,
            events=[
                dict(kind="approval", start_ms=3, end_ms=7),
                dict(kind="wait", start_ms=7, end_ms=30),
                dict(kind="question", start_ms=30, end_ms=40),
                dict(kind="work", start_ms=40, end_ms=49),
            ],
        ),
        **edits,
    )


def test_separate_interventions_from_setup_wait_and_unobserved_time():
    pairs = [
        dict(direct=sample(), balanced=tracked()),
        dict(direct=sample(), balanced=tracked(result="timeout", verified_ms=None)),
    ]
    report = measurements(json.dumps(pairs).encode())
    assert report["balanced"]["human_ms"] == 46
    detail = report["details"]["balanced"]
    assert detail == compare(pairs)["balanced"]
    assert detail["human_ms_per_accepted"] == 46
    assert detail["attention"] == dict(
        observed=2,
        setup_ms=40,
        setup_active_ms=8,
        delivery_active_ms=38,
        wait_ms=46,
        interventions=2,
        setup_interventions=2,
    )
    assert detail["approvals"] == detail["questions"] == 2
    assert "attention" not in report["details"]["direct"]
    assert "start_ms" not in json.dumps(report)


def test_measured_zero_is_not_missing():
    a = tracked()
    a["attention"]["events"] = []
    r = compare([dict(direct=sample(), balanced=a), dict(direct=sample(), balanced=sample())])
    assert r["balanced"]["attention"]["observed"] == 1
    assert r["balanced"]["attention"]["interventions"] == 0
    assert r["balanced"]["human_ms"]["median"] == 12.5


@pytest.mark.parametrize(
    "bad",
    [
        {"start_ms": 6},
        {"start_ms": True},
        {"end_ms": 101},
        {"end_ms": 7},
        {"kind": "message"},
        {"description": "private"},
    ],
)
def test_bad_event(bad):
    a = tracked()
    a["attention"]["events"][1].update(bad)
    with pytest.raises(ValueError):
        compare([dict(direct=sample(), balanced=a)])


@pytest.mark.parametrize("extra", [{"human_ms": 22}, {"questions": 0}, {"approvals": True}])
def test_conflicting_manual_counters(extra):
    with pytest.raises(ValueError):
        compare([dict(direct=sample(), balanced=tracked(**extra))])


def test_identity_and_wall_time_enforced():
    a = tracked()
    a["attention"]["setup_ms"] = 101
    with pytest.raises(ValueError):
        compare([dict(direct=a, balanced=sample())])
    a = tracked()
    a["attention"]["setup_ms"] = 5
    with pytest.raises(ValueError):
        compare([dict(direct=a, balanced=sample())])


def test_mismatched_setup_count():
    setup = dict(ready=True, goals=1, commands=0, questions=0, approvals=0)
    with pytest.raises(ValueError):
        compare([dict(direct=tracked(setup=setup), balanced=sample())])
