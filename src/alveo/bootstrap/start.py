"""One reviewed startup across independently guarded, resumable operations."""

import hashlib
import sqlite3
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import Field, model_validator

from alveo.bootstrap.chat_skill import skill_connection
from alveo.bootstrap.connect import _configuration
from alveo.bootstrap.discovery import _root_path
from alveo.bootstrap.project import _json_bytes, apply_plan, compile_plan, registration_status
from alveo.bootstrap.recommendations import Focus
from alveo.bootstrap.stack import advice
from alveo.bootstrap.start_documents import Draft, documents
from alveo.bootstrap.start_environment import (
    Profile,
    ToolInspectionError,
    default_store,
    environment,
    preparation,
)
from alveo.bootstrap.start_idea import Answers, Line, propose, suggest_focus
from alveo.bootstrap.start_team import select_team
from alveo.bootstrap.start_work import first_work
from alveo.config.models import ConfigModel, QualityConfig, SpecProviderId, StableId
from alveo.orchestration.chat_protocol import HostId, ProjectId, Roster, Status
from alveo.orchestration.chat_team import binding, with_starter
from alveo.orchestration.project_chats import (
    coordinate,
    incomplete_roster,
    roster_call,
    roster_waves,
)
from alveo.storage import owner_storage_location


class Host(ConfigModel):
    projectId: ProjectId
    coordinator: HostId


class StartRequest(ConfigModel):
    mode: Literal["balanced", "guided"] = "balanced"
    repair_limit: int = Field(default=1, ge=0, le=2, exclude_if=lambda value: value == 1)
    focus: Focus = "general"
    roles: list[StableId] | None = Field(default=None, min_length=1, max_length=32)
    size: int | None = Field(default=None, ge=1, le=33, strict=True)
    draft: Draft | None = None
    host: Host | None = None
    provider: SpecProviderId | None = None
    profile: Profile | Literal["auto"] | None = None
    idea: Line | None = None
    answers: Answers | None = None

    @model_validator(mode="after")
    def one_source(self) -> Self:
        if self.idea is not None and self.draft is not None:
            raise ValueError("Choose one idea or a prepared draft.")
        if self.answers is not None and self.idea is None:
            raise ValueError("Include the original idea with answers.")
        return self


def _intent(
    root: Path, store: Path, roster: Roster, existing: bool, capacity: int
) -> dict[str, Any]:
    members = {}
    if existing:
        board = coordinate(root, store, Status(action="status"))
        if board["pending"]:
            raise ValueError("Reconcile outstanding calls with team chat before startup.")
        if board["projectId"] and (
            board["projectId"] != roster.projectId or board["coordinator"] != roster.coordinator
        ):
            raise ValueError("Resume from the original project and coordinating chat.")
        assert isinstance(board["members"], dict)
        members = board["members"]
        if board["projectId"] and not members:
            raise ValueError("Review failed openings through team chat before starting again.")
        if members and set(members) != set(roster.roles):
            raise ValueError("Resume the original roster or extend it through team chat.")
    calls = [
        roster_call(roster, role, "{correlation-token}")
        for role in roster.roles
        if role not in members
    ]
    return {
        "state": "preview",
        "members": members,
        "coordinator": roster.coordinator,
        "projectId": roster.projectId,
        "calls": calls,
        "waves": roster_waves(calls, capacity),
    }


def _reserve(root: Path, store: Path, roster: Roster, intent: dict[str, Any]) -> dict[str, object]:
    live = coordinate(root, store, roster)
    if live["state"] == "unchanged" and intent["members"] == live.get("members"):
        return {"state": "unchanged", "members": intent["members"], "calls": []}
    calls = live["calls"]
    if (
        live.get("recovery")
        or not isinstance(calls, list)
        or not calls
        or len(calls) != len(intent["calls"])
        or live.get("waves") != intent["waves"]
    ):
        raise ValueError("Chat roster changed.")
    for call, template in zip(calls, intent["calls"], strict=True):
        token = call["token"]
        expected = {
            **template,
            "token": token,
            "args": {
                **template["args"],
                "prompt": template["args"]["prompt"].replace("{correlation-token}", token),
            },
        }
        if call != expected:
            raise ValueError("Chat greeting changed.")
    return coordinate(root, store, roster, str(live["digest"]))


def _follow_up(provider: str, docs: dict[str, Any], hosted: bool, *, chat: bool) -> str:
    if provider == "spec-kit":
        action = "review the next ready Spec Kit task"
    elif provider != "none":
        action = "review the next item in the existing backlog"
    elif any(item["path"] == "request.md" for item in docs["files"]):
        action = "review request.md and propose the first task"
    else:
        action = "review existing work and propose the first task"
    if not hosted and not chat:
        return f"Open this folder in Codex and ask ALVEO to {action}."
    prefix = "Verify the employee chats before assigning work. " if hosted else ""
    return prefix + action[0].upper() + action[1:] + "."


def _resume_chat(
    root: Path, journal: Path, feature: str | None, *, simple: bool, request: StartRequest
) -> dict[str, Any]:
    from alveo.orchestration.chat_delivery import replay
    from alveo.orchestration.chat_events import chat_history
    from alveo.orchestration.coordinator import _snapshot
    from alveo.orchestration.milestone import can_preview
    from alveo.providers.specs.speckit import read_speckit_context

    if not journal.exists():
        raise ValueError(
            "Already registered. Supply the original --store to resume. "
            "Use explicit startup only to review a remaining setup step."
        )
    missing_tasks = False
    try:
        with chat_history(root, journal) as log:
            board = replay(log)
            host = request.host
            if (
                host
                and board.project
                and (host.projectId != board.project or host.coordinator != board.coordinator)
            ):
                raise ValueError("Check the original chat.")
            if feature is None and log.project.provider == "spec-kit":
                context = read_speckit_context(root)
                missing_tasks = f"{context.feature}/tasks.md" in context.missing_artifacts
                if not missing_tasks:
                    feature = context.feature
            report = _snapshot(log, board, journal, feature, None)
            waves = report.get("sequence", {}).get("waves", [])
            offer_milestone = (
                feature is not None
                and report["decision"]["action"] == "assign"
                and bool(waves)
                and not report["in_progress"]
                and report["milestone"]["conditional_tasks"] >= len(waves[0])
                and can_preview(log, board, feature)
            )
    except (OSError, sqlite3.Error, KeyError, RecursionError, ValueError):
        raise ValueError("Check the original project, --store and selected feature.") from None
    decision = report["decision"]
    action = decision["detail"]
    route = decision["action"]
    if simple and not report["staff"] and report["next"]["action"] == "connect":
        action = (
            "No team is connected here. If you already have one, verify the original journal "
            "before connecting. Otherwise, review the proposed team before assigning work."
        )
    elif not report["staff"]:
        action = (
            "No recorded team here. Verify the original --store before connecting. "
            f"No startup choices were applied. {action}"
        )
    if (
        missing_tasks
        and route == "select"
        and not any(row["state"] == "patch" for row in report["delivery"])
    ):
        route = "prepare-tasks"
        action = "Finish tasks.md for the selected Spec Kit feature before assigning new work."
    elif offer_milestone:
        route = "preview-milestone"
        action = "Refresh employee availability and preview complete waves for one approval."
    elif decision.get("continuation") == "balanced":
        route = "coordinate"
    # Journal membership is a lookup hint. Only a fresh host roster check
    # can establish availability, and it never authorizes assignment.
    roles = sorted(board.members)
    roster_state = "refresh" if roles else "unbound"
    if board.pending:
        roster_state = "reconcile"
    elif incomplete_roster(board):
        roster_state = "incomplete"
        route = "review-roster"
        action = "Review the missing employee chats before proposing any new starts."
    elif roles and (
        (request.roles is not None and sorted(request.roles) != roles)
        or (request.size is not None and request.size != len(roles) + 1)
    ):
        roster_state = "mismatch"
        route = "review-roster"
        action = "The requested team differs. Review the existing roster before changing it."
    return {
        "state": "resume",
        "roster": {"state": roster_state, "roles": roles, "calls": []},
        "changed": False,
        "task_sent": False,
        "startup_applied": False,
        "status": report,
        "handoff": {
            "action": route,
            "approval_required": route == "review-roster" or decision["owner_required"],
            "feature": feature,
        },
        "first_work": {
            "state": "resume",
            "advisory": True,
            "source": f"{feature}/tasks.md" if feature else "existing",
            "next_group": waves[0] if waves else [],
            "decision": report["decision"]["action"],
            "owner_required": report["decision"]["owner_required"],
            "detail": report["decision"]["detail"],
        },
        "stack": advice(root),
        "next_action": action,
    }


def start(
    root: Path,
    store: Path | None,
    request: StartRequest,
    approval: str | None = None,
    *,
    chat: bool = False,
    feature: str | None = None,
) -> dict[str, Any]:
    root = _root_path(root)
    journal = store or default_store(root)
    existing = registration_status(root)["status"] == "registered"
    if "repair_limit" in request.model_fields_set and (
        existing or request.mode != "balanced" or request.size == 1
    ):
        raise ValueError("Set repair_limit only when registering a new Balanced team.")
    if feature is not None and not (chat and existing and feature):
        raise ValueError("Select a feature only when returning to a registered chat project.")
    if chat:
        if not request.idea:
            raise ValueError("Provide the original goal as the idea field on stdin.")
        if existing:
            if approval is not None:
                raise ValueError("Already registered. Resume without replaying startup approval.")
            return _resume_chat(
                root,
                journal,
                feature,
                simple=store is None and request.model_fields_set == {"idea"},
                request=request,
            )
    if request.size is not None and request.roles is not None:
        raise ValueError("Choose size or explicit roles.")
    manifest = _configuration(
        root, "solo" if request.size == 1 and not existing else None, None, request.provider
    )
    if not existing and request.mode == "balanced" and manifest.team.mode != "solo":
        quality = manifest.quality or QualityConfig()
        manifest = manifest.model_copy(
            update={
                "quality": quality.model_copy(update={"max_repair_attempts": request.repair_limit})
            }
        )
    plan = compile_plan(manifest, root)
    registration = plan.to_dict()
    registration.pop("team_preview", None)
    cap = manifest.quality.max_repair_attempts if manifest.quality else 1
    registration.update(
        runtime=manifest.runtime.default if manifest.runtime else None,
        automatic_repairs=min(request.repair_limit, cap) if request.mode == "balanced" else 0,
        max_repairs=cap,
    )
    stack = advice(root)
    notice = None
    profile: Profile | None
    recommend = chat and "profile" not in request.model_fields_set
    if request.profile == "auto" or recommend:
        candidate = stack["profile"]
        if stack["state"] == "detected" and candidate in ("unittest", "web", "react", "next"):
            profile = candidate
        else:
            profile = None
            reason = {
                "mixed": "Several components or tools detected. Review mixed checks per task.",
                "unknown": "No stack markers found. Continue setup without a test runner.",
                "incomplete": "Review incomplete or conflicting project metadata.",
            }.get(stack["state"], "Review the suggested checks and select a compatible profile.")
            notice = f"No automatic test environment matches this project. {reason}"
    else:
        profile = request.profile
    try:
        env = environment(root, journal, profile)
    except ToolInspectionError as exc:
        if not recommend:
            raise
        profile = None
        notice = f"{exc} This plan prepares no test tools."
        env = environment(root, journal, None)
    extra = None
    effective = manifest
    if request.host and not manifest.team.template:
        if not existing or not request.roles or not store or not env["identity"]:
            raise ValueError(
                "Select explicit roles and the existing private journal for chat setup."
            )
        extra = binding(root, journal, request.roles)
        effective = with_starter(manifest)
    focus = request.focus
    if "focus" not in request.model_fields_set:
        if request.idea:
            focus = suggest_focus(request.idea)
        if focus == "general" and stack["state"] == "detected":
            focus = stack["focus"]
    draft = request.draft
    proposal = None
    if request.idea:
        proposal = propose(request.idea, request.answers or Answers(), focus)
        draft = proposal.draft
    team = select_team(effective, focus, request.roles, request.size)
    capacity = team["parallel_employees"]
    assert isinstance(capacity, int)
    cmd = None
    roster: dict[str, Any] = {"state": "local", "calls": []}
    if request.host:
        if (
            not team["roles"]
            or plan.provider not in ("spec-kit", "none")
            or manifest.team.max_parallel_agents == 1
            or (manifest.dispatch_budget and manifest.dispatch_budget.model_dump(exclude_none=True))
        ):
            raise ValueError(
                "This project does not support employee chats. Omit host for local setup."
            )
        cmd = Roster.model_validate(
            {
                "action": "roster",
                **request.host.model_dump(),
                "roles": team["roles"],
                "focus": focus,
            }
        )
        roster = _intent(root, journal, cmd, existing and env["identity"] is not None, capacity)
    docs = documents(root, plan.provider, draft)
    skill = skill_connection(root, None)
    preview: dict[str, Any] = dict(
        mode=request.mode,
        registration=registration,
        documents=docs,
        skill=skill,
        environment=env,
        preparation=preparation(env, stack, notice),
        environment_notice=notice,
        stack=stack,
        next_action=_follow_up(plan.provider, docs, cmd is not None, chat=chat),
        team=team,
        binding=extra,
        roster=roster,
        task_sent=False,
    )
    work = None
    if proposal:
        preview["onboarding"] = proposal.handoff(plan.provider, plan.lifecycle, docs["files"])
        if not existing:
            work = first_work(root, plan.provider, docs, proposal, capacity)
            preview["first_work"] = work
    if chat:
        preview["chat_start"] = {"automatic_profile": recommend}
        preview["handoff"] = {
            "action": "review-setup",
            "approval_required": True,
            "chats": len(roster["calls"]),
        }
    digest = hashlib.sha256(_json_bytes([request.model_dump(mode="json"), preview])).hexdigest()
    if approval is None:
        return {**preview, "digest": digest, "state": "preview", "changed": False}
    if digest != approval:
        raise ValueError("Startup changed. Review a new plan before approval.")
    completed = []
    try:
        prepared = environment(root, journal, profile, str(env["digest"]))
        completed.append("environment")
        if advice(root) != stack:
            raise ValueError("Project markers changed during preparation.")
        if (
            work
            and proposal
            and plan.provider == "spec-kit"
            and work != first_work(root, plan.provider, docs, proposal, capacity)
        ):
            raise ValueError("The active feature changed during preparation.")
        registered = apply_plan(plan, str(registration["digest"]))
        completed.append("registration")
        saved = documents(root, plan.provider, draft, str(docs["digest"]))
        completed.append("documents")
        installed = skill_connection(root, str(skill["digest"]))
        completed.append("Skill")
        if (
            owner_storage_location(journal) != (journal, prepared["identity"])
            or registration_status(root).get("registration_sha256")
            != hashlib.sha256(plan.content).hexdigest()
        ):
            raise ValueError("Registration or journal changed.")
        if extra:
            binding(root, journal, request.roles, extra["digest"])
            completed.append("chat binding")
        if cmd:
            if advice(root) != stack:
                raise ValueError("Project markers changed before chat setup.")
            roster = _reserve(root, journal, cmd, roster)
    except (ValueError, OSError) as exc:
        raise ValueError(
            f"Startup interrupted. Confirmed steps: {', '.join(completed) or 'none'}. "
            f"Check files and chat status before a new preview. {exc}"
        ) from exc
    tools = env["tools"]
    assert isinstance(tools, dict)
    changed = bool(
        registered
        or saved["changed"]
        or installed["changed"]
        or env["operation"] == "create"
        or any(tools.get(key) for key in ("pull", "browser_pull", "download"))
        or (extra and extra["operation"] == "create")
        or roster["state"] == "reserved"
    )
    if work:
        work["decision"] = "verify-chats" if cmd else "review-work"
    if chat:
        preview["handoff"] = {
            "action": "verify-chats" if cmd else "review-work",
            "approval_required": cmd is None,
            "chats": len(roster["calls"]),
        }
    return {
        **preview,
        "state": "ready",
        "digest": digest,
        "changed": changed,
        "environment": prepared,
        "preparation": preparation(prepared, stack, notice),
        "skill": installed,
        "documents": saved,
        "roster": roster,
    }
