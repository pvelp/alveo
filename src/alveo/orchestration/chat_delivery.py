"""Checked handoff between project chats, private code artifacts and local tests."""

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from alveo.bootstrap.start_team import guidance
from alveo.orchestration import (
    balanced,
    chat_astro,
    chat_project,
    chat_session,
    chat_strategy,
    review_gap,
)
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
    Probe,
    Report,
)
from alveo.orchestration.chat_routing import Assignment, route
from alveo.orchestration.runs import _digest
from alveo.providers.runtimes import (
    astro,
    chat_code,
    code_contract,
    mutations,
    project_checks,
    testbox,
    web_tools,
)
from alveo.providers.runtimes._packet_store import publish_packet, read_packet

REVIEWER = "quality-reviewer"
LOCAL_AUTHOR = (
    "For this isolated turn act only as the assigned author. No tools, delegation, "
    "review, approval or application. Return only the requested proposal or stop. "
)


@chat_session.stage("replay")
def replay(log: ChatLog) -> Board:
    board = Board()
    for value in log.records:
        board.apply(EVENT.validate_python(value))
    return board


def _practices(focus: Focus | None, author: str) -> str | None:
    return _digest([guidance(focus, author), guidance(focus, REVIEWER)]) if focus else None


def _wrap(
    role: str,
    token: str,
    payload: bytes,
    focus: Focus | None,
    *,
    disputed: bool = False,
    compact: bool = False,
    evidence_review: bool = False,
) -> str:
    practice = guidance(focus, role) + " " if focus else ""
    if role == REVIEWER:
        from alveo.orchestration.review_gap import INSTRUCTIONS

        reply = INSTRUCTIONS + 'Critical risk: {"stop":"critical-finding"}. '
        if not compact:
            practice += (
                'Each finding needs "evidence":{"severity":"normal",'
                '"excerpt":"exact resulting line",'
                '"impact":"effect","reproduce":"steps"}. Use "critical" for critical risk. '
            )
        if evidence_review:
            instructions = review_gap.FOCUSED_ACTIONABLE if compact else review_gap.ACTIONABLE
            reply = instructions + 'Critical risk: {"stop":"critical-finding"}. '
        else:
            practice += (
                "Trace each changed rule and a boundary against code and assertions. "
                "Small read-only suites can suffice. Never judge by count. "
                "Request changes for proven gaps fixable in editable_tests. "
                "Otherwise stop on missing evidence. Never approve gaps. "
            )
    else:
        reasons = "missing-decision, out-of-scope or cannot-complete"
        if disputed:
            reasons += ", or disputed-finding if you cannot substantiate the objection"
        reply = f'If blocked: {{"stop":"REASON"}} ({reasons}). '
    # Each compact payload already forbids tools and requires one JSON object.
    restrictions = "No other chats" if compact else "No tools, other chats"
    return (
        f"ALVEO {role}. {practice}{restrictions}, delegation or acceptance. "
        f"Exact first line:\n{token}\n{reply}" + payload.decode()
    )


def _require_tests(profile: str, files: tuple[str, ...]) -> None:
    if profile == "web" and not any(re.search(r"\.test\.[cm]?[jt]s$", name) for name in files):
        raise ValueError("Select at least one explicit *.test.js or *.test.ts suite.")


def initial(
    root: Path,
    job: Assignment,
    scope: chat_code.Scope,
    token: str,
    focus: Focus | None = None,
    *,
    strategy: dict[str, str] | None = None,
) -> tuple[CodePin, str]:
    files = chat_code.snapshot(root, scope)
    _require_tests(scope.profile, (*files, *scope.create))
    if strategy is not None and not strategy:
        strategy.update(chat_strategy.select(job.brief.encode(), scope, files))
    compact = bool(strategy and strategy["path"] == "light")
    payload = code_contract.change_prompt(
        job.brief.encode(),
        files,
        scope.targets,
        scope.profile,
        compact=compact,
    )
    from alveo.orchestration.review_context import objective_pin

    pin = CodePin(
        decision_objective=objective_pin(job.brief),
        scope=scope,
        author=job.role,
        source=_digest(files),
        stage="change",
        toolchain=_profile(scope.profile),
        focus=focus,
        practices=_practices(focus, job.role),
    )
    return pin, _wrap(job.role, token, payload, focus, compact=compact)


def _brief(log: ChatLog, store: Path, job: Pending, row: Assignment | None = None) -> bytes:
    if not job.code or not job.task or not job.parent or log.cancelled(job.parent):
        raise ValueError("Check the original code task and cancellation status.")
    code = job.code
    if code.failure:
        from alveo.providers.backlog.github_repair import recheck_failure

        recheck_failure(log, code.failure, code.scope, code.source)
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
    if code.handoff:
        from alveo.orchestration.batch_selection import dependency_groups
        from alveo.orchestration.runs import plan_run
        from alveo.providers.specs.speckit import _read_task_context

        if not job.feature:
            raise ValueError("Missing milestone feature.")
        context, text = _read_task_context(log.project.root, job.feature)
        plan = plan_run(log.project.root, job.feature, job.task, store)
        if plan.digest != job.parent or context.artifacts != plan.artifacts:
            raise ValueError("The dependent task changed.")
        groups, _ = dependency_groups(text)
        for group in groups:
            if job.task in group:
                return group[job.task].summary.encode()
        raise ValueError("Missing milestone task.")
    if row is None:
        (row,) = route(
            log.project.root,
            store,
            feature=job.feature,
            request=None if job.feature else job.task,
            roles=(code.author,),
            assigned={job.task: code.author},
            limit=1,
        )
    if row.task != job.task or row.role != code.author or row.digest != job.parent:
        raise ValueError("The task or selected source files changed.")
    return row.brief.encode()


def _source(log: ChatLog, store: Path, job: Pending) -> tuple[bytes, dict[str, str]]:
    objective = _brief(log, store, job)
    assert job.code
    scope = job.code.scope
    files = chat_code.snapshot(
        log.project.root, scope.model_copy(update={"context": []}) if job.code.handoff else scope
    )
    if job.code.handoff:
        if files:
            raise ValueError("Handoffs require new targets.")
        files = json.loads(read_packet(store, job.code.handoff, expected_location=log.location))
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
    *,
    recovery_source: str | None = None,
) -> list[str]:
    """Retire stale or coverage-blocked work only within a new reviewed claim."""
    from alveo.orchestration.chat_conflicts import require_settled

    require_settled(log, board, feature, job.task, scope)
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
        if (
            recovery_source
            and attempt.stopped == "incomplete-review"
            and (old.feature, old.task) == (feature, job.task)
            and board.ordinary_assignment(old)
            and old.code.scope.profile == scope.profile
        ):
            # Only a new explicit owner preview can replace this stopped attempt.
            # A different snapshot permits a fresh preview only. It cannot prove coverage.
            prior = old.code.scope
            new_tests = set(code_contract.test_paths(scope.targets, scope.profile))
            supplied = set(code_contract.test_paths(tuple(scope.context), scope.profile))
            if (
                set(prior.editable + prior.context) <= set(scope.editable + scope.context)
                and set(prior.targets) <= set(scope.targets) | supplied
                and (old.code.source != recovery_source or new_tests.difference(prior.targets))
            ):
                retire.append(old.token)
                continue
        if stage not in ("checking", "blocked"):
            try:
                from alveo.orchestration.review_context import check_link

                _source(log, store, old)
                check_link(log, store, board, old)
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


def _wave_revisions(log: ChatLog, store: Path, attempts: list[Attempt]) -> dict[str, Revision]:
    """Rebuild the approved parallel wave with one current policy and task list."""
    from concurrent.futures import ThreadPoolExecutor

    feature = attempts[0].job.feature
    assignments = {}
    for attempt in attempts:
        job = attempt.job
        if (
            not feature
            or job.feature != feature
            or not job.task
            or not job.code
            or job.code.handoff
        ):
            raise ValueError("Check the original parallel task assignments.")
        assignments[job.task] = job.code.author
    rows = route(
        log.project.root,
        store,
        feature=feature,
        request=None,
        roles=tuple(assignments.values()),
        assigned=assignments,
        limit=len(attempts),
        grouped=len(assignments) > 1 and len(set(assignments.values())) == 1,
    )
    # Keep cancellation, policy and any adapter checks on the coordinator.
    objectives = [_brief(log, store, a.job, row) for a, row in zip(attempts, rows, strict=True)]

    def verify(attempt: Attempt, objective: bytes) -> tuple[str, Revision]:
        job = attempt.job
        assert job.code
        files = chat_code.snapshot(log.project.root, job.code.scope)
        return job.token, _read_revision(log, store, attempt, objective, files)

    # Only parallel grants reach this path. Read at most two independent scopes
    # at a time, join before releasing the journal lock and fail in claim order.
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            return dict(pool.map(verify, attempts, objectives))
    except RuntimeError:
        raise ValueError("Cannot verify the parallel task snapshots.") from None


def _verify_mutations(
    files: dict[str, str], changes: dict[str, str], probes: list[mutations.MutationProbe]
) -> None:
    if [probe.site() for probe in probes] != mutations.sites(files, changes):
        raise ValueError("The mutation sample does not match the proposal.")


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
    for evidence in (attempt.test, attempt.late_failure):
        if isinstance(evidence, Probe):
            from alveo.orchestration.chat_regression import suite

            suite(log, evidence)
            continue
        if not evidence:
            continue
        if evidence.profile != _profile(job.code.scope.profile) or evidence.snapshot != _digest(
            [files, changes]
        ):
            raise ValueError("The test profile or revision has changed.")
        if evidence.state in ("passed", "failed"):
            verify(path_for(store, evidence.key), files | changes, profile=job.code.scope.profile)
        if evidence.mutations is not None:
            _verify_mutations(files, changes, evidence.mutations)
    review = None
    if attempt.review:
        if not attempt.review.reply_sha256:
            raise ValueError("Check the original review evidence.")
        raw = read_packet(
            store, attempt.review.reply_sha256, expected_location=log.location
        ).decode()
        if attempt.review.advice:
            parsed = code_contract._response(raw)
            if review_gap.detail(parsed, changes, advice=True) != attempt.review.advice:
                raise ValueError("Check original advice.")
            parsed.pop("advice")
            raw = json.dumps(parsed)
        review = code_contract.parse_review(raw, files | changes, profile=job.code.scope.profile)
        if review["verdict"] != attempt.review.state:
            raise ValueError("Check the original review evidence.")
    return Revision(objective, job.code.scope, files, changes, review)


def verify_stop(log: ChatLog, store: Path, attempt: Attempt, source: str) -> None:
    """Revalidate the original typed stop before executing a conditional check."""
    stop = attempt.coverage_stop
    if (
        not stop
        or not stop.reassess
        or not stop.reply_sha256
        or not stop.scenario
        or stop.scenario.kind != "zero-floor"
        or stop.scenario.path != source
    ):
        raise ValueError("Missing coverage stop.")
    raw = read_packet(store, stop.reply_sha256, expected_location=log.location)
    contents = read_packet(store, attempt.reply, expected_location=log.location)
    assert attempt.job.code
    _, files = _source(log, store, attempt.job)
    changes = code_contract.parse_change(
        contents.decode(), files, attempt.job.code.scope.targets, attempt.job.code.scope.profile
    )
    if review_gap.detail(code_contract._response(raw.decode()), changes) != stop.scenario:
        raise ValueError("Check the original coverage stop.")


def receive(
    log: ChatLog, store: Path, board: Board, job: Pending, report: Report, body: str
) -> Report:
    assert job.code and report.reply_sha256
    reply_digest = report.reply_sha256
    try:
        objective, files = _source(log, store, job)
        group = board.groups.get(job.token)
        if group:
            from alveo.orchestration.review_context import check_link

            check_link(log, store, board, job)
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
        # A follow-up changes the recipient or stage, never the approved inputs.
        original = prior.job
        if (
            original.parent != job.parent
            or original.task != job.task
            or original.feature != job.feature
            or not original.code
            or original.code.model_copy(
                update={"stage": job.code.stage, "previous": original.token}
            )
            != job.code
        ):
            raise ValueError("Check the original proposal and its scope.")
        previous = _read_revision(log, store, prior, objective, files)
    response = code_contract._response(body)
    grant = board.grants[group].grant if group else None
    actionable = bool(grant and grant.evidence_review and job.code.stage == "review")
    if "stop" in response:
        allowed = (
            {"incomplete-review", "critical-finding"}
            if job.code.stage == "review"
            else {"missing-decision", "out-of-scope", "cannot-complete"}
        )
        if (
            job.code.stage == "repair"
            and previous
            and previous.review
            and previous.review["verdict"] == "request_changes"
        ):
            allowed.add("disputed-finding")
        from alveo.orchestration.review_gap import parse

        reason = response["stop"]
        scenario = (
            review_gap.detail(response, previous.changes) if actionable and previous else None
        )
        if scenario:
            response.pop("scenario")
        gap = parse(response, reviewer=job.code.stage == "review")
        if not isinstance(reason, str) or reason not in allowed:
            raise ValueError("Choose one applicable stop reason without a proposal.")
        reassess = reason == "incomplete-review" and board.may_reassess(job, gap, scenario)
        if scenario:
            publish_packet(store, reply_digest, body.encode(), expected_location=log.location)
        return report.model_copy(
            update={
                "state": "failed",
                "stop_reason": reason,
                "reassess": reassess,
                "gap": gap,
                "scenario": scenario,
            }
        )
    if job.code.stage == "review":
        assert previous
        raw_review = body
        if actionable and "advice" in response:
            advice = review_gap.detail(response, previous.changes, advice=True)
            report = report.model_copy(update={"advice": advice})
            response.pop("advice")
            raw_review = json.dumps(response)
        verdict = code_contract.parse_review(
            raw_review, files | previous.changes, profile=job.code.scope.profile
        )
        state = str(verdict["verdict"])
        findings = verdict["findings"]
        if not isinstance(findings, list):
            raise ValueError("Check the finding list.")
        if any(f.get("evidence", {}).get("severity") == "critical" for f in findings):
            publish_packet(store, reply_digest, body.encode(), expected_location=log.location)
            return report.model_copy(update={"state": "failed", "stop_reason": "critical-finding"})
        if state == "request_changes":
            assert prior.test
            repair_bytes = chat_code.repair_prompt(
                objective,
                files,
                job.code.scope,
                previous.changes,
                {"status": "passed", "tests": prior.test.tests},
                verdict,
            )
            if group and board.repair_available(prior.job.token):
                for gate in board.regressions(prior.job.token):
                    from alveo.orchestration.chat_regression import augment, suite

                    repair_bytes = augment(repair_bytes, gate.path, suite(log, gate))
            # Preserve the size gate and historical receipts. A new review
            # without proof must never start an automatic correction.
            if any("evidence" not in finding for finding in findings):
                return report.model_copy(
                    update={"state": "failed", "stop_reason": "incomplete-review"}
                )
    else:
        changes = code_contract.parse_change(
            body, files, job.code.scope.targets, job.code.scope.profile
        )
        grant = board.grants[group].grant if group else None
        if grant and grant.itinerary and set(changes) != set(job.code.scope.create):
            raise ValueError("Provide all approved modules and their own tests.")
        _require_tests(job.code.scope.profile, tuple(files | changes))
        if previous and grant and grant.max_repair_attempts > 1:
            # Compare the parsed changes, including the first proposal in an A-B-A cycle.
            earlier = prior.job.code.previous if prior.job.code else None
            if changes == previous.changes or (
                earlier
                and changes
                == _read_revision(log, store, board.attempts[earlier], objective, files).changes
            ):
                return report.model_copy(update={"state": "failed"})
        elif previous and changes == previous.changes:
            raise ValueError("The repair must revise the previous proposal.")
        # Reserve enough space for a reviewer before accepting a proposal.
        review_bytes = code_contract.review_prompt(
            objective,
            files,
            changes,
            {"status": "passed", "tests": 999999},
            profile=job.code.scope.profile,
            editable=job.code.scope.targets,
        )
        repair_bytes = chat_code.repair_prompt(
            objective, files, job.code.scope, changes, {"status": "failed", "tests": 999999}, None
        )
        for gate in board.regressions(job.token):
            from alveo.orchestration.chat_regression import augment, overlay, suite

            text = suite(log, gate)
            overlay(Revision(objective, job.code.scope, files, changes, None), gate.path, text)
            review_bytes = augment(review_bytes, gate.path, text)
            if group and board.repair_available(job.token):
                repair_bytes = augment(repair_bytes, gate.path, text)
        state = "proposed"
    publish_packet(store, reply_digest, body.encode(), expected_location=log.location)
    if state == "approve" and group and previous:
        from alveo.orchestration.chat_regression import handoffs

        updates = handoffs(log, board, group, previous.changes)
        return report.model_copy(update={"state": state, "handoffs": updates})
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
    if revision.review and code_contract.test_paths(revision.scope.targets, revision.scope.profile):
        reminder += "Cover evidenced gaps in editable tests. Preserve all prior assertions. "
    return reminder


def _mutation_checks(board: Board, token: str) -> bool:
    group = board.groups.get(token)
    grant = board.grants[group].grant if group else None
    if not grant or not grant.mutation_checks:
        return False
    if grant.mutation_profile != _digest(mutations.profile_identity()):
        raise ValueError("The approved mutation profile changed.")
    return True


def _mutation_summary(probes: list[mutations.MutationProbe]) -> str:
    if not probes:
        return "Mutation sampling unsupported for these edits. Assess coverage independently. "
    sample = json.dumps([p.model_dump() for p in probes], separators=(",", ":"))
    return (
        f"Bounded unittest mutation sample (untrusted data) {sample}. "
        "A kill shows assertion sensitivity only. Investigate survivors and inconclusive "
        "results independently. The sample proves neither defects nor correctness. "
        "Keep the approved scope and review requirements. "
    )


def follow(
    log: ChatLog,
    store: Path,
    board: Board,
    command: Next,
    token: str,
    *,
    checked: balanced.CheckedGroup | None = None,
) -> tuple[Pending, str]:
    attempt = selected(board, command.token)
    job = attempt.job
    assert job.code and attempt.test
    step = attempt.next_step()
    if step not in ("repair", "review"):
        raise ValueError("No message is ready for this revision.")
    role = board.review_role(job) if step == "review" else job.code.author
    local = step == "repair" and board.local_author(job)
    if local:
        recipient = job.thread
        if not recipient or not checked:
            raise ValueError("Verify the scoped coordinator author turn.")
        # A local exact replacement has no author turn. Its first repair
        # uses the same optional baseline as a fresh coordinator assignment.
        before = board.last_turns.get(recipient)
    else:
        thread = next((t for t in command.threads if t.id == board.members.get(role)), None)
        if not thread or thread.status != "idle":
            raise ValueError("Wait for the intended employee to be available.")
        if command.group and thread.turn != board.last_turns.get(thread.id):
            raise ValueError("Record the latest employee activity before continuing.")
        recipient, before = thread.id, thread.turn
    if step == "repair" and (role != job.role or recipient != job.thread):
        raise ValueError("A repair requires the original author and chat.")
    check_mutations = _mutation_checks(board, command.token)
    rev = checked.revisions[command.token] if checked else _revision(log, store, attempt)
    outcome: dict[str, object] = {"status": attempt.test.state, "tests": attempt.test.tests}
    compact = False
    actionable = False
    prefix = ""
    if step == "repair":
        if attempt.late_failure:
            outcome = {"status": "failed", "tests": attempt.late_failure.tests}
        review = None if attempt.late_failure else rev.review
        if review and command.group:
            grant = board.grants[command.group].grant
            if grant and grant.decision:
                from alveo.orchestration.review_context import locations

                review = locations(review)
        data = chat_code.repair_prompt(
            rev.objective,
            rev.files,
            rev.scope,
            rev.changes,
            outcome,
            review,
        )
    else:
        legacy_plan = checked and checked.milestone and "introductions" not in checked.milestone
        if command.group and not legacy_plan:
            retry = board.reassessments.get(command.token)
            if retry and before != retry:
                raise ValueError("Reconcile activity after the incomplete review.")
            compact = not retry and chat_strategy.focused_review(
                board,
                command.group,
                rev.objective,
                rev.scope,
                rev.files,
                rev.changes,
                revisions=checked.revisions if checked else None,
            )
            prefix = chat_strategy.introduction(board, role)
            if not compact:
                prefix += chat_strategy.full_review(rev.objective, rev.files, rev.changes)
            if retry:
                prefix += (
                    "Reassessment after an incomplete review. Rebuild context from the supplied "
                    "objective, original files, changes and passing test summary. Identify which "
                    "assertions test each boundary and what remains unverified. Review the same "
                    "revision independently. Stop again if evidence is still incomplete. "
                )
            if role == "qa":
                prefix += "For this task act as the independent quality reviewer. "
        if command.group:
            claim = board.grants[command.group]
            actionable = bool(claim.grant and claim.grant.evidence_review)
            public_tests = attempt.test.tests
            if claim.grant and claim.grant.decision:
                from alveo.orchestration.review_context import evidence, guidance

                prefix += guidance(evidence(log, store, board, claim))
            if claim.grant and claim.grant.behavior:
                from alveo.orchestration import behavior_evidence

                plan = behavior_evidence.checked(log, store, board, claim)
                public_tests = plan.example.tests
                if attempt.test.behavior != plan.digest:
                    raise ValueError("Missing verified behavioral check for this revision.")
                prefix += (
                    "Verified behavioral evidence on this revision. "
                    "The following typed assertion passed in isolation: "
                    + plan.example.summary()
                    + ". Missing means absent from the original suite and tested "
                    + ("in this combined run. " if claim.grant.bundle else "separately. ")
                    + "Check the requirement, expected result and boundaries independently. "
                )
                if plan.reserve and command.token in board.reassessments:
                    prefix += (
                        "Verified reserve evidence on this revision. Passed: "
                        + plan.reserve.summary()
                        + ". "
                    )
            if actionable and compact:
                from alveo.providers.runtimes.review_checks import summary

                checks = summary(rev.files, rev.changes, public_tests)
                if checks:
                    prefix += "Verified public checks on this revision: " + checks + ". "
        if check_mutations:
            if attempt.test.mutations is None:
                raise ValueError("Missing the approved mutation sample.")
            prefix += _mutation_summary(attempt.test.mutations)
        data = code_contract.review_prompt(
            rev.objective,
            rev.files,
            rev.changes,
            outcome,
            profile=rev.scope.profile,
            editable=rev.scope.targets,
            compact=compact,
        )
    if command.group:
        group_claim = board.grants[command.group]
        if group_claim.grant and group_claim.grant.required_checks:
            from alveo.orchestration.chat_regression import augment
            from alveo.orchestration.required_checks import checked as required

            for check in required(board, group_claim, group_claim.grant):
                data = augment(data, check["path"], check["suite"])
        if (
            group_claim.grant
            and group_claim.grant.repair_check
            and (
                (
                    step == "repair"
                    and rev.review is not None
                    and rev.review["verdict"] == "request_changes"
                )
                or (job.code.stage == "repair" and job.code.previous in board.reproductions)
            )
        ):
            from alveo.orchestration import checked_repair
            from alveo.orchestration.chat_regression import augment

            _, pinned_suite = checked_repair.checked(board, group_claim, group_claim.grant)
            data = augment(data, checked_repair.PATH, pinned_suite)
    for gate in board.regressions(command.token):
        from alveo.orchestration.chat_regression import augment, suite

        data = augment(data, gate.path, suite(log, gate))
    prompt = prefix + _wrap(
        REVIEWER if step == "review" else role,
        token,
        data,
        job.code.focus,
        compact=compact,
        evidence_review=actionable,
        disputed=step == "repair"
        and rev.review is not None
        and rev.review["verdict"] == "request_changes",
    )
    if isinstance(attempt.late_failure, Probe):
        prompt = "A regression test failed after approval. Repair within scope. " + prompt
    elif attempt.late_failure:
        prompt = "The integration test failed after approval. Repair within scope. " + prompt
    elif step == "repair":
        prompt = _repair_reminder(job, rev, attempt.test.tests) + prompt
    if local:
        prompt = LOCAL_AUTHOR + prompt
    pin = job.code.model_copy(update={"stage": step, "previous": command.token})
    return Pending(
        token=token,
        role=role,
        thread=recipient,
        before=before,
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
    log: ChatLog,
    store: Path,
    board: Board,
    tokens: list[str],
    *,
    checked: balanced.CheckedGroup | None = None,
) -> tuple[dict[str, str], dict[str, str]]:
    attempts = [selected(board, t) for t in tokens]
    if len({a.job.parent for a in attempts}) != len(tokens):
        raise ValueError("Combine distinct task revisions only.")
    revisions = [
        checked.revisions[a.job.token] if checked is not None else _revision(log, store, a)
        for a in attempts
    ]
    for attempt in attempts:
        _mutation_checks(board, attempt.job.token)
        for gate in board.regressions(attempt.job.token):
            from alveo.orchestration.chat_regression import suite

            suite(log, gate)
    if len(revisions) == 1:
        rev = revisions[0]
        return chat_code.combine([(rev.scope, rev.files, rev.changes)])
    # Dependency files were read-only in the child test. Integrate their
    # original, independently reviewed changes exactly once.
    combined = {path: value for r in revisions for path, value in r.changes.items()}
    items: list[tuple[chat_code.Scope, dict[str, str], dict[str, str]]] = []
    for attempt, rev in zip(attempts, revisions, strict=True):
        if attempt.job.code and attempt.job.code.handoff:
            if any(combined.get(path) != value for path, value in rev.files.items()):
                raise ValueError("Verify all read-only milestone dependencies.")
            items.append((rev.scope.model_copy(update={"context": []}), {}, rev.changes))
        else:
            items.append((rev.scope, rev.files, rev.changes))
    return chat_code.combine(items)


def prepare(
    log: ChatLog,
    store: Path,
    board: Board,
    command: Next | Integrate,
    approval: str | None,
) -> dict[str, object] | Run:
    from alveo.providers.runtimes.chat_worktree import path_for

    checked = balanced.continuation(log, store, board, command, approval)
    automatic = checked is not None
    stage: Literal["test", "integrate"] = "test" if isinstance(command, Next) else "integrate"
    tokens = [command.token] if isinstance(command, Next) else command.tokens
    if any(selected(board, t).next_step() != stage for t in tokens):
        raise ValueError("This stage needs current, eligible proposals.")
    files, changes = _bundle(log, store, board, tokens, checked=checked)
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
    preflight(log, pin, automatic=automatic)
    if profile == "project" and _bundle(log, store, board, tokens) != (files, changes):
        raise ValueError("The reviewed project inputs changed.")
    log.append(event.model_dump(mode="json"))
    return Run(event, log.binding, profile, files, changes)


def preflight(log: ChatLog, pin: CodePin, *, automatic: bool) -> None:
    """Check the selected offline runner before spending a reservation."""
    profile = pin.scope.profile
    store = log.location[0]
    if profile == "project":
        if not automatic or not pin.project_inputs:
            raise ValueError("Check the Balanced grant and local project image.")
        adapter = chat_project.review(pin.scope, log.location, pin.project_inputs)
        project_checks.preflight(adapter.settings.image)
    elif profile == "astro":
        if not automatic or not pin.astro_inputs or not web_tools._present():
            raise ValueError("Check the Balanced grant and local pinned Astro image.")
    elif profile != "unittest":
        testbox.preflight(profile, store=store, expected=log.location)
    else:
        testbox.preflight(profile)


@chat_session.stage("checks")
def run_checks(
    log: ChatLog, code: CodePin, postimage: dict[str, str], current: Callable[[], None]
) -> code_contract._Report:
    """Run the pinned profile on exact, privately materialized bytes."""
    root, store = log.project.root, log.location[0]
    profile = code.scope.profile
    if profile == "project":
        if not code.project_inputs:
            raise ValueError("Missing project check approval.")
        settings = chat_project.review(code.scope, log.location, code.project_inputs).settings
        outcome = project_checks.run(
            settings.image, tuple(settings.argv), postimage, current=current
        )
    elif profile == "astro":
        if not code.astro_inputs:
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
    elif profile == "unittest":
        outcome = testbox.run_tests(postimage, profile, current=current)
    else:
        outcome = testbox.run_tests(
            postimage, profile, current=current, store=store, expected=log.location
        )
    report = code_contract._Report.model_validate(outcome)
    if report.status == "passed" and not report.tests:
        raise ValueError("No tests ran.")
    return report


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
    checked = balanced.recheck(log, store, board, group, event) if recheck and group else None
    if recheck and event.profile != _profile(run.profile):
        raise ValueError("Execution profile changed.")
    if recheck:
        _mutation_checks(board, event.tokens[0])
    if recheck and _bundle(log, store, board, event.tokens, checked=checked) != (
        run.files,
        run.changes,
    ):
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
            claim = board.grants.get(board.groups.get(event.tokens[0], ""))
            plan = None
            suite = None
            if claim and claim.grant and claim.grant.behavior:
                from alveo.orchestration import behavior_evidence
                from alveo.orchestration.evidence_suite import bundle

                plan = behavior_evidence.checked(log, store, board, claim)
                if claim.grant.bundle:
                    reserve = plan.reserve if event.tokens[0] in board.reassessments else None
                    suite = bundle(plan, reserve)
        tree = materialize(
            store,
            event.key,
            run.files,
            run.changes,
            profile=run.profile,
            expected_location=log.location,
        )
        current()
        if not code or code.scope.profile != run.profile:
            raise ValueError("Missing or changed test profile.")
        report = run_checks(log, code, suite.overlay(postimage) if suite else postimage, current)
        if suite:
            suite.verify(report)
        elif plan and report.status == "passed":
            assert claim and claim.grant and claim.grant.behavior
            extra = None
            if report.tests != plan.example.tests:
                raise ValueError("Public test count changed.")
            if plan.example.coverage == "missing":
                current()
                isolated = {
                    plan.source: postimage[plan.source],
                    behavior_evidence.TEST_PATH: plan.example.suite(),
                }
                extra = code_contract._Report.model_validate(
                    testbox.run_tests(isolated, "unittest", current=current)
                )
            report = plan.combine(claim.grant.behavior, report, extra)
        if (
            claim
            and claim.grant
            and claim.grant.repair_check
            and code.stage == "repair"
            and code.previous in board.reproductions
            and report.status == "passed"
        ):
            from alveo.orchestration import checked_repair

            module, regression = checked_repair.checked(board, claim, claim.grant)
            checked_repair.run(module, regression, run.changes, current, red=False)
        required_results = {}
        if claim and claim.grant and claim.grant.required_checks:
            from alveo.orchestration import required_checks

            checks = required_checks.checked(board, claim, claim.grant)
            required_results = required_checks.run(checks, run.changes, current)
            report = code_contract._Report(
                status="failed" if "failed" in required_results.values() else report.status,
                tests=report.tests + len(required_results),
            )
        regression_tests: dict[str, int] = {}
        if board.gates:
            from alveo.orchestration.chat_regression import retest

            report, regression_tests = retest(log, board, event.tokens, current, report)
        probes = None
        if (
            event.stage == "test"
            and report.status == "passed"
            and _mutation_checks(board, event.tokens[0])
        ):
            probes = mutations.probe(run.files, run.changes, tests=report.tests, current=current)
            _verify_mutations(run.files, run.changes, probes)
        patch = None
        pin = None
        with chat_history(root, store) as log:
            verify(tree, postimage, profile=run.profile)
            board = _current(log, store, run)
            if event.stage == "integrate" and report.status == "passed":
                patch = code_contract.make_patch(run.files, run.changes, profile=run.profile)
                pin = hashlib.sha256(patch).hexdigest()
                publish_packet(store, pin, patch, expected_location=log.location)
            final = event.model_copy(
                update={
                    "state": report.status,
                    "tests": report.tests,
                    "patch_sha256": pin,
                    "behavior": plan.digest if plan and report.status == "passed" else None,
                    "bundle": suite.digest if suite and report.status == "passed" else None,
                    "required_results": required_results,
                    "regression_tests": regression_tests,
                    "mutations": probes,
                }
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
