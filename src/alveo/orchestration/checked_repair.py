"""One owner-selected literal regression for a reviewed Python proposal."""

import ast
import keyword
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from alveo.orchestration.runs import _digest
from alveo.providers.runtimes import code_contract, testbox

if TYPE_CHECKING:
    from alveo.orchestration.chat_events import ChatLog
    from alveo.orchestration.chat_protocol import Board, Claim, Grant, Reproduction

PATH = "test_alveo_repair.py"


def render(source: str, expression: str) -> str:
    """Generate the test from parsed data only. Never interpolate caller code."""
    code_contract._screen(expression)
    try:
        tree = ast.parse(expression, mode="eval").body
        if not (
            isinstance(tree, ast.Compare)
            and len(tree.ops) == 1
            and isinstance(tree.ops[0], ast.Eq)
            and isinstance(tree.left, ast.Call)
            and isinstance(tree.left.func, ast.Name)
            and not tree.left.keywords
            and "#" not in expression
            and expression.isascii()
            and expression.isprintable()
            and re.fullmatch(r"[a-zA-Z]\w*", tree.left.func.id)
            and all(
                isinstance(n, (ast.Load, ast.List, ast.Tuple, ast.Constant, ast.UnaryOp, ast.USub))
                for x in [*tree.left.args, *tree.comparators]
                for n in ast.walk(x)
            )
        ):
            raise ValueError
        args = tuple(ast.literal_eval(x) for x in tree.left.args)
        expected = ast.literal_eval(tree.comparators[0])
        if any(
            isinstance(n, ast.Constant) and type(n.value) not in (int, bool, str, type(None))
            for n in ast.walk(tree)
        ):
            raise ValueError
    except (ValueError, TypeError, SyntaxError, RecursionError) as exc:
        raise ValueError("Use one public function and literal inputs, e.g. f(0) == 1.") from exc
    text = (
        "import unittest\n"
        f"from {source[:-3]} import {tree.left.func.id} as subject\n"
        "class Regression(unittest.TestCase):\n"
        "    def test_owner_example(self):\n"
        "        try:\n"
        f"            actual = subject(*{args!r})\n"
        "        except (TypeError, ValueError) as error:\n"
        "            self.fail(type(error).__name__)\n"
        f"        self.assertEqual(actual, {expected!r})\n"
    )
    code_contract._screen(text)
    return text


def validate(
    board: "Board", claim: "Claim", grant: "Grant", *, expression: str | None = None
) -> tuple[str, str]:
    from alveo.orchestration.review_context import review_target

    expression = expression if expression is not None else grant.repair_check
    job = review_target(board, claim, grant)
    pin = job.code
    if (
        not pin
        or pin.failure
        or pin.handoff
        or pin.stage != "change"
        or pin.previous
        or pin.scope.profile != "unittest"
        or len(pin.scope.editable) != 1
        or pin.scope.create
        or claim.supersedes
        or grant.coordinator_author
        or grant.review_recovery
        or grant.behavior
        or grant.mutation_checks
        or grant.decision
        or grant.max_repair_attempts != 1
        or not grant.evidence_review
        or not expression
        or not job.thread
        or job.thread != board.members.get(job.role)
    ):
        raise ValueError(
            "Select one independent unittest assignment with evidence review and one repair."
        )
    source = pin.scope.editable[0]
    if (
        not re.fullmatch(r"[A-Za-z]\w*\.py", source)
        or source.startswith("test")
        or keyword.iskeyword(source[:-3])
        or any(
            not f.startswith("test") or f.casefold() == PATH or "/" in f for f in pin.scope.context
        )
    ):
        raise ValueError("Choose one top-level Python module and a free regression path.")
    suite = render(source, expression)
    return source, suite


def identity(source: str, suite: str) -> str:
    return _digest(["checked-repair-v1", source, suite, testbox.probe_identity()])


def checked(board: "Board", claim: "Claim", grant: "Grant") -> tuple[str, str]:
    source, suite = validate(board, claim, grant)
    if grant.repair_digest != identity(source, suite):
        raise ValueError("The reviewed regression or runner changed.")
    return source, suite


def run(
    source: str, suite: str, changes: dict[str, str], current: Callable[[], None], *, red: bool
) -> None:
    report, assertion = testbox.run_probe({source: changes[source], PATH: suite}, current=current)
    current()
    expected = "failed" if red else "passed"
    if report != {"status": expected, "tests": 1} or assertion is not red:
        raise ValueError("The approved regression did not verify the required outcome.")


@dataclass(frozen=True)
class ProofRun:
    """One local probe between durable intent and the first repair reservation."""

    binding: str
    head: int
    group: str
    event: "Reproduction"
    reservation: "Claim"
    result: dict[str, object]
    source: str
    suite: str
    changes: dict[str, str]

    def finish(
        self, root: Path, store: Path, guard: Callable[[], None] | None = None
    ) -> dict[str, object]:
        from alveo.orchestration import balanced, chat_delivery
        from alveo.orchestration.chat_events import chat_history

        def verify(log: "ChatLog") -> "Board":
            if log.binding != self.binding or log._head != self.head + 1:
                raise ValueError("The journal changed during reproduction.")
            board = chat_delivery.replay(log)
            if board.reproductions.pop(self.event.token, None) != self.event:
                raise ValueError("Check the original reproduction claim.")
            current = balanced.recheck(log, store, board, self.group)
            if current.revisions[self.event.token].changes != self.changes:
                raise ValueError("The rejected revision changed.")
            board.reproductions[self.event.token] = self.event
            return board

        def current() -> None:
            with chat_history(root, store) as log:
                verify(log)

        try:
            current()
            run(self.source, self.suite, self.changes, current, red=True)
            with chat_history(root, store) as log:
                board = verify(log)
                if guard:
                    guard()
                receipt = self.event.model_copy(update={"state": "reproduced"})
                board.apply(receipt)
                board.apply(self.reservation)
                log.append_pair(
                    receipt.model_dump(mode="json"), self.reservation.model_dump(mode="json")
                )
        except (ValueError, OSError):
            with chat_history(root, store) as log:
                if (
                    log.binding == self.binding
                    and log._head == self.head + 1
                    and chat_delivery.replay(log).reproductions.get(self.event.token) == self.event
                ):
                    log.append(
                        self.event.model_copy(update={"state": "blocked"}).model_dump(mode="json")
                    )
            raise
        return {**self.result, "reproduction": "verified"}
