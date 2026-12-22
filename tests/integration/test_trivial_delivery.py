"""Compare the actual messages sent for low-risk and sensitive Balanced assignments."""

import pytest
from test_balanced import (
    APPROVE,
    LATER,
    REQUEST,
    SOURCE,
    TEST,
    advance,
    call,
    change,
    configured,
    integrate,
    order,
    result,
    runner,
)
from test_work_orders import payload


def test_trivial_change_cuts_instruction_bytes_and_keeps_verification(tmp_path, monkeypatch):
    sizes = {}
    for path, objective in [
        ("light", "Correct API rounding for positive inputs"),
        ("full", "Correct API rounding for payment inputs"),
    ]:
        root = tmp_path / path
        root.mkdir()
        p = configured(root)
        (p[0] / REQUEST).write_text(objective)
        runs = runner(monkeypatch, "passed", "passed")
        body = {**order(p), "mode": "balanced", "assigned": {REQUEST: "backend"}}
        preview = call(p, body)
        assert preview["delivery"]["path"] == path
        grant = call(p, body, preview["digest"])
        group = grant["group"]
        (op,) = grant["calls"]
        result(p, op, change())
        advance(p, group, op, "review", deny=True)
        advance(p, group, op, "test")
        (review,) = advance(p, group, op, "review")["calls"]
        assert review["args"]["threadId"] != op["args"]["threadId"]
        assert payload(review)["test_report"] == {"status": "passed", "tests": 1}
        assert payload(review)["changes"] == {"app.py": "def f():\n    return 1\n"}
        sizes[path] = []
        for item in op, review:
            assert payload(item)["objective"] == objective
            assert payload(item)["files"] == {"app.py": SOURCE, "test_app.py": TEST}
            instructions = item["args"]["prompt"].rsplit("\n", 1)[0]
            assert item["token"] in instructions.splitlines()
            sizes[path].append(len(instructions.encode()))
        command = {**integrate(op), "group": group}
        call(p, command, deny=True)
        result(p, review, APPROVE, LATER)
        patch = call(p, command)
        assert len(runs) == 2 and runs[0] == runs[1]
        assert not patch["accepted"] and (p[0] / "app.py").read_text() == SOURCE
    for light, full in zip(sizes["light"], sizes["full"], strict=True):
        assert light <= 0.8 * full, sizes


@pytest.mark.parametrize(
    "objective",
    ["Change the public API signature", "Maybe fix this", "Replace the network client"],
)
def test_uncertainty_or_exposure_never_uses_short_path(tmp_path, objective):
    p = configured(tmp_path)
    (p[0] / REQUEST).write_text(objective)
    preview = call(p, {**order(p), "mode": "balanced", "assigned": {REQUEST: "backend"}})
    assert preview["delivery"]["path"] == "full"


@pytest.mark.parametrize("name", ["tests.py", "testvalue.py", "test.py"])
def test_second_discoverable_suite_is_never_treated_as_a_module(tmp_path, name):
    p = configured(tmp_path)
    (p[0] / name).write_text(TEST)
    code = {REQUEST: {"editable": [name], "context": ["test_app.py"]}}
    preview = call(p, {**order(p), "mode": "balanced", "code": code})
    assert preview["delivery"]["path"] == "full"
