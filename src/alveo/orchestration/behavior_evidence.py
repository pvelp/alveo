"""Plan a narrowly scoped behavior check from original, read-only inputs."""

from dataclasses import dataclass
from pathlib import Path

from alveo.orchestration.chat_events import ChatLog
from alveo.orchestration.chat_protocol import Board, Claim, Pending
from alveo.orchestration.runs import _digest
from alveo.providers.runtimes.behavior import Example, derive
from alveo.providers.runtimes.code_contract import _Report

TEST_PATH = "test_alveo_requirement.py"


@dataclass(frozen=True)
class Plan:
    source: str
    example: Example
    digest: str
    reserve: Example | None = None

    def combine(self, digest: str, public: _Report, supplemental: _Report | None) -> _Report:
        """Check counts against a frozen plan after a successful public run."""
        if digest != self.digest or public.status != "passed" or public.tests != self.example.tests:
            raise ValueError("Check the original plan and the complete public suite.")
        if self.example.coverage == "covered":
            if supplemental is not None:
                raise ValueError("The plan did not include a supplemental test.")
            return public
        if supplemental is None or supplemental.tests != 1:
            raise ValueError("Expected exactly one supplemental test.")
        return _Report(status=supplemental.status, tests=public.tests + supplemental.tests)

    def preview(self) -> dict[str, object]:
        return {
            "source": self.source,
            "example": self.example.summary(),
            "coverage": self.example.coverage,
            "public_tests": self.example.tests,
            "supplemental_tests": int(self.example.coverage == "missing"),
            "sha256": self.digest,
        }


def target(board: Board, claim: Claim) -> Pending:
    from alveo.orchestration.review_context import review_target

    grant = claim.grant
    if not grant or grant.mutation_checks:
        raise ValueError("Select one independent Balanced proposal for behavioral checks.")
    job = review_target(board, claim, grant)
    pin = job.code
    if (
        not pin
        or pin.failure
        or pin.handoff
        or pin.stage != "change"
        or pin.scope.profile != "unittest"
        or pin.scope.create
        or len(pin.scope.editable) != 1
        or not pin.scope.context
        or job.thread == grant.reviewer
    ):
        raise ValueError("Use one existing Python source with read-only unittest checks.")
    return job


def preview(
    log: ChatLog, store: Path, board: Board, claim: Claim, *, recovery: bool = False
) -> Plan:
    from alveo.orchestration.chat_delivery import _source
    from alveo.orchestration.review_context import evidence

    job = target(board, claim)
    grant, pin = claim.grant, job.code
    assert grant and pin
    source = pin.scope.editable[0]
    objective, files = _source(log, store, job)
    if any(name.casefold() == TEST_PATH for name in files):
        raise ValueError("Behavioral test name conflicts with the selected inputs.")
    fact = evidence(log, store, board, claim)["text"] if grant.decision else None
    item = derive(objective.decode(), fact, files, source)
    suite = item.suite() if item.coverage == "missing" else None
    digest = _digest(
        [
            "behavior-v1",
            job.parent,
            pin.source,
            grant.reviewer,
            source,
            item.summary(),
            item.tests,
            suite,
        ]
    )
    reserve = (
        derive(
            objective.decode(), fact, files, source, reserve=True, distinct=grant.evidence_review
        )
        if recovery
        else None
    )
    plan = Plan(source, item, digest, reserve)
    if grant.bundle:
        from alveo.orchestration.evidence_suite import bundle

        # Validate the largest authorized snapshot before a worker can be reserved.
        bundle(plan, reserve).overlay(files)
    return plan


def checked(log: ChatLog, store: Path, board: Board, claim: Claim) -> Plan:
    from alveo.orchestration.evidence_suite import bundle

    grant = claim.grant
    plan = preview(log, store, board, claim, recovery=bool(grant and grant.reserve))
    if not grant or plan.digest != grant.behavior:
        raise ValueError("The approved behavioral check changed.")
    if grant.bundle and bundle(plan).digest != grant.bundle:
        raise ValueError("The approved unittest bundle changed.")
    if grant.reserve and bundle(plan, plan.reserve).digest != grant.reserve:
        raise ValueError("The approved reserve changed.")
    for token in board.repair_chain(claim.pending[0].token):
        attempt = board.attempts.get(token)
        if attempt:
            activated = bool(grant.reserve and token in board.reassessments)
            if activated and grant.evidence_review:
                from alveo.orchestration.chat_delivery import verify_stop

                verify_stop(log, store, attempt, plan.source)
            expected = plan.example.tests + int(plan.example.coverage == "missing") + int(activated)
            for event in (attempt.test, attempt.integration):
                if (
                    event
                    and event.state == "passed"
                    and (
                        event.tests != expected
                        or event.bundle != (grant.reserve if activated else grant.bundle)
                        or event.behavior != plan.digest
                        or event.tokens != [token]
                    )
                ):
                    raise ValueError("Check the recorded behavioral test results.")
    return plan
