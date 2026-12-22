"""Owner-approved project examples, scoped to a single Balanced assignment."""

import ast
from collections.abc import Callable
from typing import Literal

from alveo.orchestration import checked_repair
from alveo.orchestration.chat_events import ChatLog
from alveo.orchestration.chat_protocol import Board, Claim, Grant
from alveo.orchestration.runs import _digest
from alveo.providers.runtimes import testbox

type Results = dict[str, Literal["passed", "failed"]]
LIMIT = 4


def known(log: ChatLog, board: Board, source: str) -> list[str]:
    """Project only. Applied receipts are separate from proposal events."""
    from alveo.orchestration.chat_accept import application_state

    found: dict[str, str] = {}
    for group, claim in board.grants.items():
        grant = claim.grant
        if not grant or not (grant.required_checks or grant.repair_check) or group in board.stopped:
            continue
        job = claim.pending[0]
        if not job.code or job.code.scope.editable != [source]:
            continue
        original = board.attempts.get(job.token)
        if not original or not original.test or not original.replacement:
            continue
        fixed = board.attempts.get(original.replacement)
        if (
            not fixed
            or fixed.replacement
            or fixed.stopped
            or not fixed.test
            or fixed.test.state != "passed"
            or not fixed.review
            or fixed.review.state != "approve"
            or fixed.review.thread != grant.reviewer
            or not fixed.integration
            or fixed.integration.state != "passed"
            or fixed.integration.tokens != [fixed.job.token]
            or not fixed.integration.patch_sha256
            or application_state(log, fixed.integration) != "applied"
        ):
            continue
        if grant.repair_check:
            proof = board.reproductions.get(job.token)
            if proof and proof.state == "reproduced" and proof.check == grant.repair_digest:
                found[proof.check] = grant.repair_check
        for expression in grant.required_checks:
            key = checked_repair.identity(source, checked_repair.render(source, expression))
            if (
                (
                    original.test.required_results.get(key) == "failed"
                    or (
                        original.integration
                        and original.integration.required_results.get(key) == "failed"
                    )
                )
                and fixed.test.required_results.get(key) == "passed"
                and fixed.integration.required_results.get(key) == "passed"
            ):
                found[key] = expression
    return list(found.values())


def suites(board: Board, claim: Claim, grant: Grant) -> list[dict[str, str]]:
    if grant.repair_check or grant.repair_digest or not 1 <= len(grant.required_checks) <= LIMIT:
        raise ValueError("Choose one to four required examples without a conditional example.")
    checks = []
    calls = set()
    for example in grant.required_checks:
        source, suite = checked_repair.validate(board, claim, grant, expression=example)
        parsed = ast.parse(example, mode="eval").body
        assert isinstance(parsed, ast.Compare)  # Validated by the literal renderer.
        call = parsed.left
        assert isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
        arguments = (call.func.id, repr(tuple(ast.literal_eval(x) for x in call.args)))
        if arguments in calls:
            raise ValueError("Choose one expected result per distinct call.")
        calls.add(arguments)
        checks.append(
            dict(
                source=source,
                suite=suite,
                path=checked_repair.PATH,
                sha256=checked_repair.identity(source, suite),
            )
        )
    return checks


def bind(
    log: ChatLog, board: Board, claim: Claim, grant: Grant, examples: list[str], reuse: bool
) -> Grant:
    requested = list(examples)
    if reuse:
        job = claim.pending[0]
        if not job.code or len(job.code.scope.editable) != 1:
            raise ValueError("Select one source for project examples.")
        source = job.code.scope.editable[0]
        requested.extend(known(log, board, source))
        requested = list(dict.fromkeys(requested))
    candidate = grant.model_copy(update={"required_checks": requested})
    digest = _digest(suites(board, claim, candidate))
    return candidate.model_copy(
        update={
            "required_digest": digest,
            "group": "ALVEO-" + _digest([grant.group, "required-v1", digest])[:24],
        }
    )


def checked(board: Board, claim: Claim, grant: Grant) -> list[dict[str, str]]:
    checks = suites(board, claim, grant)
    if _digest(checks) != grant.required_digest:
        raise ValueError("The approved examples or runner changed.")
    return checks


def run(
    checks: list[dict[str, str]], changes: dict[str, str], current: Callable[[], None]
) -> Results:
    receipts: Results = {}
    for check in checks:
        source = check["source"]
        current()
        report, assertion = testbox.run_probe(
            {source: changes[source], check["path"]: check["suite"]}, current=current
        )
        current()
        if report == {"status": "passed", "tests": 1} and assertion is False:
            receipts[check["sha256"]] = "passed"
        elif report == {"status": "failed", "tests": 1} and assertion is True:
            receipts[check["sha256"]] = "failed"
        else:
            raise ValueError("Inconclusive required example.")
    return receipts
