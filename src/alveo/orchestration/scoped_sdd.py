"""Constrain an implementation handoff to an exact set of canonical Spec Kit tasks."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal, Self

from pydantic import Field, model_validator

from alveo.config.models import ConfigModel
from alveo.providers.specs.speckit import (
    _TASK_ROW,
    _parsed_tasks,
    _read_task_context,
    _task_line_offsets,
    read_speckit_capabilities,
)

if TYPE_CHECKING:
    from alveo.orchestration.scheduler import WorkPackage

_PHASE = re.compile(r" {0,3}##[ \t]+Phase[ \t]+([0-9]{1,6})(?=$|[ \t:.-])", re.I)


class ImplementationScope(ConfigModel):
    mode: Literal["task", "phase", "feature"]
    phase: Annotated[int, Field(ge=0, le=999999)] | None = None
    tasks: Annotated[tuple[str, ...], Field(min_length=1, max_length=256)]

    @model_validator(mode="after")
    def check_shape(self) -> Self:
        if (self.phase is not None) != (self.mode == "phase"):
            raise ValueError("Only a phase assignment requires a phase number.")
        if len(set(self.tasks)) != len(self.tasks) or self.mode == "task" and len(self.tasks) != 1:
            raise ValueError("Choose distinct canonical tasks in order.")
        return self


@dataclass(frozen=True)
class Selection:
    feature: str
    tasks_sha256: str
    selected: tuple[str, ...]
    pending: tuple[str, ...]


def select(root: Path, feature: str, anchor: str, scope: ImplementationScope | None) -> Selection:
    context, text = _read_task_context(root, feature)
    if context.feature != feature or context.missing_artifacts:
        raise ValueError("An explicit complete feature is required.")
    source = next(ref for ref in context.artifacts if ref.kind == "tasks")
    rows = tuple(_parsed_tasks(text))
    if len(rows) > 4096 or any(not row.summary for row in rows):
        raise ValueError("The canonical task list cannot be resolved.")
    pending = tuple(row.id for row in rows if not row.completed)
    selected: tuple[str, ...] = (anchor,)
    if scope and scope.mode == "feature":
        selected = pending
    if scope and scope.mode == "phase":
        members = set()
        found = active = False
        for _, line in _task_line_offsets(text, include_headings=True):
            if re.match(r" {0,3}#{1,2}(?:[ \t]|$)", line):
                match = _PHASE.match(line)
                active = match is not None and int(match[1]) == scope.phase
                if active and found:
                    raise ValueError("The assigned phase number is ambiguous.")
                found = found or active
            if active and (row := _TASK_ROW.fullmatch(line)):
                members.add(row["id"])
        selected = tuple(item for item in pending if item in members)
    if anchor not in pending or anchor not in selected or (scope and selected != scope.tasks):
        raise ValueError("The assignment differs from the open canonical scope.")
    return Selection(feature, source.sha256, selected, pending)


def scope_report(package: "WorkPackage", store: Path) -> dict[str, object]:
    """Report source-backed gaps. No host currently proves native scope enforcement."""
    from alveo.orchestration.packages import check_work_package

    frozen = package.frozen_inputs
    if frozen is None or frozen.request.workspace is None:
        raise ValueError("A frozen workspace package is required.")
    if check_work_package(package, store).status != "current":
        raise ValueError("The reviewed work package is stale.")
    root = Path(frozen.root)
    scope = frozen.request.workspace.implementation
    view = select(root, frozen.feature, frozen.task_id, scope)
    capabilities = read_speckit_capabilities(root)
    if check_work_package(package, store).status != "current" or view != select(
        root, frozen.feature, frozen.task_id, scope
    ):
        raise ValueError("The selected feature changed during inspection.")
    return {
        "schema_version": 1,
        "method": "scoped-executor",
        "dispatch_authorized": False,
        "package_sha256": package.digest,
        "run_id": package.run_id,
        "feature": view.feature,
        "tasks": list(view.selected),
        "mode": scope.mode if scope else "task",
        "provider_execution": capabilities.execution,
        "convergence": {
            "method": "project-gap-check",
            "status": "incomplete",
            "tasks_sha256": view.tasks_sha256,
            "open_tasks": list(view.pending),
            "unresolved": list(frozen.request.unresolved),
            "criteria": list(frozen.request.criteria),
            "requires_independent_review": True,
        },
    }


def feature_gap_report(root: Path, feature: str, revision: str, store: Path) -> dict[str, object]:
    """Compare one canonical backlog with current independent reviews at a fixed revision."""
    from pydantic import TypeAdapter

    from alveo.bootstrap.project import _lock_project
    from alveo.knowledge.provenance import ScopedRef
    from alveo.knowledge.queries import _requirements
    from alveo.quality.drift import DriftJournal, Revision
    from alveo.storage import LocalEventStore

    TypeAdapter(Revision).validate_python(revision)
    events = LocalEventStore(store, create=False)
    journal = DriftJournal(root, events)
    with _lock_project(journal.root):
        head = events.head_sequence(journal.scope)
        context, text = _read_task_context(journal.root, feature)
        if context.feature != feature or context.missing_artifacts:
            raise ValueError("An explicit complete feature is required.")
        spec = next(ref for ref in context.artifacts if ref.kind == "spec")
        tasks = next(ref for ref in context.artifacts if ref.kind == "tasks")
        canonical = ScopedRef(journal.scope, "internal", spec)
        raw = journal._reader.read_current(canonical)
        if raw is None:
            raise ValueError("The canonical spec is unavailable.")
        requirements = _requirements(raw.decode("utf-8-sig"), canonical, None)
        rows = tuple(_parsed_tasks(text))
        if len(requirements) > 256 or len(rows) > 4096 or any(not row.summary for row in rows):
            raise ValueError("The canonical feature exceeds the supported review scope.")
        links: dict[str, list[str]] = {item.id: [] for item in requirements}
        unlinked = []
        pending = []
        for row in rows:
            if not row.completed:
                pending.append(row.id)
            ids = set(re.findall(r"(?<![\w-])FR-[0-9]{3}-[0-9]{3}(?![\w-])", row.summary))
            if not ids.intersection(links):
                unlinked.append(row.id)
            for requirement in ids.intersection(links):
                links[requirement].append(row.id)
        if sum(map(len, links.values())) > 1024:
            raise ValueError("Too many task links for a bounded gap check.")
        complete = bool(links) and not pending and not unlinked
        report = []
        for requirement, linked in links.items():
            issues = journal._issues(requirement, revision)
            reviews = {
                issue.task_id: issue.review_id
                for issue in issues
                if issue.feature == feature and issue.task_id in linked and issue.eligible
            }
            missing = [task for task in linked if task not in reviews]
            blocked = any(
                not issue.eligible and issue.feature in (None, feature) for issue in issues
            )
            if not linked or missing or blocked:
                complete = False
            report.append(
                {
                    "id": requirement,
                    "tasks": linked,
                    "reviews": reviews,
                    "unverified": missing,
                    "blocked": blocked,
                }
            )
        if (
            _read_task_context(journal.root, feature) != (context, text)
            or events.head_sequence(journal.scope) != head
        ):
            raise ValueError("The feature or review journal changed during inspection.")
        return {
            "schema_version": 1,
            "method": "project-gap-check",
            "status": "covered" if complete else "incomplete",
            "feature": feature,
            "revision": revision,
            "spec_sha256": spec.sha256,
            "tasks_sha256": tasks.sha256,
            "open_tasks": pending,
            "unlinked_tasks": unlinked,
            "requirements": report,
        }
