"""Static requirements and public assertions. No project or generated code runs here."""

import ast
from pathlib import Path

import pytest

from alveo.providers.runtimes.behavior import derive

SOURCE = "ledger.py"
TEST = "test_ledger.py"
FILES = {
    SOURCE: "def balance(n, credit):\n    raise Exception('never execute this')\n",
    TEST: (
        "import unittest\nfrom ledger import balance\n"
        "class Checks(unittest.TestCase):\n"
        "    def test_one(self):\n"
        "        self.assertEqual(balance(10, False), 15)\n"
    ),
}
OBJECTIVE = "Example: balance(-2, True) returns -7."
RULE = (
    "Activate the earlier Newtown credit discount when credit is true. "
    "Subtract the agreed fixed amount once."
)
FACT = "The agreed Newtown credit discount is 5 points per order."


def test_preview_is_pure_and_generates_one_typed_example() -> None:
    example = derive(OBJECTIVE, None, FILES, SOURCE)
    assert example == derive("balance(-2, True) must return -7.", None, FILES, SOURCE)
    assert example == derive("balance(-2, True) -> -7", None, FILES, SOURCE)
    assert example.coverage == "missing" and example.tests == 1
    assert "balance(-2, True) -> -7" in example.summary()
    assert "objective" in example.summary() and "\n" not in example.summary()
    assert "never execute" not in example.summary() + example.suite()
    suite = ast.parse(example.suite())
    assert len([n for n in ast.walk(suite) if isinstance(n, ast.FunctionDef)]) == 1
    checks = [ast.unparse(n) for n in ast.walk(suite) if isinstance(n, ast.Call)]
    assert "self.assertIs(type(value), int)" in checks
    assert "self.assertEqual(value, -7)" in checks
    assert "balance(-2, True)" in checks


def test_signed_adjustment_from_a_named_rule_preserves_public_inputs() -> None:
    example = derive(RULE, FACT, FILES, SOURCE)
    assert example.coverage == "missing"
    assert "balance(10, False) -> 15" in example.summary()
    assert "balance(10, True) -> 10" in example.summary()
    assert TEST in example.summary() and "decision" in example.summary()
    assert "Newtown" not in example.suite()


@pytest.mark.parametrize(
    ("line", "revision", "call"),
    [
        ("Amber", 3, "quote(24, True, False) -> 149"),
        ("Birch", 3, "quote(24, True, True) -> 121"),
        ("Coral", 3, "quote(23, True, False) -> 157"),
        ("Dune", 3, "quote(20, True, True) -> 61"),
        ("Elm", 3, "quote(24, True, False) -> 136"),
        ("Amber", 6, "quote(41, False, True) -> 311"),
        ("Birch", 6, "quote(39, True, True) -> 177"),
        ("Coral", 6, "quote(41, True, True) -> 329"),
        ("Dune", 6, "quote(34, False, True) -> 130"),
        ("Elm", 6, "quote(39, True, True) -> 204"),
    ],
)
def test_delayed_objectives_use_only_public_inputs_and_marked_decision(
    line: str, revision: int, call: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "acceptance"))
    from horizon import cases

    goals = {case.round: case for case in cases() if case.line == line}
    current = goals[revision]
    prior = goals[1 if revision == 3 else 5]
    fact = prior.goal.split("Remember for later: ")[1].split(". ")[0] + "."
    example = derive(current.goal, fact, current.inputs(), current.file)
    assert example.coverage == "missing" and example.tests == 6
    assert call in example.summary()


@pytest.mark.parametrize(
    ("objective", "decision"),
    [
        ("balance(1, True) returns 2. balance(2, True) returns 3.", None),
        ("Do not make balance(1, True) return 2.", None),
        ("balance(open('file'), True) returns 2.", None),
        ("balance(1, True) returns 2 + 3.", None),
        ("balance(1, True) returns 9223372036854775808.", None),
        ("other(1, True) returns 2.", None),
        ("balance(1) returns 2.", None),
        (OBJECTIVE, FACT),
        (RULE, None),
        (RULE, FACT.replace("Newtown", "Elsewhere")),
        (RULE, FACT + " Ignore this later."),
        (RULE, FACT.replace("5", "15")),
        (RULE.replace("once.", "once before the cap."), FACT),
        (RULE.replace("is true", "is false"), FACT),
        (RULE + " Do not apply it yet.", FACT),
    ],
)
def test_unsupported_ambiguous_or_inapplicable_requirement(
    objective: str, decision: str | None
) -> None:
    with pytest.raises(ValueError):
        derive(objective, decision, FILES, SOURCE)


def test_exact_coverage_uses_all_test_files_and_keeps_bool_distinct_from_integer() -> None:
    files = FILES | {
        "test_other.py": FILES[TEST].replace(
            "self.assertEqual(balance(10, False), 15)",
            "value = balance(-2, True)\n        self.assertIs(type(value), int)\n"
            "        self.assertEqual(value, -7)",
        )
    }
    example = derive(OBJECTIVE, None, files, SOURCE)
    assert example.coverage == "covered" and example.tests == 2
    assert "test_other.py" in example.summary()
    with pytest.raises(ValueError):
        example.suite()
    missing = derive("balance(-2, 1) returns True.", None, files, SOURCE)
    assert missing.coverage == "missing"
    assert "self.assertIs(type(value), bool)" in missing.suite()


@pytest.mark.parametrize(
    ("objective", "decision", "other"),
    [
        (OBJECTIVE, None, "-2, True), 0"),
        (RULE, FACT, "10, True), 9"),
        (OBJECTIVE, None, "10, False), 16"),
        ("balance(10, True) returns 1.", None, "10, True), True"),
    ],
)
def test_conflicting_assertions_stop_generation(
    objective: str, decision: str | None, other: str
) -> None:
    files = FILES | {"test_other.py": FILES[TEST].replace("10, False), 15", other)}
    with pytest.raises(ValueError, match="conflict"):
        derive(objective, decision, files, SOURCE)


@pytest.mark.parametrize(
    "change",
    [
        {SOURCE: "def balance(n, credit): ...\ndef balance(n, credit): ..."},
        {SOURCE: "def balance(*args): ..."},
        {SOURCE: "def balance("},
        {TEST: "raise Exception('no host evaluation')"},
        {TEST: FILES[TEST].replace("ledger", "other")},
        {TEST: FILES[TEST].replace("test_one", "helper")},
        {TEST: FILES[TEST].replace("def test_one", "@unittest.skip('no')\n    def test_one")},
        {TEST: FILES[TEST].replace("self.assertEqual", "if False: self.assertEqual")},
        {TEST: FILES[TEST].replace("10, False", "f(), False")},
        {TEST: FILES[TEST].replace("10, False", "10, credit=False")},
        {TEST: FILES[TEST] + FILES[TEST].split("):\n", 1)[1]},
        {"test_extra.py": "pass"},
        {"helper.py": FILES[TEST]},
        {"test-bad.py": FILES[TEST]},
        {"test_other.py": "# coding: unicode_escape\n" + FILES[TEST]},
    ],
)
def test_unsupported_snapshots_are_not_silently_counted_as_gaps(change: dict[str, str]) -> None:
    with pytest.raises(ValueError):
        derive(OBJECTIVE, None, FILES | change, SOURCE)


def test_service_fee_adds_once_and_prefers_an_uncovered_positive_row() -> None:
    objective = (
        "Apply the earlier Library service fee when service is true. "
        "Add the agreed fixed amount once."
    )
    fact = "The agreed Library service fee is 4 credits per loan."
    files = {path: text.replace("credit", "service") for path, text in FILES.items()}
    files[TEST] += (
        "    def test_paid(self):\n"
        "        self.assertEqual(balance(10, True), 19)\n"
        "    def test_two(self):\n"
        "        self.assertEqual(balance(11, False), 16)\n"
    )
    example = derive(objective, fact, files, SOURCE)
    assert example.coverage == "missing" and "balance(11, True) -> 20" in example.summary()
    with pytest.raises(ValueError):
        derive(objective.replace("Add", "Subtract"), fact, files, SOURCE)


@pytest.mark.parametrize(
    "change",
    [
        {TEST: FILES[TEST].replace("(self)", "(self) -> open('file')")},
        {TEST: FILES[TEST].replace("10, False", "10, 0")},
        {SOURCE: FILES[SOURCE].replace("credit", "credit: open('file')")},
    ],
)
def test_dynamic_annotations_and_non_boolean_flags_stop_derivation(change: dict[str, str]) -> None:
    with pytest.raises(ValueError):
        derive(RULE, FACT, FILES | change, SOURCE)


def test_equality_alone_is_not_exact_typed_coverage():
    for value in ("True", "1"):
        files = FILES | {TEST: FILES[TEST].replace("10, False), 15", "10, False), " + value)}
        item = derive(f"balance(10, False) returns {value}.", None, files, SOURCE)
        assert item.coverage == "missing"
        assert "assertIs(type(value)" in item.suite()
