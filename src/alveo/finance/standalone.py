"""Bind deterministic finance operations to a registered standalone owner scope."""

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated, Self

from pydantic import Field, StringConstraints, field_validator, model_validator

from alveo.bootstrap.project import registration_status
from alveo.config.models import ConfigModel
from alveo.domain.roles import AgentInstance
from alveo.orchestration.budget import BudgetDemand, BudgetLedger, BudgetLimits
from alveo.registry import load_builtin_catalog
from alveo.security.policy import Action
from alveo.storage import (
    JsonValue,
    LocalEventStore,
    ProjectScope,
    StorageLocation,
    owner_storage_location,
)

from .ledger import Currency, Ledger, LedgerError, _digest, reconcile_entries
from .policy import finance_operation_allowed
from .reports import monthly_entries


@dataclass(frozen=True, slots=True)
class StandaloneFinance:
    agent: AgentInstance
    ledger: Ledger
    store: LocalEventStore


@dataclass(frozen=True, slots=True)
class FinanceTarget:
    root: Path
    registration_digest: str
    location: StorageLocation
    agent: AgentInstance
    scope: ProjectScope

    def approval_digest(self, operation: str, request_digest: str) -> str:
        path, (device, inode) = self.location
        return _digest(
            [
                operation,
                request_digest,
                self.scope.project_id,
                self.registration_digest,
                str(path),
                device,
                inode,
            ]
        )

    def open(self, operation: str, *, create: bool = False) -> StandaloneFinance:
        if not finance_operation_allowed(Action(capability="finance", operation=operation)):
            raise LedgerError("The standalone finance profile does not permit this operation.")
        if registration_status(self.root).get("registration_sha256") != self.registration_digest:
            raise LedgerError("The standalone project registration changed.")
        store = LocalEventStore(self.location[0], create=create, expected_location=self.location)
        return StandaloneFinance(
            self.agent, Ledger(store, self.scope, actor_id=self.agent.id), store
        )


def finance_target(root: Path, directory: Path) -> FinanceTarget:
    """Resolve the standalone project and owner-private directory without opening SQLite."""
    project = registration_status(root)
    if (
        project.get("status") != "registered"
        or project.get("project_kind") != "standalone"
        or project.get("provider") != "none"
        or project.get("team_mode") != "solo"
        or project.get("lifecycle") != "direct"
    ):
        raise LedgerError("Finance requires a registered standalone solo project in direct mode.")

    identity = hashlib.sha256(
        json.dumps([project["root"], project["project_id"]], ensure_ascii=True).encode()
    ).hexdigest()
    (template,) = (
        item for item in load_builtin_catalog().teams if item.identity.id == "personal-finance-solo"
    )
    (member,) = template.members
    agent = AgentInstance.model_validate(
        {
            "schema_version": 1,
            "id": member.id,
            "scope": {"tenant": "local-finance", "project": project["project_id"]},
            "role": member.role,
            "runtime": None,
            "state": "active",
        }
    )
    return FinanceTarget(
        Path(str(project["root"])),
        str(project["registration_sha256"]),
        owner_storage_location(directory),
        agent,
        ProjectScope(tenant_id=agent.scope.tenant, project_id=identity),
    )


def open_finance(
    root: Path, directory: Path, *, operation: str, create: bool = False
) -> StandaloneFinance:
    """Open exactly one owner-local finance worker without selecting an agent runtime."""
    return finance_target(root, directory).open(operation, create=create)


class ReportSelection(ConfigModel):
    period: Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}$")]
    currency: Currency

    @field_validator("period")
    @classmethod
    def check_calendar_month(cls, value: str) -> str:
        date.fromisoformat(value + "-01")
        return value


class FinancePlanRequest(ConfigModel):
    reports: Annotated[
        tuple[ReportSelection, ...], Field(min_length=1, max_length=12, strict=False)
    ]
    reconcile: bool = True
    max_steps: Annotated[int, Field(ge=1, le=13)]
    max_ledger_events: Annotated[int, Field(ge=1, le=10_000)]

    @model_validator(mode="after")
    def distinct_reports(self) -> Self:
        if len(set(self.reports)) != len(self.reports):
            raise ValueError("A finance plan requires distinct report selections.")
        return self


@dataclass(frozen=True, slots=True)
class FinancePlan:
    target: FinanceTarget
    request: FinancePlanRequest
    ledger_sequence: int
    steps: int
    digest: str

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "status": "preview",
            "workflow": "plan-execute",
            "scope": {
                "project": self.target.agent.scope.project,
                "ledger_directory": str(self.target.location[0]),
            },
            "request": self.request.model_dump(mode="json"),
            "ledger_sequence": self.ledger_sequence,
            "budget": {
                "agents": 1,
                "steps": self.steps,
                "max_steps": self.request.max_steps,
                "max_ledger_events": self.request.max_ledger_events,
                "tokens": 0,
                "cost_micros": 0,
            },
            "digest": self.digest,
        }


def prepare_finance_plan(target: FinanceTarget, request: FinancePlanRequest) -> FinancePlan:
    """Preview a bounded report batch without revealing ledger contents or running it."""
    request = FinancePlanRequest.model_validate(request.model_dump(mode="python"))
    finance = target.open("plan-execute")
    sequence = finance.store.head_sequence(target.scope)
    steps = len(request.reports) + int(request.reconcile)
    BudgetLedger(
        schema_version=1,
        limits=BudgetLimits(
            max_total_agents=1,
            max_concurrent_agents=1,
            max_steps=request.max_steps,
            max_tokens=0,
            max_cost_micros=0,
        ),
    ).reserve(
        BudgetDemand(
            reservation_id="finance-report-plan",
            agent_id=finance.agent.id,
            steps=steps,
            token_bound=0,
            cost_micros_bound=0,
        ),
        now=datetime.now(UTC),
    )
    digest = target.approval_digest(
        "plan-execute", _digest([sequence, request.model_dump(mode="json")])
    )
    return FinancePlan(target, request, sequence, steps, digest)


def execute_finance_plan(plan: FinancePlan, approval: str) -> dict[str, JsonValue]:
    """Run the exact approved plan against one bounded, read-only snapshot."""
    reviewed = prepare_finance_plan(plan.target, plan.request)
    if approval != reviewed.digest or plan.digest != reviewed.digest:
        raise LedgerError("Approval does not match the current finance plan. Review a new preview.")
    finance = reviewed.target.open("plan-execute")
    entries = finance.ledger.bounded_entries(
        reviewed.ledger_sequence, reviewed.request.max_ledger_events
    )
    reports: list[JsonValue] = [
        monthly_entries(entries, report.period, report.currency).to_dict()
        for report in reviewed.request.reports
    ]
    balances: list[JsonValue] = []
    if reviewed.request.reconcile:
        balances.extend(asdict(entry) for entry in reconcile_entries(entries))
    if finance.store.head_sequence(reviewed.target.scope) != reviewed.ledger_sequence:
        raise LedgerError("The ledger changed during reporting. Review a new finance plan.")
    return {
        "status": "completed",
        "mode": "solo",
        "workflow": "plan-execute",
        "agents": [finance.agent.model_dump(mode="json")],
        "ledger_sequence": reviewed.ledger_sequence,
        "reports": reports,
        "balances": balances if reviewed.request.reconcile else None,
    }
