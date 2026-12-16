"""Checked handoff between project chats, private code artifacts and local tests."""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from alveo.bootstrap.start_team import guidance
from alveo.orchestration import balanced, chat_astro, chat_project
from alveo.orchestration.chat_events import ChatLog, chat_history
from alveo.orchestration.chat_protocol import (
    EVENT,
    Attempt,
    Board,
    CodePin,
    Execution,
    Focus,
    Integrate,
    Next,
    Pending,
    Report,
)
from alveo.orchestration.chat_routing import Assignment, route
from alveo.orchestration.runs import _digest
from alveo.providers.runtimes import (
    astro,
    chat_code,
    code_contract,
    project_checks,
    testbox,
    web_tools,
)
from alveo.providers.runtimes._packet_store import publish_packet, read_packet

REVIEWER = "quality-reviewer"


def replay(log: ChatLog) -> Board:
    board = Board()
    for value in log.records:
        board.apply(EVENT.validate_python(value))
    return board


def _practices(focus: Focus | None, author: str) -> str | None:
    return _digest([guidance(focus, author), guidance(focus, REVIEWER)]) if focus else None


def _wrap(role: str, token: str, payload: bytes, focus: Focus | None) -> str:
    practice = guidance(focus, role) + " " if focus else ""
    return (
        f"You are the ALVEO {role}. {practice}No tools, other chats, delegation or acceptance. "
        f"Start the final reply with exactly this line, without formatting:\n{token}\n"
        "On the following lines answer only with JSON. " + payload.decode()
    )


def _require_tests(profile: str, files: tuple[str, ...]) -> None:
    if profile == "web" and not any(re.search(r"\.test\.[cm]?[jt]s$", name) for name in files):
        raise ValueError("Select at least one explicit *.test.js or *.test.ts suite.")


def initial(
    root: Path, job: Assignment, scope: chat_code.Scope, token: str, focus: Focus | None = None
) -> tuple[CodePin, str]:
    files = chat_code.snapshot(root, scope)
    _require_tests(scope.profile, (*files, *scope.create))
    payload = code_contract.change_prompt(job.brief.encode(), files, scope.targets, scope.profile)
    pin = CodePin(
        scope=scope,
        author=job.role,
        source=_digest(files),
        stage="change",
        toolchain=_profile(scope.profile),
        focus=focus,
        practices=_practices(focus, job.role),
    )
    return pin, _wrap(job.role, token, payload, focus)


def _brief(log: ChatLog, store: Path, job: Pending) -> bytes:
    if not job.code or not job.task or not job.parent or log.cancelled(job.parent):
        raise ValueError("Check the original code task and cancellation status.")
    code = job.code
    if code.scope.profile == "project":
        if not code.project_inputs:
            raise ValueError("Review private project checks before continuing.")
        chat_project.review(code.scope, log.location, code.project_inputs)
    if code.scope.profile == "astro":
        if not code.astro_inputs:
            raise ValueError("Review the Astro collection inputs before continuing.")
        chat_astro.review(log.project.root, store, log.location, code.astro_inputs)
    if code.practices != _practices(code.focus, code.author):
        raise ValueError("The reviewed role guidance changed.")
    if (code.scope.profile != "unittest" or code.toolchain) and code.toolchain != _profile(
        code.scope.profile
    ):
        raise ValueError("The approved test profile has changed.")
    (row,) = route(
        log.project.root,
        store,
        feature=job.feature,
        request=None if job.feature else job.task,
        roles=(code.author,),
        assigned={job.task: code.author},
        limit=1,
    )
    if row.digest != job.parent:
        raise ValueError("The task or selected source files changed.")
    return row.brief.encode()


def _source(log: ChatLog, store: Path, job: Pending) -> tuple[bytes, dict[str, str]]:
    objective = _brief(log, store, job)
    assert job.code
    files = chat_code.snapshot(log.project.root, job.code.scope)
    if _digest(files) != job.code.source:
        raise ValueError("The task or selected source files changed.")
    return objective, files


def superseded(
    log: ChatLog,
    store: Path,
    board: Board,
    job: Assignment,
    feature: str | None,
    scope: chat_code.Scope,
) -> list[str]:
    """Only retire stale conflicting proposals as part of the new reviewed claim."""
    retire = []
    for attempt in board.attempts.values():
        stage = attempt.next_step()
        if stage in ("superseded", "combined-failure"):
            continue
        old = attempt.job
        assert old.code
        if stage == "patch":
            from alveo.orchestration.chat_accept import application_state

            if old.feature != feature or old.task != job.task:
                continue
            assert attempt.integration
            state = application_state(log, attempt.integration)
            if state == "reconcile":
                raise ValueError("Reconcile the previous application before reassignment.")
            if not feature and old.parent != job.digest:
                continue
            if state != "pending":
                raise ValueError("Check the original application receipt before reusing a task.")
        elif old.parent != job.digest:
            try:
                chat_code.disjoint([old.code.scope, scope])
            except ValueError:
                pass
            else:
                continue
        if stage not in ("checking", "blocked"):
            try:
                _source(log, store, old)
            except (OSError, ValueError):
                retire.append(old.token)
                continue
        raise ValueError("Resume or reconcile the existing proposal before reusing its scope.")
    return retire


def _identity(profile: str) -> str:
    if profile == "project":
        return project_checks.identity()
    return chat_astro.identity() if profile == "astro" else testbox.profile_identity(profile)


def _profile(profile: str) -> str:
    return _digest(_identity(profile))


@dataclass(frozen=True)
class Revision:
    objective: bytes
    scope: chat_code.Scope
    files: dict[str, str]
    changes: dict[str, str]
    review: dict[str, object] | None


def _revision(log: ChatLog, store: Path, attempt: Attempt) -> Revision:
    return _read_revision(log, store, attempt, *_source(log, store, attempt.job))


def _read_revision(
    log: ChatLog, store: Path, attempt: Attempt, objective: bytes, files: dict[str, str]
) -> Revision:
    """Verify the original proposal and its evidence against the selected preimage."""
    from alveo.providers.runtimes.chat_worktree import path_for, verify

    job = attempt.job
    if not job.code or _digest(files) != job.code.source:
        raise ValueError("The selected source files changed.")
    changes = code_contract.parse_change(
        read_packet(store, attempt.reply, expected_location=log.location).decode(),
        files,
        job.code.scope.targets,
        job.code.scope.profile,
    )
    if attempt.test:
        if attempt.test.profile != _profile(
            job.code.scope.profile
        ) or attempt.test.snapshot != _digest([files, changes]):
            raise ValueError("The test profile or revision has changed.")
        if attempt.test.state in ("passed", "failed"):
            verify(
                path_for(store, attempt.test.key), files | changes, profile=job.code.scope.profile
            )
    review = None
    if attempt.review:
        if not attempt.review.reply_sha256:
            raise ValueError("Check the original review evidence.")
        review = code_contract.parse_review(
            read_packet(
                store, attempt.review.reply_sha256, expected_location=log.location
            ).decode(),
            files | changes,
            profile=job.code.scope.profile,
        )
        if review["verdict"] != attempt.review.state:
            raise ValueError("Check the original review evidence.")
    return Revision(objective, job.code.scope, files, changes, review)


def receive(
    log: ChatLog, store: Path, board: Board, job: Pending, report: Report, body: str
) -> Report:
    assert job.code and report.reply_sha256
    try:
        objective, files = _source(log, store, job)
        group = board.groups.get(job.token)
        if group:
            for peer in board.grants[group].pending:
                if peer.parent != job.parent:
                    _source(log, store, peer)
    except (OSError, ValueError):
        return report.model_copy(update={"state": "stale"})
    previous = None
    if job.code.previous:
        prior = board.attempts[job.code.previous]
        if prior.next_step() != job.code.stage:
            raise ValueError("This attempt has already advanced.")
        previous = _revision(log, store, prior)
    if job.code.stage == "review":
        assert previous
        verdict = code_contract.parse_review(
            body, files | previous.changes, profile=job.code.scope.profile
        )
        state = str(verdict["verdict"])
        if state == "request_changes":
            assert prior.test
            chat_code.repair_prompt(
                objective,
                files,
                job.code.scope,
                previous.changes,
                {"status": "passed", "tests": prior.test.tests},
                verdict,
            )
    else:
        changes = code_contract.parse_change(
            body, files, job.code.scope.targets, job.code.scope.profile
        )
        _require_tests(job.code.scope.profile, tuple(files | changes))
        if previous and changes == previous.changes:
            raise ValueError("The repair must revise the previous proposal.")
        # Reserve enough space for a reviewer before accepting a proposal.
        code_contract.review_prompt(
            objective,
            files,
            changes,
            {"status": "passed", "tests": 999999},
            profile=job.code.scope.profile,
        )
        chat_code.repair_prompt(
            objective, files, job.code.scope, changes, {"status": "failed", "tests": 999999}, None
        )
        state = "proposed"
    publish_packet(store, report.reply_sha256, body.encode(), expected_location=log.location)
    return report.model_copy(update={"state": state})


def selected(board: Board, token: str) -> Attempt:
    attempt = board.attempts.get(token)
    if not attempt or attempt.replacement:
        raise ValueError("Select the latest verified proposal token.")
    return attempt


def _repair_reminder(job: Pending, revision: Revision, passed: int) -> str:
    """Keep the original objective, filenames and findings in the checked payload only."""
    task = job.task if job.feature and job.task and len(job.task) <= 32 else "the current request"
    reason = "The reviewer requested changes." if revision.review else "The test run failed."
    if not revision.review and revision.scope.profile == "astro":
        variant = "empty" if passed else "populated"
        reason = f"The {variant} collection build or content check failed."
    missing = len(set(revision.scope.create).difference(revision.changes))
    reminder = (
        f"Continue {task} in this same chat. {reason} "
        f"Use only the current receipt, objective and approved {revision.scope.profile} scope. "
    )
    if missing:
        noun = "file" if missing == 1 else "files"
        reminder += f"Check {missing} omitted new {noun} and include any required by the task. "
    return reminder


def follow(
    log: ChatLog, store: Path, board: Board, command: Next, token: str
) -> tuple[Pending, str]:
    attempt = selected(board, command.token)
    job = attempt.job
    assert job.code and attempt.test
    step = attempt.next_step()
    if step not in ("repair", "review"):
        raise ValueError("No message is ready for this revision.")
    role = REVIEWER if step == "review" else job.code.author
    thread = next((t for t in command.threads if t.id == board.members.get(role)), None)
    if not thread or thread.status != "idle":
        raise ValueError("Wait for the intended employee to be available.")
    if step == "repair" and (role != job.role or thread.id != job.thread):
        raise ValueError("A repair requires the original author and chat.")
    rev = _revision(log, store, attempt)
    outcome: dict[str, object] = {"status": attempt.test.state, "tests": attempt.test.tests}
    if step == "repair":
        data = chat_code.repair_prompt(
            rev.objective, rev.files, rev.scope, rev.changes, outcome, rev.review
        )
    else:
        data = code_contract.review_prompt(
            rev.objective, rev.files, rev.changes, outcome, profile=rev.scope.profile
        )
    prompt = _wrap(role, token, data, job.code.focus)
    if step == "repair":
        prompt = _repair_reminder(job, rev, attempt.test.tests) + prompt
    pin = job.code.model_copy(update={"stage": step, "previous": command.token})
    return Pending(
        token=token,
        role=role,
        thread=thread.id,
        before=thread.turn,
        task=job.task,
        feature=job.feature,
        parent=job.parent,
        code=pin,
        prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
    ), prompt


@dataclass(frozen=True)
class Run:
    event: Execution
    binding: str
    profile: str
    files: dict[str, str]
    changes: dict[str, str]


def _bundle(
    log: ChatLog, store: Path, board: Board, tokens: list[str]
) -> tuple[dict[str, str], dict[str, str]]:
    attempts = [selected(board, t) for t in tokens]
    if len({a.job.parent for a in attempts}) != len(tokens):
        raise ValueError("Combine distinct task revisions only.")
    revisions = [_revision(log, store, a) for a in attempts]
    return chat_code.combine([(r.scope, r.files, r.changes) for r in revisions])


def prepare(
    log: ChatLog,
    store: Path,
    board: Board,
    command: Next | Integrate,
    approval: str | None,
) -> dict[str, object] | Run:
    from alveo.providers.runtimes.chat_worktree import path_for

    automatic = balanced.continuation(log, store, board, command, approval)
    stage: Literal["test", "integrate"] = "test" if isinstance(command, Next) else "integrate"
    tokens = [command.token] if isinstance(command, Next) else command.tokens
    if any(selected(board, t).next_step() != stage for t in tokens):
        raise ValueError("This stage needs current, eligible proposals.")
    files, changes = _bundle(log, store, board, tokens)
    pin = selected(board, tokens[0]).job.code
    assert pin
    profile = pin.scope.profile
    patch = code_contract.make_patch(files, changes, profile=profile)
    snapshot = _digest([files, changes])
    identity = _identity(profile)
    key = _digest([log.binding, log.last, stage, tokens, snapshot, identity])
    event = Execution(
        key=key,
        tokens=tokens,
        stage=stage,
        state="checking",
        snapshot=snapshot,
        profile=_digest(identity),
    )
    preview = {
        "stage": stage,
        "tokens": tokens,
        "worktree": str(path_for(store, key)),
        "profile": identity,
        "changes": changes,
        "files": files,
        "calls": [],
        "accepted": False,
        "operation": event.model_dump(mode="json"),
    }
    if stage == "test":
        preview["patch"] = patch.decode()
    digest = _digest([command.model_dump(mode="json"), preview])
    if not automatic:
        if approval is None:
            return {**preview, "digest": digest, "state": "preview"}
        if approval != digest:
            raise ValueError("The reviewed execution changed. Preview again.")
    if profile == "project":
        if not automatic or not pin.project_inputs:
            raise ValueError("Check the Balanced grant and local project image.")
        adapter = chat_project.review(pin.scope, log.location, pin.project_inputs)
        project_checks.preflight(adapter.settings.image)
        if _bundle(log, store, board, tokens) != (files, changes):
            raise ValueError("The reviewed project inputs changed.")
    elif profile == "astro":
        if not automatic or not pin.astro_inputs or not web_tools._present():
            raise ValueError("Check the Balanced grant and local pinned Astro image.")
    elif profile != "unittest":
        testbox.preflight(profile, store=store, expected=log.location)
    else:
        testbox.preflight(profile)
    log.append(event.model_dump(mode="json"))
    return Run(event, log.binding, profile, files, changes)


def _current(log: ChatLog, store: Path, run: Run, *, recheck: bool = True) -> Board:
    if log.binding != run.binding:
        raise ValueError("The registered project or journal changed.")
    board = replay(log)
    event = run.event
    for token in event.tokens:
        attempt = selected(board, token)
        if (attempt.test if event.stage == "test" else attempt.integration) != event:
            raise ValueError("This execution claim is no longer current.")
    group = board.groups.get(event.tokens[0])
    if recheck and group:
        balanced.recheck(log, store, board, group, event)
    if recheck and event.profile != _profile(run.profile):
        raise ValueError("Execution profile changed.")
    if recheck and _bundle(log, store, board, event.tokens) != (run.files, run.changes):
        raise ValueError("The approved files changed.")
    return board


def execute(root: Path, store: Path, run: Run) -> dict[str, object]:
    from alveo.providers.runtimes.chat_worktree import materialize, verify

    event = run.event
    postimage = run.files | run.changes

    def current() -> None:
        with chat_history(root, store) as log:
            _current(log, store, run)
        verify(tree, postimage, profile=run.profile)

    try:
        with chat_history(root, store) as log:
            board = _current(log, store, run)
            code = selected(board, event.tokens[0]).job.code
        tree = materialize(
            store,
            event.key,
            run.files,
            run.changes,
            profile=run.profile,
            expected_location=log.location,
        )
        current()
        if run.profile == "project":
            if not code or not code.project_inputs:
                raise ValueError("Missing project check approval.")
            settings = chat_project.review(code.scope, log.location, code.project_inputs).settings
            outcome = project_checks.run(
                settings.image, tuple(settings.argv), postimage, current=current
            )
        elif run.profile == "astro":
            if not code or not code.astro_inputs:
                raise ValueError("Missing Astro approval.")
            reviewed = chat_astro.review(root, store, log.location, code.astro_inputs)
            outcome = astro.run_snapshot(
                root,
                reviewed.cache,
                store,
                reviewed.checks,
                reviewed.plan["digest"],
                postimage,
                current,
            )
            if outcome.get("status") == "passed" and outcome.get("tests") != 2:
                raise ValueError("Both Astro checks are required.")
        elif run.profile == "unittest":
            outcome = testbox.run_tests(postimage, run.profile, current=current)
        else:
            outcome = testbox.run_tests(
                postimage, run.profile, current=current, store=store, expected=log.location
            )
        report = code_contract._Report.model_validate(outcome)
        if report.status == "passed" and not report.tests:
            raise ValueError("No tests ran.")
        current()
        patch = None
        pin = None
        with chat_history(root, store) as log:
            board = _current(log, store, run)
            if event.stage == "integrate" and report.status == "passed":
                patch = code_contract.make_patch(run.files, run.changes, profile=run.profile)
                pin = hashlib.sha256(patch).hexdigest()
                publish_packet(store, pin, patch, expected_location=log.location)
            final = event.model_copy(
                update={"state": report.status, "tests": report.tests, "patch_sha256": pin}
            )
            log.append(final.model_dump(mode="json"))
    except (OSError, ValueError):
        with chat_history(root, store) as log:
            _current(log, store, run, recheck=False)
            log.append(event.model_copy(update={"state": "blocked"}).model_dump(mode="json"))
        raise ValueError("Execution blocked. Inspect the worktree and test environment.") from None
    board.apply(final)
    return {
        **final.model_dump(mode="json"),
        "worktree": str(tree),
        "accepted": False,
        "next": board.next_step(event.tokens[0]),
        "calls": [],
        **({"patch": patch.decode(), "artifact": str(store / f"task-{pin}.md")} if patch else {}),
    }
