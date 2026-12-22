"""Plan bounded batches from a canonical feature and verified roster."""

import hashlib
import json
import re
from typing import Any

from alveo.orchestration import balanced, chat_strategy
from alveo.orchestration import chat_delivery as delivery
from alveo.orchestration.batch_selection import _REFERENCE, _policy, dependency_groups, references
from alveo.orchestration.chat_events import ChatLog
from alveo.orchestration.chat_planning import _new_files, check_objective
from alveo.orchestration.chat_protocol import (
    Assign,
    Board,
    Claim,
    CodePin,
    Itinerary,
    Milestone,
    Pending,
    Reminder,
    Report,
    Thread,
)
from alveo.orchestration.chat_routing import Assignment, _match
from alveo.orchestration.coordinator_waves import forecast
from alveo.orchestration.project_chats import _assign, _check_idle_turns, _check_snapshots, _token
from alveo.orchestration.runs import _digest, plan_run
from alveo.providers.runtimes import chat_code, code_contract
from alveo.providers.runtimes._packet_store import publish_packet
from alveo.providers.specs.speckit import _read_task_context
from alveo.security.secrets import validate_task_text

# In a multi-wave grant, ambiguous human gates must stop even when the
# normal ready-task parser can extract an earlier, valid task reference.
_CHECKPOINT = re.compile(
    r"\b(?:approv\w*|permission\w*|acceptance|sign\w*[- ]?off|consent|confirm\w*"
    r"|authori[sz]\w*|pending|await\w*|wait\w*|clearance|subject\s+to|conditional\w*"
    r"|if|unless|until|once|when|provided|only|not|never"
    r"|если|когда|пока|только|при\s+условии|ожида\w*|дожд\w*|допуск\w*|запрещ\w*"
    r"|owner\w*|manual(?:ly)?|human|reviewed\s+by|владель\w*|вручную|ручн\w*"
    r"|(?:client|user)\s+(?:review|decision|check)"
    r"|соглас\w*|утвер\w*|одобр\w*|при[её]мк\w*|подтвер\w*|разрешен\w*)\b",
    re.I,
)
_ID = r"(?:`T[0-9]+`|T[0-9]+\b)"
_PREREQUISITE = re.compile(
    r"\b(?:after|depends? on|requires?|dependencies|после|зависит от)\b(?:\s*[:=])?\s*"
    rf"{_ID}(?:\s*(?:,(?:\s*(?:and|и)\b)?|\b(?:and|и)\b|[+&])\s*{_ID})*",
    re.I,
)
_ACTION = re.compile(
    r"(?:implement|add|create|build|write|develop|extend|test|integrate|use|make"
    r"|реализовать|реализуй|добавить|добавь|создать|создай|написать|напиши"
    r"|начать|начни|разработать|расширить|сделать|сделай|использовать|проверить)\b",
    re.I,
)


def _check_prerequisite(summary: str) -> None:
    """Only an explicit list before or after a direct instruction can share modules."""
    if _CHECKPOINT.search(summary):
        raise ValueError("Resolve conditional work separately before planning a milestone.")
    if not _REFERENCE.search(summary):
        return
    clause = _PREREQUISITE.search(summary)
    if clause and clause.start() == 0:
        instruction = summary[clause.end() :].lstrip(" \t,:–—-")
    elif clause and summary[clause.end() :].strip() in ("", "."):
        instruction = summary[: clause.start()]
    else:
        raise ValueError("Specify dependencies as an explicit task list.")
    if not _ACTION.match(instruction) or _REFERENCE.search(instruction):
        raise ValueError("Separate ambiguous prerequisites from the milestone assignment.")


def _idle(log: ChatLog, board: Board, threads: list[Thread]) -> None:
    _check_snapshots(log, board, threads)
    _check_idle_turns(board, threads)
    if board.pending or any(t.status != "idle" for t in threads):
        raise ValueError("Wait for idle employees and reconcile outstanding work.")


def _modules(paths: list[str]) -> list[str]:
    return [
        path
        for path in paths
        if not re.fullmatch(r"(?:tests/)?test\w*\.py", path)
        and not re.search(r"\.test\.[cm]?[jt]s$", path)
    ]


def _plan(
    log: ChatLog, board: Board, feature: str, count: int, group: str | None = None
) -> dict[str, Any]:
    root, store = log.project.root, log.location[0]
    policy = _policy(root, chat_store=store)
    authors = tuple(role for role in board.members if role != delivery.REVIEWER)
    limit = min(policy.parallel - 1, len(authors))
    if (
        delivery.REVIEWER not in board.members
        or limit < 1
        or not board.members.keys() <= set(policy.roles)
        or policy.registration != log.project.registration_digest
        or (policy.budget and policy.budget.model_dump(exclude_none=True))
    ):
        raise ValueError("Select a registered team with an independent reviewer and capacity.")
    validate_task_text(feature)
    context, text = _read_task_context(root, feature)
    if context.feature != feature:
        raise ValueError("Select the canonical feature path.")
    groups, _ = dependency_groups(text)
    rows = {k: v for group in groups for k, v in group.items()}
    names = forecast(text, set(), limit)["waves"][:count]
    if len(names) != count or sum(map(len, names)) > 32:
        raise ValueError("Select fewer waves or resolve the first blocked dependency.")
    seen: set[str] = set()
    modules: dict[str, list[str]] = {}
    scopes = []
    waves = []
    for wave in names:
        jobs = []
        assigned = _match({k: rows[k].summary for k in wave}, authors)
        for task in wave:
            row = rows[task]
            validate_task_text(row.summary)
            _check_prerequisite(row.summary)
            plan = plan_run(root, feature, task, store)
            if (
                plan.artifacts != context.artifacts
                or plan.project != log.project
                or log.cancelled(plan.digest)
                or any(
                    a.job.parent == plan.digest and (not group or board.groups.get(t) != group)
                    for t, a in board.attempts.items()
                )
                or any(
                    result["state"] == "review" and result["parent"] == plan.digest
                    for result in board.results
                )
                or references(row) - seen
            ):
                raise ValueError("The task changed or has an existing attempt.")
            scope = _new_files(row.summary)
            check_objective(row.summary, scope)
            chat_code.snapshot(root, scope)
            if not group and delivery.superseded(
                log,
                store,
                board,
                Assignment(assigned[task], task, row.summary, plan.digest),
                feature,
                scope,
            ):
                raise ValueError("Reconcile stale assignments before a milestone.")
            inputs = sorted({path for dep in references(row) for path in modules[dep]})
            modules[task] = inputs + _modules(scope.create)
            scope.model_copy(update={"context": inputs}).check_paths()
            scopes.append(scope)
            jobs.append(
                {
                    "task": task,
                    "role": assigned[task],
                    "objective": row.summary,
                    "parent": plan.digest,
                    "code": scope.model_dump(mode="json"),
                    "depends_on": sorted(references(row)),
                    "handoff": inputs,
                }
            )
        seen.update(wave)
        waves.append(jobs)
    chat_code.disjoint(scopes)
    if len({s.profile for s in scopes}) != 1:
        raise ValueError("Use one test profile per milestone.")
    if len(scopes) > 1:
        code_contract._scope(
            tuple(path for scope in scopes for path in scope.create), profile=scopes[0].profile
        )
    return {
        "feature": feature,
        "waves": waves,
        "introductions": {
            role: chat_strategy.introduction(board, role, before_group=group)
            for role in sorted(
                {job["role"] for wave_jobs in waves for job in wave_jobs} | {delivery.REVIEWER}
            )
        },
        "reviewer": delivery.REVIEWER,
        "profile": delivery._profile(scopes[0].profile),
        "reminders_per_task": 1,
        "next_decision": "review combined patch before applying",
    }


def can_preview(log: ChatLog, board: Board, feature: str) -> bool:
    """Validate the first wave before suggesting a host availability check."""
    try:
        _plan(log, board, feature, 1)
    except ValueError:
        return False
    return True


def _pin(board: Board, data: dict[str, Any]) -> str:
    return _digest(["milestone-v1", board.project, board.coordinator, board.members, data])


def milestone(log: ChatLog, board: Board, cmd: Milestone, approval: str | None) -> dict[str, Any]:
    _idle(log, board, cmd.threads)
    selection = {}
    if cmd.waves == "auto":
        # Grow a contiguous prefix. Never skip a failed wave or drop a peer
        # from a wave. The owner sees and approves the exact resulting scope.
        original, text = _read_task_context(log.project.root, cmd.feature)
        groups, _ = dependency_groups(text)
        total = sum(map(len, groups))
        data = _plan(log, board, cmd.feature, 1)
        for count in range(2, min(total, 8) + 1):
            try:
                data = _plan(log, board, cmd.feature, count)
            except ValueError:
                break
        if _read_task_context(log.project.root, cmd.feature) != (original, text):
            raise ValueError("The feature changed during planning.")
        selection = {"mode": "auto", "more_work": sum(map(len, data["waves"])) < total}
    else:
        data = _plan(log, board, cmd.feature, cmd.waves)
    first = data["waves"][0]
    # The first wave must pass the ordinary ready-task and recipient checks.
    request = Assign(
        action="assign",
        mode="balanced",
        coordinator=cmd.coordinator,
        threads=cmd.threads,
        feature=cmd.feature,
        assigned={j["task"]: j["role"] for j in first},
        code={j["task"]: chat_code.Scope.model_validate(j["code"]) for j in first},
    )
    claim, calls = _assign(log, log.location[0], board, request, len(first))
    assert claim.grant
    if {j.task: j.parent for j in claim.pending} != {j["task"]: j["parent"] for j in first}:
        raise ValueError("Refresh the milestone scope.")
    itinerary = Itinerary(digest=_pin(board, data), waves=len(data["waves"]), wave=1)
    grant = claim.grant.model_copy(
        update={
            "itinerary": itinerary,
            "group": "ALVEO-" + _digest([claim.grant.group, itinerary.digest])[:24],
        }
    )
    claim = claim.model_copy(update={"grant": grant})
    digest = _digest(
        [log.binding, log.last, cmd.model_dump(mode="json"), claim.model_dump(mode="json")]
    )
    if approval is None:
        return {
            **data,
            **({"selection": selection} if selection else {}),
            "state": "preview",
            "accepted": False,
            "calls": [],
            "digest": digest,
            "max_repair_attempts": grant.max_repair_attempts,
            "post_review_repair": grant.post_review_repair,
        }
    if approval != digest:
        raise ValueError("Preview the current milestone before approval.")
    revalidate(log, board, claim)
    log.append(claim.model_dump(mode="json"))
    return {"state": "reserved", "accepted": False, "group": grant.group, "calls": calls}


def revalidate(log: ChatLog, board: Board, claim: Claim) -> dict[str, Any]:
    grant = claim.grant
    assert grant and grant.itinerary
    feature = claim.pending[0].feature
    assert feature
    data = _plan(log, board, feature, grant.itinerary.waves, grant.group)
    if grant.itinerary.digest != _pin(board, data):
        # A legacy grant never authorizes new role text in a later wave.
        data.pop("introductions", None)
    if grant.itinerary.digest != _pin(board, data):
        raise ValueError("The reviewed milestone has changed.")
    return data


def next_wave(log: ChatLog, board: Board, claim: Claim, threads: list[Thread]) -> dict[str, object]:
    grant = claim.grant
    assert grant and grant.itinerary
    _idle(log, board, threads)
    store = log.location[0]
    checked = balanced.recheck(log, store, board, grant.group)
    data = checked.milestone
    assert data is not None
    wave = data["waves"][grant.itinerary.wave]
    sources = {}
    for token in balanced._tokens(board, claim):
        attempt = delivery.selected(board, token)
        if (
            attempt.next_step() != "integrate"
            or not attempt.review
            or attempt.review.state != "approve"
            or not attempt.test
            or attempt.test.state != "passed"
            or not attempt.test.tests
        ):
            raise ValueError("Wait for independent review and passing tests.")
        sources.update(checked.revisions[token].changes)
    pending = []
    calls = []
    for row in wave:
        role = row["role"]
        thread = next(t for t in threads if t.id == board.members[role])
        scope = chat_code.Scope.model_validate(row["code"])
        job = Assignment(role, row["task"], row["objective"], row["parent"])
        if delivery.superseded(log, store, board, job, data["feature"], scope):
            raise ValueError("Reconcile competing work before handoff.")
        if not set(row["handoff"]) <= sources.keys():
            raise ValueError("Missing reviewed dependency.")
        inputs = {p: sources[p] for p in row["handoff"]}
        payload = code_contract.change_prompt(
            job.brief.encode(), inputs, scope.targets, scope.profile
        )
        token = _token(log, "wave", grant.group, job.digest, role, thread.id, thread.turn)
        prompt = delivery._wrap(role, token, payload, None)
        if "introductions" in data and not any(p.role == role for p in claim.pending):
            prompt = data["introductions"][role] + prompt
        packet = json.dumps(inputs, sort_keys=True).encode()
        digest = hashlib.sha256(packet).hexdigest()
        publish_packet(store, digest, packet, expected_location=log.location)
        pin = CodePin(
            scope=scope.model_copy(update={"context": sorted(inputs)}),
            author=role,
            source=_digest(inputs),
            stage="change",
            toolchain=data["profile"],
            handoff=digest,
        )
        pending.append(
            Pending(
                code=pin,
                token=token,
                role=role,
                thread=thread.id,
                before=thread.turn,
                task=job.task,
                feature=data["feature"],
                parent=job.digest,
                prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
            )
        )
        calls.append(
            {
                "tool": "send_message_to_thread",
                "role": role,
                "task": job.task,
                "token": token,
                "args": {"threadId": thread.id, "hostId": "local", "prompt": prompt},
            }
        )
    itinerary = grant.itinerary.model_copy(update={"wave": grant.itinerary.wave + 1})
    event = claim.model_copy(
        update={"grant": grant.model_copy(update={"itinerary": itinerary}), "pending": pending}
    )
    # No host reservation until every staged handoff and its origin still match.
    for job_pin in pending:
        delivery._source(log, store, job_pin)
    balanced.recheck(log, store, board, grant.group)
    log.append(event.model_dump(mode="json"))
    return {"state": "reserved", "calls": calls}


def recover(log: ChatLog, board: Board, job: Pending, th: Thread, original: str) -> dict[str, Any]:
    """Recover a known terminal turn only. Never copy a mismatched reply."""
    group = board.groups.get(job.token)
    if not group or group in board.stopped:
        raise ValueError("No current milestone grant.")
    claim = board.grants[group]
    grant = claim.grant
    if (
        not grant
        or not grant.itinerary
        or not job.code
        or not job.parent
        or any(t not in board.running or board.groups.get(t) != group for t in board.pending)
        or board.running.get(job.token) != th.turn
        or board.members.get(job.role) != th.id
        or board.last_turns.get(th.id) != job.before
        or hashlib.sha256(original.encode()).hexdigest() != job.prompt_sha256
    ):
        raise ValueError("Verify the original running turn, assignment and recipient.")
    if (group, job.parent) in board.reminded:
        log.append(
            Report(token=job.token, thread=th.id, turn=th.turn, state="failed").model_dump(
                mode="json"
            )
        )
        return {"state": "blocked", "accepted": False, "calls": [], "group": group}
    revalidate(log, board, claim)
    for peer in claim.pending:
        delivery._source(log, log.location[0], peer)
    for token in balanced._tokens(board, claim):
        if token in board.attempts:
            delivery._revision(log, log.location[0], delivery.selected(board, token))
    if job.code.previous:
        delivery._revision(log, log.location[0], delivery.selected(board, job.code.previous))
    delivery._source(log, log.location[0], job)
    prompt = (
        f"Resume {job.task} in this chat. Ignore earlier replies. Follow only the "
        "current assignment and exact receipt below. Do not expand scope.\n" + original
    )
    if len(prompt) > 32768:
        raise ValueError("Review the original assignment manually.")
    event = Reminder(
        token=job.token, turn=th.turn, prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest()
    )
    log.append(event.model_dump(mode="json"))
    return {
        "state": "reserved",
        "accepted": False,
        "group": group,
        "calls": [
            {
                "tool": "send_message_to_thread",
                "role": job.role,
                "task": job.task,
                "token": job.token,
                "args": {"threadId": th.id, "hostId": "local", "prompt": prompt},
            }
        ],
    }
