"""Small host observations and private records for the Codex chat bridge."""

from dataclasses import dataclass, field
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, TypeAdapter

from alveo.bootstrap.recommendations import Focus as Focus
from alveo.config.models import ConfigModel, StableId
from alveo.orchestration.advisor import Digest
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


class Assign(ConfigModel):
    coordinator: HostId
    action: Literal["assign"]
    mode: Literal["guided", "balanced"] = "guided"
    focus: Focus | None = None
    code: dict[str, Scope] | Literal["auto", "auto-group"] | None = None
    threads: list[Thread] = Field(min_length=1, max_length=32)
    feature: str | None = None
    request: str | None = None
    assigned: dict[str, StableId] = Field(default_factory=dict)


class Observe(ConfigModel):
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


class Status(ConfigModel):
    action: Literal["status"]


Command = Roster | Assign | Observe | Resolve | Status | Next | Integrate
COMMAND = TypeAdapter(Annotated[Command | Advance, Field(discriminator="action")])


class CodePin(ConfigModel):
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


class Grant(ConfigModel):
    """Authority for the exact initial code jobs in the enclosing claim."""

    mode: Literal["balanced"] = "balanced"
    group: Token
    reviewer: HostId
    max_repair_attempts: int = Field(ge=0, le=1)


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


class Activity(ConfigModel):
    kind: Literal["activity"] = "activity"
    thread: HostId
    turn: HostId


class Execution(ConfigModel):
    kind: Literal["execution"] = "execution"
    key: Digest
    tokens: list[Token]
    stage: Literal["test", "integrate"]
    state: Literal["checking", "passed", "failed", "blocked"]
    snapshot: Digest
    profile: Digest
    tests: int = Field(default=0, ge=0, le=999999)
    patch_sha256: Digest | None = None


@dataclass
class Attempt:
    job: Pending
    reply: str
    test: Execution | None = None
    review: Report | None = None
    replacement: str | None = None
    integration: Execution | None = None

    def next_step(self) -> str:
        if self.replacement:
            return "superseded"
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


Event = Claim | Report | Activity | Execution
EVENT = TypeAdapter(Annotated[Event, Field(discriminator="kind")])


@dataclass
class Board:
    grants: dict[str, Claim] = field(default_factory=dict)
    groups: dict[str, str] = field(default_factory=dict)
    repairs: dict[str, str] = field(default_factory=dict)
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

    def apply(self, event: Event) -> None:
        if isinstance(event, Execution):
            for token in event.tokens:
                if event.stage == "test":
                    self.attempts[token].test = event
                else:
                    self.attempts[token].integration = event
            return
        if isinstance(event, Claim):
            self.project, self.coordinator = event.project, event.coordinator
            self.members.update(event.members)
            self.last_turns.update(event.baselines)
            self.turns.update(event.baselines.items())
            for old, new in event.supersedes.items():
                self.attempts[old].replacement = new
                if old in self.groups:
                    self.stopped.add(self.groups[old])
            if event.grant:
                self.grants[event.grant.group] = event
            for item in event.pending:
                if event.grant:
                    self.groups[item.token] = event.grant.group
                elif item.code and item.code.previous in self.groups:
                    prior = item.code.previous
                    assert prior
                    self.groups[item.token] = self.groups[prior]
                    if item.code.stage == "repair":
                        # The reservation spends the allowance even if no reply arrives.
                        self.repairs[prior] = item.token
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
        job = self.pending[event.token]
        if event.state == "running":
            if event.turn:
                self.running[event.token] = event.turn
            self.pending[event.token] = job.model_copy(
                update={"state": "running", "thread": event.thread}
            )
            return
        self.running.pop(event.token, None)
        del self.pending[event.token]
        if event.token in self.groups and event.state not in (
            "proposed",
            "approve",
            "request_changes",
        ):
            self.stopped.add(self.groups[event.token])
        if event.turn and event.thread:
            self.turns.add((event.thread, event.turn))
            if job.before is None or self.last_turns.get(event.thread, job.before) == job.before:
                self.last_turns[event.thread] = event.turn
        if event.state == "ready" and event.thread:
            self.members[job.role] = event.thread
        if job.code and event.reply_sha256:
            if event.state == "proposed":
                self.attempts[job.token] = Attempt(job, event.reply_sha256)
                if job.code.previous:
                    self.attempts[job.code.previous].replacement = job.token
            elif job.code.previous and event.state in ("approve", "request_changes"):
                self.attempts[job.code.previous].review = event
        self.results.append({**job.model_dump(mode="json"), **event.model_dump(mode="json")})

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
                    "test": a.test.model_dump(mode="json") if a.test else None,
                    "integration": a.integration.model_dump(mode="json") if a.integration else None,
                }
                for token, a in self.attempts.items()
                if not a.replacement
            },
            "pending": [
                {**p.model_dump(mode="json"), "running_turn": self.running.get(p.token)}
                for p in self.pending.values()
            ],
            "results": self.results[-32:],
            "unmatched_turns": self.activity,
            "last_turns": self.last_turns,
            "accepted": False,
        }
