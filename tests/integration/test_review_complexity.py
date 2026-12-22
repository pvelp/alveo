"""Structural escalation only changes reviewer guidance, never the independent checks."""

import pytest
from test_balanced import advance, change, configured, result, runner, start
from test_work_orders import payload

from alveo.orchestration import chat_strategy
from alveo.providers.runtimes.chat_code import Scope

SCOPE = Scope(editable=["app.py"], context=["test_app.py"])
BASE = "def fee(n):\n    return n + 1\n"


@pytest.mark.parametrize(
    "after",
    [
        "def fee(n, net=False): return n + 1",
        "def fee(n=2): return n + 1",
        "def fee(n) -> bool: return n > 1",
        "def fee(n): return state.compute(n)",
        "def fee(n): return min(*n)",
        "def fee(n): return load(n)",
        "def fee(n): return sum(x for x in n)",
        "def fee(n):\n    global total\n    total += n\n    return total",
        "def fee(n):\n    for i in range(n):\n        n -= i\n    return n",
        "def fee(n): return n if n > 0 else (1 if n == 0 else (2 if n == -1 else 3))",
        "def fee(n): return bool(n and n and n and n)",
        "def fee(n):\n" + "    n += 1\n" * 24 + "    return n",
        "@cache\ndef fee(n): return n + 1",
        "from math import floor\ndef fee(n): return floor(n)",
        "def foo(n): return n",
        "def fee(n): return n\ndef helper(): return 42",
        "def fee(n): return (",
        "def fee(n): return " + "1+" * 1500 + "1",
    ],
)
def test_unknown_or_complex_structure_cannot_focus(after):
    assert not chat_strategy.simple_change(SCOPE, {"app.py": BASE}, {"app.py": after})
    assert not chat_strategy.simple_change(SCOPE, {"app.py": after}, {"app.py": BASE})


def test_light_shape_requires_a_complete_same_interface_replacement():
    files = {"app.py": BASE}
    assert chat_strategy.simple_change(SCOPE, files, {"app.py": "def fee(n): return max(0, n)"})
    assert not chat_strategy.simple_change(SCOPE, files, {})
    assert not chat_strategy.simple_change(SCOPE, files, {"extra.py": BASE})
    web = Scope(profile="web", editable=["app.js"], context=["app.test.js"])
    assert not chat_strategy.simple_change(web, {"app.js": "const x=1"}, {"app.js": "const x=2"})


@pytest.mark.parametrize("complexity", ["signature", "indirect", "branches"])
def test_real_review_escalates_without_changing_test_evidence(tmp_path, monkeypatch, complexity):
    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    group, op = start(p)
    after = {
        "signature": "def f(extra=0): return 1 + extra\n",
        "indirect": "def f(): return int.__add__(0, 1)\n",
        "branches": "def f(): return 1 if True else 2 if False else 3 if False else 4\n",
    }[complexity]
    answer = change()
    answer["files"][0]["content"] = after
    result(p, op, answer)
    advance(p, group, op, "test")
    (review,) = advance(p, group, op, "review")["calls"]
    prompt = review["args"]["prompt"]
    assert "Full review." in prompt and "Focused review." not in prompt
    assert review["args"]["threadId"] != op["args"]["threadId"]
    assert payload(review)["changes"] == {"app.py": after}
    assert payload(review)["test_report"] == {"status": "passed", "tests": 1}


@pytest.mark.parametrize(
    "original, changed",
    [
        ("def f(x, max): return x", "def f(x, max): return max(x, 0)"),
        ("def f(min, /, x): return x", "def f(min, /, x): return min(x, 0)"),
        (
            "def f(x, callback): return x",
            "def f(x, callback):\n    max = callback\n    return max(0, x)",
        ),
        ("def max(x): return x", "def max(x): return max(x)"),
    ],
)
def test_builtin_shadowing_needs_full_review_on_either_side(original, changed):
    for before, after in ((original, changed), (changed, original)):
        assert not chat_strategy.simple_change(SCOPE, {"app.py": before}, {"app.py": after})


@pytest.mark.parametrize(
    "unsafe",
    [
        "return n+1 if n else missing_value",
        "return n+1 if n else print",
        "return n+1 if n else max",
        "return n+1 if n else price",
        "return n+1 if n else 'failure'",
        "return n+1 if n else b'failure'",
        "return n+1 if n else None",
        "return 2 ** (2 ** n)",
        "n **= n\n    return n",
        "if n: total = n\n    return total",
        "total = total + 1\n    return total",
    ],
)
def test_uncertain_arithmetic_retain_full_review(unsafe):
    original = "def price(n): return n + 1"
    changed = f"def price(n):\n    {unsafe}\n"
    for before, after in ((original, changed), (changed, original)):
        assert not chat_strategy.simple_change(SCOPE, {"app.py": before}, {"app.py": after})


@pytest.mark.parametrize("annotation", ["missing_type", "max", "int()", "'int'"])
def test_nonliteral_or_unknown_type_annotation_is_uncertain(annotation):
    template = f"def price(n: {annotation}) -> int: return n + "
    assert not chat_strategy.simple_change(
        SCOPE, {"app.py": template + "1"}, {"app.py": template + "2"}
    )


def test_known_annotation_function_call_and_local_are_eligible():
    before = "def price(n: int, member: bool) -> int: return n"
    after = (
        "def price(n: int, member: bool) -> int:\n"
        "    total = max(0, n)\n"
        "    if member: total -= 1\n"
        "    return max(0, total)\n"
    )
    assert chat_strategy.simple_change(SCOPE, {"app.py": before}, {"app.py": after})
