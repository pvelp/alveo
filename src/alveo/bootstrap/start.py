"""One reviewed startup across independently guarded, resumable operations."""

import hashlib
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
from alveo.bootstrap.start_environment import Profile, default_store, environment
from alveo.bootstrap.start_idea import Answers, Line, propose, suggest_focus
from alveo.bootstrap.start_team import select_team
from alveo.config.models import ConfigModel, QualityConfig, SpecProviderId, StableId
from alveo.orchestration.chat_protocol import HostId, ProjectId, Roster, Status
from alveo.orchestration.chat_team import binding, with_starter
from alveo.orchestration.project_chats import coordinate, roster_call
from alveo.storage import owner_storage_location


class Host(ConfigModel):
    projectId: ProjectId
    coordinator: HostId


class StartRequest(ConfigModel):
    mode: Literal["balanced", "guided"] = "balanced"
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


def _intent(root: Path, store: Path, roster: Roster, existing: bool) -> dict[str, Any]:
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
    }


def _reserve(root: Path, store: Path, roster: Roster, intent: dict[str, Any]) -> dict[str, object]:
    live = coordinate(root, store, roster)
    if live["state"] == "unchanged" and intent["members"] == live.get("members"):
        return {"state": "unchanged", "members": intent["members"], "calls": []}
    calls = live["calls"]
    if not isinstance(calls, list) or not calls or len(calls) != len(intent["calls"]):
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


def _follow_up(provider: str, docs: dict[str, Any], hosted: bool) -> str:
    if hosted:
        prefix = "Verify the employee chats before assigning work. "
    else:
        prefix = "Open this folder in Codex and ask ALVEO to "
    if provider == "spec-kit":
        action = "review the next ready Spec Kit task"
    elif provider != "none":
        action = "review the next item in the existing backlog"
    elif any(item["path"] == "request.md" for item in docs["files"]):
        action = "review request.md and propose the first task"
    else:
        action = "review existing work and propose the first task"
    return prefix + (action[0].upper() + action[1:] if hosted else action) + "."


def start(
    root: Path, store: Path | None, request: StartRequest, approval: str | None = None
) -> dict[str, Any]:
    root = _root_path(root)
    journal = store or default_store(root)
    existing = registration_status(root)["status"] == "registered"
    if request.size is not None and request.roles is not None:
        raise ValueError("Choose size or explicit roles.")
    manifest = _configuration(
        root, "solo" if request.size == 1 and not existing else None, None, request.provider
    )
    if not existing and request.mode == "balanced" and manifest.team.mode != "solo":
        quality = manifest.quality or QualityConfig()
        manifest = manifest.model_copy(
            update={"quality": quality.model_copy(update={"max_repair_attempts": 1})}
        )
    plan = compile_plan(manifest, root)
    registration = plan.to_dict()
    registration.pop("team_preview", None)
    registration.update(
        runtime=manifest.runtime.default if manifest.runtime else None,
        automatic_repairs=(
            min(1, manifest.quality.max_repair_attempts if manifest.quality else 1)
            if request.mode == "balanced"
            else 0
        ),
        max_repairs=manifest.quality.max_repair_attempts if manifest.quality else 1,
    )
    stack = advice(root)
    notice = None
    profile: Profile | None
    if request.profile == "auto":
        candidate = stack["profile"]
        if stack["state"] == "detected" and candidate in ("unittest", "web", "react", "next"):
            profile = candidate
        else:
            profile = None
            notice = (
                "No automatic test environment matches this project. "
                "Continue without tools and review the checks separately."
            )
    else:
        profile = request.profile
    env = environment(root, journal, profile)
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
        roster = _intent(root, journal, cmd, existing and env["identity"] is not None)
    docs = documents(root, plan.provider, draft)
    skill = skill_connection(root, None)
    preview: dict[str, Any] = dict(
        mode=request.mode,
        registration=registration,
        documents=docs,
        skill=skill,
        environment=env,
        environment_notice=notice,
        stack=stack,
        next_action=_follow_up(plan.provider, docs, cmd is not None),
        team=team,
        binding=extra,
        roster=roster,
        task_sent=False,
    )
    if proposal:
        preview["onboarding"] = proposal.handoff(plan.provider, plan.lifecycle, docs["files"])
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
    return {
        **preview,
        "state": "ready",
        "digest": digest,
        "changed": changed,
        "environment": prepared,
        "skill": installed,
        "documents": saved,
        "roster": roster,
    }
