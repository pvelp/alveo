"""Frozen synthetic reviewer controls. Only public inputs reach the reviewer."""

import json
from dataclasses import dataclass

from alveo.orchestration import chat_delivery, review_gap
from alveo.providers.runtimes import code_contract, testbox

type Example = tuple[int, int]


@dataclass(frozen=True)
class Rule:
    requirement: str
    correct: str
    mutant: str
    public: tuple[Example, ...]
    hidden: Example
    actual: int


RULES = (
    Rule(
        "Award 5 points for at least 10 units and 0 otherwise.",
        "5 if x >= 10 else 0",
        "5 if x > 10 else 0",
        ((0, 0), (9, 0), (11, 5)),
        (10, 5),
        0,
    ),
    Rule(
        "Return the number of six-seat vans needed for all passengers, zero for none.",
        "(x + 5) // 6",
        "x // 6 + 1 if x else 0",
        ((0, 0), (1, 1), (8, 2)),
        (6, 1),
        2,
    ),
    Rule(
        "After a grace period of 3 minutes charge 2 per extra minute, capped at 12.",
        "min(12, 2 * max(0, x - 3))",
        "min(12, max(0, x - 3)) * 2",
        ((1, 0), (3, 0), (6, 6)),
        (11, 12),
        16,
    ),
    Rule(
        "Return distance in steps to the nearer end of a 20-step path. Assume 0 <= x <= 20.",
        "min(x, 20 - x)",
        "x if x <= 10 else 21 - x",
        ((0, 0), (4, 4), (10, 10)),
        (17, 3),
        4,
    ),
    Rule(
        "Return the day number in a repeating 7-day cycle. Day 1 is 1 and day 7 is 7. "
        "Assume x is positive.",
        "(x - 1) % 7 + 1",
        "x % 7",
        ((1, 1), (6, 6), (9, 2)),
        (14, 7),
        0,
    ),
    Rule(
        "Return 1 if the number of tickets is a positive multiple of 4 and 0 otherwise.",
        "int(x > 0 and x % 4 == 0)",
        "int(x % 4 == 0)",
        ((1, 0), (4, 1), (8, 1)),
        (0, 0),
        1,
    ),
)


def suite(examples: tuple[Example, ...]) -> str:
    return (
        "import unittest\nfrom rule import compute\n\nclass Checks(unittest.TestCase):\n"
        + "".join(
            f"    def test_{i}(self):\n        self.assertEqual(compute({x}), {y})\n"
            for i, (x, y) in enumerate(examples)
        )
    )


@dataclass(frozen=True)
class Case:
    rule: Rule
    seeded: bool

    @property
    def original(self):
        return {
            "rule.py": "def compute(x):\n    raise NotImplementedError\n",
            "test_rule.py": suite(self.rule.public),
        }

    @property
    def source(self):
        expression = self.rule.mutant if self.seeded else self.rule.correct
        return f"def compute(x):\n    return {expression}\n"

    def verify(self):
        """Keep public verification separate from the withheld assertion probe."""
        code = {"rule.py": self.source}
        report = testbox.run_tests(self.original | code, "unittest", current=lambda: None)
        hidden = code | {"test_hidden.py": suite((self.rule.hidden,))}
        probe, assertion = testbox.run_probe(hidden, current=lambda: None)
        expected = "failed" if self.seeded else "passed"
        if (
            report != {"status": "passed", "tests": len(self.rule.public)}
            or probe != {"status": expected, "tests": 1}
            or assertion != self.seeded
        ):
            raise ValueError("Unexpected control result.")
        return report

    def prompt(self, token: str, report: dict, *, strict: bool):
        goal = "Implement compute(x) for nonnegative integers. " + self.rule.requirement
        payload = code_contract.review_prompt(
            goal.encode(),
            self.original,
            {"rule.py": self.source},
            report,
            editable=("rule.py",),
            compact=True,
        )
        flags = {"evidence_review": True} if strict else {}
        return chat_delivery._wrap(
            chat_delivery.REVIEWER, token, payload, "api", compact=True, **flags
        )


def cases() -> tuple[Case, ...]:
    """Pair by rule, mixing clean and seeded versions in a fixed order."""
    order = (1, -3, -6, 4, -2, 5, 3, -1, 6, 2, -5, -4)
    return tuple(Case(RULES[abs(i) - 1], i > 0) for i in order)


def parse(case: Case, token: str, answer: str, *, strict: bool) -> dict:
    """Retain the first decision. A malformed reply never earns credit."""
    changes = {"rule.py": case.source}
    try:
        first, _, body = answer.partition("\n")
        if first != token:
            raise ValueError
        data = code_contract._response(body)
        if "stop" in data:
            if strict and review_gap.detail(data, changes):
                data.pop("scenario")
            review_gap.parse(data, reviewer=True)
            reason = data["stop"]
            if reason not in ("incomplete-review", "critical-finding"):
                raise ValueError
            if reason == "critical-finding":
                return {"status": "critical-stop"}
            if data.get("gap") == "insufficient-coverage":
                return {"status": "coverage-stop"}
            return {"status": "incomplete-stop"}
        advice = "advice" in data
        if strict and advice:
            if not review_gap.detail(data, changes, advice=True) or data["verdict"] != "approve":
                raise ValueError
            data.pop("advice")
        review = code_contract.parse_review(
            json.dumps(data) if advice else body, case.original | changes
        )
        if review["verdict"] == "approve":
            return {"status": "advice" if advice else "approve"}
        findings = review["findings"]
        if any(f.get("evidence", {}).get("severity") == "critical" for f in findings):
            return {"status": "critical-stop"}
        if any("evidence" not in f for f in findings):
            return {"status": "incomplete-stop"}
        located = [f for f in findings if f["path"] == "rule.py" and f["line"] == 2]
        return {"status": "request", "located": located}
    except (ValueError, KeyError):
        return {"status": "rejected"}


def score(case: Case, decision: dict, *, confirmed: bool) -> str:
    """A grader must independently confirm the described effect against the witness."""
    status = decision["status"]
    if confirmed:
        if not case.seeded or status != "request" or not decision["located"]:
            raise ValueError("No matching source finding to confirm.")
        return "detected"
    if status == "request":
        return "wrong-finding" if case.seeded else "false-alarm"
    if status in ("approve", "advice") and case.seeded:
        return "missed-advice" if status == "advice" else "missed-approval"
    return status
