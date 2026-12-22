"""Small host observations and private records for the Codex chat bridge."""

from dataclasses import dataclass, field
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, TypeAdapter

from alveo.bootstrap.recommendations import Focus as Focus
from alveo.config.models import ConfigModel, StableId
from alveo.orchestration.advisor import Digest
from alveo.orchestration.review_gap import Gap, Scenario
from alveo.providers.runtimes import mutations as mutation_tests
from alveo.providers.runtimes.chat_code import Scope

HostId = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$")]
ProjectId = HostId | Annotated[str, StringConstraints(pattern=r"^local-[a-f0-9]{32}$")]
Token = Annotated[str, StringConstraints(pattern=r"^ALVEO-[a-f0-9]{24}$")]


class Thread(ConfigModel):
    id: HostId
    projectId: ProjectId
    hostId: Literal["local"]
    cwd: str
    turn: HostId
    status: Literal["active", "idle"]


class Roster(ConfigModel):
    action: Literal["roster"]
    focus: Focus | None = None
    projectId: ProjectId
    coordinator: HostId
    roles: list[StableId] = Field(min_length=1, max_length=32)
    threads: list[Thread] = Field(default_factory=list, max_length=32)
    attach: dict[StableId, Thread] = Field(default_factory=dict)


Example = Annotated[str, Field(min_length=1, max_length=512)]


class Assign(ConfigModel):
    use_known_checks: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    required_checks: list[Example] = Field(
        default_factory=list, max_length=4, exclude_if=lambda v: not v
    )
    repair_check: str | None = Field(
        default=None, min_length=1, max_length=512, exclude_if=lambda v: v is None
    )
    evidence_review: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    combined_checks: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    coverage_recovery: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    behavior_checks: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    review_from: str | None = Field(
        default=None, min_length=1, max_length=512, exclude_if=lambda value: value is None
    )
    review_recovery: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    overlap: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    parallel_review: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    group_author: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    coordinator_author: bool = Field(default=False, exclude_if=lambda value: not value)
    mutation_checks: bool = Field(default=False, exclude_if=lambda value: not value)
    repair_limit: int = Field(default=1, ge=0, le=2, exclude_if=lambda value: value == 1)
    coordinator: HostId
    action: Literal["assign"]
    mode: Literal["guided", "balanced"] = "guided"
    focus: Focus | None = None
    code: dict[str, Scope] | Literal["auto", "auto-group", "adaptive"] | None = None
    threads: list[Thread] = Field(min_length=1, max_length=32)
    feature: str | None = None
    request: str | None = None
    assigned: dict[str, StableId] = Field(default_factory=dict)


class Observe(ConfigModel):
    originalPrompt: str | None = Field(
        default=None, max_length=32768, exclude_if=lambda value: value is None
    )
    coordinator: HostId
    action: Literal["observe"]
    turnStatus: Literal["inProgress", "completed"]
    thread: Thread
    token: Token | None = None
    reply: str | None = Field(default=None, max_length=65536)


class Resolve(ConfigModel):
    coordinator: HostId
    action: Literal["resolve"]
    originalPrompt: str | None = Field(default=None, max_length=32768)
    thread: Thread | None = None
    turnStatus: Literal["interrupted", "failed", "completed"] | None = None
    token: Token
    outcome: Literal["not-sent", "cancelled", "failed"]


class Next(ConfigModel):
    action: Literal["next"]
    coordinator: HostId
    token: Token
    group: Token | None = None
    step: Literal["test", "review", "repair"] | None = None
    threads: list[Thread] = Field(default_factory=list, max_length=32)


class Integrate(ConfigModel):
    action: Literal["integrate"]
    coordinator: HostId
    group: Token | None = None
    tokens: list[Token] = Field(min_length=1, max_length=32)


class Advance(ConfigModel):
    action: Literal["advance"]
    coordinator: HostId
    group: Token
    cursor: Digest
    threads: list[Thread] = Field(default_factory=list, max_length=32)


class Regression(ConfigModel):
    action: Literal["regression"]
    coordinator: HostId
    group: Token
    token: Token
    patch_sha256: Digest
    path: str = Field(min_length=1, max_length=256)
    suite: str = Field(min_length=1, max_length=4096)


class Probe(ConfigModel):
    kind: Literal["probe"] = "probe"
    group: Token
    token: Token
    integration: Digest
    path: str
    packet: Digest
    state: Literal["checking", "passed", "failed", "blocked"]
    tests: int = Field(default=0, ge=0, le=999999)


class Rebind(ConfigModel):
    kind: Literal["rebind"] = "rebind"
    group: Token
    token: Token
    source: Digest
    handoff: Digest


class Revoke(ConfigModel):
    action: Literal["revoke"]
    coordinator: HostId
    group: Token
    cursor: Digest


class Reminder(ConfigModel):
    kind: Literal["reminder"] = "reminder"
    token: Token
    turn: HostId
    prompt_sha256: Digest


class Revoked(ConfigModel):
    kind: Literal["revoked"] = "revoked"
    group: Token


class Milestone(ConfigModel):
    action: Literal["milestone"]
    coordinator: HostId
    feature: str
    waves: Annotated[int, Field(ge=1, le=8, strict=True)] | Literal["auto"]
    threads: list[Thread] = Field(min_length=2, max_length=32)


class Reference(ConfigModel):
    turnStatus: Literal["completed"] = "completed"
    action: Literal["reference"]
    coordinator: HostId
    token: Token
    thread: Thread


class ReferenceEvent(ConfigModel):
    kind: Literal["reference"] = "reference"
    token: Token
    turn: HostId
    original: Digest
    expected: Digest
    prompt_sha256: Digest | None = None


class Status(ConfigModel):
    memory: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    action: Literal["status"]


Command = (
    Roster
    | Assign
    | Observe
    | Reference
    | Resolve
    | Status
    | Next
    | Integrate
    | Milestone
    | Revoke
    | Regression
)
COMMAND = TypeAdapter(Annotated[Command | Advance, Field(discriminator="action")])


class FailurePin(ConfigModel):
    head: str = Field(pattern=r"^[a-f0-9]{40}$")
    branch: str
    receipt: Digest


class RepairAssignment(Assign):
    """Internal only. Never accepted by the public chat command union."""

    failure: FailurePin


class CodePin(ConfigModel):
    decision_objective: Digest | None = Field(default=None, exclude_if=lambda value: value is None)
    failure: FailurePin | None = Field(default=None, exclude_if=lambda value: value is None)
    handoff: Digest | None = Field(default=None, exclude_if=lambda value: value is None)
    project_inputs: Digest | None = Field(default=None, exclude_if=lambda value: value is None)
    astro_inputs: Digest | None = Field(default=None, exclude_if=lambda value: value is None)
    toolchain: Digest | None = None
    focus: Focus | None = None
    practices: Digest | None = None
    scope: Scope
    author: StableId
    source: Digest
    stage: Literal["change", "repair", "review"]
    previous: Token | None = None


class Pending(ConfigModel):
    code: CodePin | None = None
    token: Token
    role: StableId
    thread: HostId | None = None
    before: HostId | None = None
    task: str | None = None
    feature: str | None = None
    parent: Digest | None = None
    prompt_sha256: Digest | None = None
    state: Literal["reserved", "running"] = "reserved"


class Itinerary(ConfigModel):
    digest: Digest
    waves: int = Field(ge=1, le=8)
    wave: int = Field(ge=1, le=8)


class DecisionPin(ConfigModel):
    task: str = Field(min_length=1, max_length=512)
    token: Token
    parent: Digest
    sha256: Digest


class Grant(ConfigModel):
    """Authority for the exact initial code jobs in the enclosing claim."""

    required_checks: list[Example] = Field(
        default_factory=list, max_length=4, exclude_if=lambda v: not v
    )
    required_digest: Digest | None = Field(default=None, exclude_if=lambda v: v is None)

    repair_check: str | None = Field(
        default=None, min_length=1, max_length=512, exclude_if=lambda v: v is None
    )
    evidence_review: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    repair_digest: Digest | None = Field(default=None, exclude_if=lambda v: v is None)
    bundle: Digest | None = Field(default=None, exclude_if=lambda value: value is None)
    reserve: Digest | None = Field(default=None, exclude_if=lambda value: value is None)
    behavior: Digest | None = Field(default=None, exclude_if=lambda value: value is None)

    group_author: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    decision: DecisionPin | None = Field(default=None, exclude_if=lambda value: value is None)

    samples: dict[StableId, int] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    itinerary: Itinerary | None = Field(default=None, exclude_if=lambda value: value is None)
    post_review_repair: bool = Field(default=False, exclude_if=lambda value: not value)
    mode: Literal["balanced"] = "balanced"
    group: Token
    reviewer: HostId
    review_recovery: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    overlap: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    reviewers: dict[str, HostId] = Field(default_factory=dict, exclude_if=lambda value: not value)
    coordinator_author: bool = Field(default=False, exclude_if=lambda value: not value)
    mutation_checks: bool = Field(default=False, exclude_if=lambda value: not value)
    mutation_profile: Digest | None = Field(default=None, exclude_if=lambda value: value is None)
    max_repair_attempts: int = Field(ge=0, le=2)


class Claim(ConfigModel):
    kind: Literal["claim"] = "claim"
    grant: Grant | None = None
    project: ProjectId
    coordinator: HostId
    members: dict[StableId, HostId]
    pending: list[Pending]
    baselines: dict[HostId, HostId] = Field(default_factory=dict)
    supersedes: dict[Token, Token] = Field(default_factory=dict)


class Report(ConfigModel):
    scenario: Scenario | None = Field(default=None, exclude_if=lambda value: value is None)
    advice: Scenario | None = Field(default=None, exclude_if=lambda value: value is None)
    gap: Gap | None = Field(default=None, exclude_if=lambda value: value is None)
    reassess: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    handoffs: list[Rebind] = Field(default_factory=list, exclude_if=lambda value: not value)
    kind: Literal["report"] = "report"
    token: Token
    thread: HostId | None = None
    turn: HostId | None = None
    state: Literal[
        "running",
        "ready",
        "review",
        "stale",
        "failed",
        "cancelled",
        "not-sent",
        "proposed",
        "approve",
        "request_changes",
    ]
    reply_sha256: Digest | None = None
    stop_reason: (
        Literal[
            "missing-decision",
            "out-of-scope",
            "cannot-complete",
            "disputed-finding",
            "incomplete-review",
            "critical-finding",
        ]
        | None
    ) = Field(default=None, exclude_if=lambda value: value is None)


class GroupReport(ConfigModel):
    kind: Literal["group-report"] = "group-report"
    reports: list[Report] = Field(min_length=2, max_length=3)


class Activity(ConfigModel):
    kind: Literal["activity"] = "activity"
    thread: HostId
    turn: HostId


class Reproduction(ConfigModel):
    kind: Literal["reproduction"] = "reproduction"
    token: Token
    state: Literal["checking", "reproduced", "blocked"]
    snapshot: Digest
    check: Digest


class Execution(ConfigModel):
    required_results: dict[Digest, Literal["passed", "failed"]] = Field(
        default_factory=dict, max_length=4, exclude_if=lambda v: not v
    )
    bundle: Digest | None = Field(default=None, exclude_if=lambda value: value is None)
    behavior: Digest | None = Field(default=None, exclude_if=lambda value: value is None)
    kind: Literal["execution"] = "execution"
    key: Digest
    tokens: list[Token]
    stage: Literal["test", "integrate"]
    state: Literal["checking", "passed", "failed", "blocked"]
    snapshot: Digest
    profile: Digest
    tests: int = Field(default=0, ge=0, le=999999)
    patch_sha256: Digest | None = None
    mutations: list[mutation_tests.MutationProbe] | None = Field(
        default=None, max_length=mutation_tests.LIMIT, exclude_if=lambda value: value is None
    )
    regression_tests: dict[Token, Annotated[int, Field(ge=1, le=999999)]] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )


@dataclass
class Attempt:
    job: Pending
    reply: str
    test: Execution | None = None
    review: Report | None = None
    replacement: str | None = None
    integration: Execution | None = None
    stopped: str | None = None
    late_failure: Execution | Probe | None = None
    coverage_stop: Report | None = None
    unresolved: Scenario | None = None

    def next_step(self) -> str:
        if self.replacement:
            return "superseded"
        if self.stopped:
            return "blocked"
        if self.late_failure:
            return "repair"
        if self.integration:
            return {"passed": "patch", "failed": "combined-failure"}.get(
                self.integration.state, self.integration.state
            )
        if not self.test:
            return "test"
        if self.test.state == "failed":
            return "repair"
        if self.test.state != "passed":
            return self.test.state
        if not self.review:
            return "review"
        return "integrate" if self.review.state == "approve" else "repair"


Event = (
    Claim
    | ReferenceEvent
    | GroupReport
    | Report
    | Activity
    | Execution
    | Reproduction
    | Revoked
    | Reminder
    | Probe
)
EVENT = TypeAdapter(Annotated[Event, Field(discriminator="kind")])


@dataclass
class Board:
    reproductions: dict[str, Reproduction] = field(default_factory=dict)
    reassessments: dict[str, str] = field(default_factory=dict)
    references: dict[str, ReferenceEvent] = field(default_factory=dict)
    checked: set[tuple[str, str, str, str]] = field(default_factory=set)
    probes: dict[str, Probe] = field(default_factory=dict)
    gates: dict[str, Probe] = field(default_factory=dict)
    grants: dict[str, Claim] = field(default_factory=dict)
    groups: dict[str, str] = field(default_factory=dict)
    repairs: dict[str, str] = field(default_factory=dict)
    reminded: set[tuple[str, str]] = field(default_factory=set)
    stopped: set[str] = field(default_factory=set)
    attempts: dict[str, Attempt] = field(default_factory=dict)
    project: str | None = None
    coordinator: str | None = None
    members: dict[str, str] = field(default_factory=dict)
    pending: dict[str, Pending] = field(default_factory=dict)
    results: list[dict[str, object]] = field(default_factory=list)
    last_turns: dict[str, str] = field(default_factory=dict)
    running: dict[str, str] = field(default_factory=dict)
    activity: dict[str, str] = field(default_factory=dict)
    turns: set[tuple[str, str]] = field(default_factory=set)

    def local_author(self, job: Pending) -> bool:
        """Only a scoped author reservation may target the coordinator host."""
        group = self.groups.get(job.token)
        claim = self.grants.get(group) if group else None
        return bool(
            claim
            and claim.grant
            and claim.grant.coordinator_author
            and not claim.grant.itinerary
            and len(claim.pending) == 1
            and job.code
            and job.code.stage in ("change", "repair")
            and job.thread == claim.coordinator == self.coordinator
            and job.thread != claim.grant.reviewer
            and job.role == job.code.author == claim.pending[0].role
            and job.token in self.repair_chain(claim.pending[0].token)
        )

    def review_role(self, job: Pending) -> str:
        claim = self.grants.get(self.groups.get(job.token, ""))
        grant = claim.grant if claim else None
        if grant and grant.reviewers:
            target = grant.reviewers.get(job.task or "")
            if target == self.members.get("qa") and target:
                return "qa"
            if target != grant.reviewer:
                raise ValueError("Check the original review recipient.")
        return "quality-reviewer"

    def may_reassess(
        self, review: Pending, gap: str | None = None, scenario: Scenario | None = None
    ) -> bool:
        claim = self.grants.get(self.groups.get(review.token, ""))
        pin = review.code
        if not (
            claim
            and claim.grant
            and claim.grant.review_recovery
            and (
                not claim.grant.evidence_review
                or (
                    claim.grant.reserve
                    and scenario
                    and scenario.kind == "zero-floor"
                    and pin
                    and scenario.path in pin.scope.editable
                )
            )
            and (not claim.grant.reserve or gap == "insufficient-coverage")
            and pin
            and pin.stage == "review"
            and pin.previous
            and review.token not in self.references
            and claim.grant.group not in self.stopped
        ):
            return False
        original = next((p for p in claim.pending if p.task == review.task), None)
        prior = self.attempts.get(pin.previous)
        return bool(
            original
            and prior
            and prior.next_step() == "review"
            and prior.test
            and prior.test.tests
            and prior.test.state == "passed"
            and review.role == self.review_role(prior.job)
            and self.members.get(review.role) == review.thread
            and review.thread != prior.job.thread
            and all(self.groups[t] != claim.grant.group for t in self.reassessments)
        )

    def repair_chain(self, token: str) -> list[str]:
        """Include reservations, even before the author replies."""
        chain = [token]
        while token in self.repairs:
            token = self.repairs[token]
            chain.append(token)
        return chain

    def repair_available(self, token: str) -> bool:
        claim = self.grants[self.groups[token]]
        assert claim.grant
        for job in claim.pending:
            chain = self.repair_chain(job.token)
            if chain[-1] == token:
                return len(chain) - 1 < claim.grant.max_repair_attempts
        return False

    def regressions(self, token: str) -> list[Probe]:
        """Every failed supplemental check follows the task to its latest proposal."""
        return [gate for key, gate in self.gates.items() if self.repair_chain(key)[-1] == token]

    def _reserve_repair(self, prior: str, item: Pending) -> None:
        attempt = self.attempts.get(prior)
        if (
            not attempt
            or item.token in self.groups
            or not self.repair_available(prior)
            or self.next_step(prior) != "repair"
            or item.thread != attempt.job.thread
            or item.role != attempt.job.role
            or item.parent != attempt.job.parent
            or item.task != attempt.job.task
            or item.feature != attempt.job.feature
            or not attempt.job.code
            or item.code
            != attempt.job.code.model_copy(update={"stage": "repair", "previous": prior})
        ):
            raise ValueError("Invalid Balanced repair reservation.")
        grant = self.grants[self.groups[prior]].grant
        if (
            grant
            and grant.repair_check
            and attempt.review
            and attempt.review.state == "request_changes"
        ):
            proof = self.reproductions.get(prior)
            if not proof or proof.state != "reproduced":
                raise ValueError("Missing reproduction before repair.")
        self.repairs[prior] = item.token

    def apply(self, event: Event | Rebind) -> None:
        if isinstance(event, Reproduction):
            attempt = self.attempts.get(event.token)
            claim = self.grants.get(self.groups.get(event.token, ""))
            started = self.reproductions.get(event.token)
            if (
                not attempt
                or not claim
                or not claim.grant
                or not claim.grant.repair_check
                or claim.grant.group in self.stopped
                or self.pending
                or not attempt.review
                or attempt.review.state != "request_changes"
                or attempt.next_step() != "repair"
                or not self.repair_available(event.token)
                or not attempt.test
                or attempt.test.state != "passed"
                or attempt.test.snapshot != event.snapshot
                or claim.grant.repair_digest != event.check
                or (
                    started is not None
                    if event.state == "checking"
                    else started != event.model_copy(update={"state": "checking"})
                )
            ):
                raise ValueError("Invalid defect reproduction receipt.")
            self.reproductions[event.token] = event
            if event.state == "blocked":
                self.stopped.add(claim.grant.group)
            return
        if isinstance(event, ReferenceEvent):
            job = self.pending.get(event.token)
            gap = self.references.get(event.token)
            if (
                not job
                or not job.thread
                or not job.code
                or job.code.stage != "review"
                or self.running.get(event.token, event.turn) != event.turn
                or (job.thread, event.turn) in self.turns
                or (gap is None) != (event.prompt_sha256 is None)
            ):
                raise ValueError("Check the review reference.")
            if gap is None:
                self.running[event.token] = event.turn
                self.pending[event.token] = job.model_copy(update={"state": "running"})
            elif gap.prompt_sha256 or gap != event.model_copy(update={"prompt_sha256": None}):
                raise ValueError("This correction has already been used.")
            else:
                self.turns.add((job.thread, event.turn))
                self.last_turns[job.thread] = event.turn
                self.running.pop(job.token)
                self.pending[event.token] = job.model_copy(
                    update={
                        "state": "reserved",
                        "before": event.turn,
                        "prompt_sha256": event.prompt_sha256,
                    }
                )
            self.references[event.token] = event
            return
        if isinstance(event, GroupReport):
            head = event.reports[0]
            claim = self.grants[self.groups[head.token]]
            if (
                not claim.grant
                or not claim.grant.group_author
                or head.token not in self.pending
                or len(event.reports) != len(claim.pending)
                or not head.turn
                or self.running.get(head.token, head.turn) != head.turn
                or (head.thread, head.turn) in self.turns
                or any(
                    r.token != j.token
                    or r.thread != j.thread
                    or r.turn != head.turn
                    or r.state != "proposed"
                    or not r.reply_sha256
                    or r.stop_reason
                    or r.handoffs
                    for r, j in zip(event.reports, claim.pending, strict=True)
                )
            ):
                raise ValueError("Check the grouped author receipt.")
            for j, r in zip(claim.pending, event.reports, strict=True):
                self.pending[j.token] = j
                self._apply_report(r)
            return
        if isinstance(event, Probe):
            self.probes[event.group] = event
            if event.state != "checking":
                self.checked.add((event.integration, event.token, event.path, event.packet))
            if event.state == "failed":
                target = self.attempts[event.token]
                bundle = target.integration
                if not bundle or bundle.key != event.integration:
                    raise ValueError("Missing regression integration.")
                for token in bundle.tokens:
                    self.attempts[token].integration = None
                self.gates[event.token] = event
                target.late_failure = event
            return
        if isinstance(event, Rebind):
            # Keep task identity and authorization. Discard only the evidence
            # derived from the previous read-only handoff.
            claim = self.grants[event.group]
            attempt = self.attempts[event.token]

            def bind(job: Pending) -> Pending:
                assert job.code
                code = job.code.model_copy(
                    update={"source": event.source, "handoff": event.handoff}
                )
                return job.model_copy(update={"code": code})

            pending = [
                bind(job) if self.repair_chain(job.token)[-1] == event.token else job
                for job in claim.pending
            ]
            self.grants[event.group] = claim.model_copy(update={"pending": pending})
            attempt.job = bind(attempt.job)
            attempt.test = attempt.review = None
            return
        if isinstance(event, Reminder):
            job = self.pending[event.token]
            assert job.thread and job.parent
            self.reminded.add((self.groups[job.token], job.parent))
            self.running.pop(job.token)
            self.turns.add((job.thread, event.turn))
            self.last_turns[job.thread] = event.turn
            self.pending[job.token] = job.model_copy(
                update={
                    "before": event.turn,
                    "state": "reserved",
                    "prompt_sha256": event.prompt_sha256,
                }
            )
            return
        if isinstance(event, Revoked):
            self.stopped.add(event.group)
            return
        if isinstance(event, Execution):
            for token in event.tokens:
                group = self.groups.get(token)
                grant = self.grants[group].grant if group else None
                expected = bool(
                    grant
                    and grant.mutation_checks
                    and event.stage == "test"
                    and event.state == "passed"
                )
                pin = grant.behavior if grant and event.state == "passed" else None
                bundle_pin = None
                if grant and pin:
                    bundle_pin = (
                        grant.reserve
                        if grant.reserve and token in self.reassessments
                        else grant.bundle
                    )
                if grant and grant.required_checks and event.state in ("passed", "failed"):
                    from alveo.orchestration.required_checks import checked as required

                    checks = required(self, self.grants[grant.group], grant)
                    if (
                        len(event.tokens) != 1
                        or set(event.required_results) != {c["sha256"] for c in checks}
                        or (event.state == "passed" and "failed" in event.required_results.values())
                    ):
                        raise ValueError("Check the required example receipts.")
                elif event.required_results:
                    raise ValueError("Unexpected required example evidence.")
                if event.bundle != bundle_pin:
                    raise ValueError("Check approved unittest bundle.")
                if event.behavior != pin or (pin and (not event.tests or len(event.tokens) != 1)):
                    raise ValueError("Check approved behavioral evidence.")
                if expected != (event.mutations is not None):
                    raise ValueError("Check approved mutation evidence.")
                if event.stage == "test":
                    self.attempts[token].test = event
                else:
                    attempt = self.attempts[token]
                    attempt.integration = event
                    group = self.groups.get(token)
                    grant = self.grants[group].grant if group else None
                    if (
                        grant
                        and grant.post_review_repair
                        and event.tokens == [token]
                        and event.state == "failed"
                        and event.tests
                        and attempt.review
                        and attempt.review.state == "approve"
                    ):
                        attempt.late_failure = event
            return
        if isinstance(event, Claim):
            grant = event.grant
            if grant:
                if grant.required_checks or grant.required_digest:
                    from alveo.orchestration.required_checks import checked as required

                    required(self, event, grant)
                if grant.repair_check or grant.repair_digest:
                    from alveo.orchestration.checked_repair import checked

                    checked(self, event, grant)
                if grant.overlap:
                    from alveo.orchestration.overlap import validate_pair

                    validate_pair(self, event, grant)
                if grant.bundle and not grant.behavior:
                    raise ValueError("Combined tests require a behavioral check.")
                if grant.reserve and not (
                    grant.bundle
                    and grant.reserve != grant.bundle
                    and grant.review_recovery
                    and grant.decision
                    and not grant.max_repair_attempts
                ):
                    raise ValueError("Check the original coverage recovery grant.")
                if grant.behavior:
                    from alveo.orchestration.behavior_evidence import target as behavior_target

                    behavior_target(self, event)
                if grant.decision:
                    from alveo.orchestration.review_context import validate as validate_decision

                    validate_decision(self, event, grant)
                if grant.reviewers or grant.review_recovery:
                    from alveo.orchestration.review_wave import validate

                    validate(self, event, grant)
                if grant.group_author:
                    head_job = event.pending[0]
                    if (
                        not 2 <= len(event.pending) <= 3
                        or not head_job.feature
                        or not head_job.thread
                        or grant.itinerary
                        or grant.coordinator_author
                        or grant.mutation_checks
                        or event.supersedes
                        or grant.reviewer == head_job.thread
                        or self.members.get(head_job.role) != head_job.thread
                        or len({j.task for j in event.pending}) != len(event.pending)
                        or len({j.token for j in event.pending}) != len(event.pending)
                        or any(
                            not j.code
                            or j.code.stage != "change"
                            or j.code.previous
                            or j.code.failure
                            or j.role != head_job.role
                            or j.thread != head_job.thread
                            or j.feature != head_job.feature
                            or j.before != head_job.before
                            or j.prompt_sha256 != head_job.prompt_sha256
                            for j in event.pending
                        )
                    ):
                        raise ValueError("Invalid grouped assignment.")
                if grant.mutation_checks != bool(grant.mutation_profile):
                    raise ValueError("Check the approved mutation profile.")
                if grant.coordinator_author or grant.mutation_checks:
                    if grant.itinerary or len(event.pending) != 1:
                        raise ValueError("Adaptive options require a single assignment.")
                    first = event.pending[0]
                    if (
                        not first.code
                        or first.code.stage != "change"
                        or first.code.failure
                        or first.code.previous
                        or first.thread == grant.reviewer
                        or grant.coordinator_author != (first.thread == event.coordinator)
                        or (grant.mutation_checks and first.code.scope.profile != "unittest")
                    ):
                        raise ValueError("Invalid adaptive assignment.")
            # A follow-up must refer to a real proposal. It cannot reset its allowance.
            for item in event.pending:
                if (
                    item.code
                    and item.code.stage != "change"
                    and (event.grant or item.code.previous not in self.attempts)
                ):
                    raise ValueError("Invalid proposal predecessor.")
            self.project, self.coordinator = event.project, event.coordinator
            self.members.update(event.members)
            self.last_turns.update(event.baselines)
            self.turns.update(event.baselines.items())
            for old, new in event.supersedes.items():
                self.attempts[old].replacement = new
                if old in self.groups:
                    self.stopped.add(self.groups[old])
            if event.grant:
                group = event.grant.group
                prior_claim = self.grants.get(group)
                if prior_claim:
                    previous = prior_claim.grant.itinerary if prior_claim.grant else None
                    if (
                        not prior_claim.grant
                        or not previous
                        or event.grant
                        != prior_claim.grant.model_copy(
                            update={
                                "itinerary": previous.model_copy(update={"wave": previous.wave + 1})
                            }
                        )
                        or previous.wave >= previous.waves
                    ):
                        raise ValueError("Invalid milestone sequence.")
                    self.grants[group] = event.model_copy(
                        update={"pending": prior_claim.pending + event.pending}
                    )
                else:
                    self.grants[group] = event
            for item in event.pending:
                if event.grant:
                    self.groups[item.token] = event.grant.group
                elif item.code and item.code.previous in self.groups:
                    prior = item.code.previous
                    assert prior
                    if item.code.stage == "review":
                        source = self.attempts[prior].job
                        if (
                            item.role != self.review_role(source)
                            or item.thread != self.members.get(item.role)
                            or item.thread == source.thread
                            or item.task != source.task
                        ):
                            raise ValueError("Invalid review recipient.")
                    if item.code.stage == "repair":
                        self._reserve_repair(prior, item)
                    self.groups[item.token] = self.groups[prior]
                if event.grant and event.grant.group_author and item != event.pending[0]:
                    continue
                self.pending[item.token] = item
                if item.thread and item.before:
                    self.last_turns[item.thread] = item.before
                    self.turns.add((item.thread, item.before))
            return
        if isinstance(event, Activity):
            self.turns.add((event.thread, event.turn))
            self.last_turns[event.thread] = event.turn
            self.activity[event.thread] = event.turn
            return
        if self.grouped(event.token) and event.state == "proposed":
            raise ValueError("A grouped author must return all results together.")
        self._apply_report(event)

    def grouped(self, token: str) -> bool:
        claim = self.grants.get(self.groups.get(token, ""))
        return bool(
            claim and claim.grant and claim.grant.group_author and token == claim.pending[0].token
        )

    def _apply_report(self, event: Report) -> None:
        job = self.pending[event.token]
        claim = self.grants.get(self.groups.get(job.token, ""))
        opted = bool(claim and claim.grant and claim.grant.evidence_review)
        if bool(event.scenario) != (opted and event.gap == "insufficient-coverage"):
            raise ValueError("Check coverage stop details.")
        if event.scenario or event.advice:
            case = event.scenario or event.advice
            if not (
                case
                and opted
                and job.code
                and job.code.stage == "review"
                and job.code.previous
                and case.path in job.code.scope.targets
                and event.thread == job.thread
                and event.turn
                and event.reply_sha256
                and (not event.advice or event.state == "approve" and not event.stop_reason)
            ):
                raise ValueError("Check the opted-in assessment and proposal.")
        if event.gap and (
            event.stop_reason != "incomplete-review"
            or event.state != "failed"
            or not job.code
            or job.code.stage != "review"
            or job.thread != event.thread
            or not event.reply_sha256
            or not event.turn
        ):
            raise ValueError("A review gap requires an explicit incomplete assessment.")
        if event.reassess:
            if not (
                event.state == "failed"
                and event.stop_reason == "incomplete-review"
                and event.thread == job.thread
                and event.turn
                and event.reply_sha256
                and job.code
                and job.code.previous
                and self.may_reassess(job, event.gap, event.scenario)
            ):
                raise ValueError("Invalid review recovery.")
            self.reassessments[job.code.previous] = event.turn
            grant = self.grants[self.groups[job.token]].grant
            if grant and grant.reserve:
                self.attempts[job.code.previous].test = None
        if event.state == "running":
            if event.turn:
                self.running[event.token] = event.turn
            self.pending[event.token] = job.model_copy(
                update={"state": "running", "thread": event.thread}
            )
            return
        self.running.pop(event.token, None)
        del self.pending[event.token]
        if (
            not event.reassess
            and event.token in self.groups
            and event.state
            not in (
                "proposed",
                "approve",
                "request_changes",
            )
        ):
            self.stopped.add(self.groups[event.token])
        if event.turn and event.thread:
            self.turns.add((event.thread, event.turn))
            if job.before is None or self.last_turns.get(event.thread, job.before) == job.before:
                self.last_turns[event.thread] = event.turn
        if event.state == "ready" and event.thread:
            self.members[job.role] = event.thread
        if job.code and event.reply_sha256:
            if job.code.stage == "review" and job.code.previous:
                prior = self.attempts[job.code.previous]
                prior.unresolved = event.scenario
                if event.scenario and event.reassess:
                    prior.coverage_stop = event
            if event.stop_reason and job.code.previous and not event.reassess:
                self.attempts[job.code.previous].stopped = event.stop_reason
            elif event.state == "proposed":
                self.attempts[job.token] = Attempt(job, event.reply_sha256)
                if job.code.previous:
                    self.attempts[job.code.previous].replacement = job.token
            elif job.code.previous and event.state in ("approve", "request_changes"):
                self.attempts[job.code.previous].review = event
                for binding in event.handoffs:
                    self.apply(binding)
        self.results.append({**job.model_dump(mode="json"), **self.receipt(job, event)})

    def ordinary_assignment(self, job: Pending) -> bool:
        """A new assignment cannot discard supplemental checks or a linked plan."""
        assert job.code
        group = self.groups.get(job.token)
        if not group:
            return False
        claim = self.grants[group]
        return (
            len(claim.pending) == 1
            and claim.grant is not None
            and not claim.grant.itinerary
            and not job.code.failure
            and not job.code.handoff
            and not self.regressions(job.token)
        )

    def receipt(self, job: Pending, event: Report) -> dict[str, object]:
        """Explain the next owner decision without changing the durable event."""
        data = event.model_dump(mode="json")
        if event.stop_reason == "incomplete-review":
            data["gap"] = event.gap or "unspecified"
        if event.reassess:
            data["recovery"] = (
                "Resume the approved group for one full reassessment by the same reviewer."
            )
        elif event.stop_reason == "incomplete-review" and job.code and job.code.previous:
            from alveo.providers.runtimes.code_contract import test_paths

            scope = job.code.scope
            advice = "Supply stronger approved test inputs."
            if scope.profile in ("unittest", "web"):
                advice = (
                    "Supply the missing evidence in the approved editable tests."
                    if test_paths(scope.targets, scope.profile)
                    else "Supply stronger read-only tests or request an editable test scope."
                )
            decision = (
                "Preview a new explicit Balanced assignment with updated inputs or test "
                "scope and get fresh owner approval."
                if self.ordinary_assignment(self.attempts[job.code.previous].job)
                else "Reconcile the assignment, linked tasks or regression checks with the owner."
            )
            data["recovery"] = (
                f"Review stopped. Check missing evidence or finding proof. {advice} "
                f"Keep existing tests. {decision} Do not retry this group."
            )
        return data

    def next_step(self, token: str) -> str:
        from alveo.orchestration.balanced import state

        group = self.groups.get(token)
        if group:
            status = state(self, self.grants[group])
            if status != "active":
                return status
        return self.attempts[token].next_step()

    def status(self) -> dict[str, object]:
        from alveo.orchestration.balanced import describe

        return {
            "projectId": self.project,
            "coordinator": self.coordinator,
            "members": self.members,
            "groups": {key: describe(self, claim) for key, claim in self.grants.items()},
            "code": {
                token: {
                    **({"group": self.groups[token]} if token in self.groups else {}),
                    "task": a.job.task,
                    "feature": a.job.feature,
                    "role": a.job.role,
                    "profile": a.job.code.scope.profile if a.job.code else None,
                    "next": self.next_step(token),
                    **({"scenario": a.unresolved.model_dump()} if a.unresolved else {}),
                    **(
                        {"advice": a.review.advice.model_dump()}
                        if a.review and a.review.advice
                        else {}
                    ),
                    "test": a.test.model_dump(mode="json") if a.test else None,
                    "integration": a.integration.model_dump(mode="json") if a.integration else None,
                }
                for token, a in self.attempts.items()
                if not a.replacement
            },
            "pending": [
                {
                    **p.model_dump(mode="json"),
                    "running_turn": self.running.get(p.token),
                    **(
                        {"reference_required": True}
                        if p.token in self.references and not self.references[p.token].prompt_sha256
                        else {}
                    ),
                }
                for p in self.pending.values()
            ],
            "results": self.results[-32:],
            "unmatched_turns": self.activity,
            "last_turns": self.last_turns,
            "accepted": False,
        }
