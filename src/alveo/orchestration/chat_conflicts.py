"""Read-only comparison of a pending private patch and owner edits."""

from difflib import SequenceMatcher

from alveo.bootstrap._workspace_store import _store_dir
from alveo.orchestration import chat_accept, chat_delivery
from alveo.orchestration.chat_events import ChatLog
from alveo.orchestration.chat_protocol import Board, Execution
from alveo.providers.runtimes import chat_code, chat_worktree, code_contract


class _Ambiguous(ValueError):
    def __init__(self, count: int) -> None:
        self.count = count


def _lines(text: str) -> list[str]:
    lines = text.splitlines(keepends=True)
    if len(lines) > 1024 or any(
        line.lstrip().startswith(("<<<<<<<", "|||||||", "=======", ">>>>>>>")) for line in lines
    ):
        raise ValueError
    return lines


def _merge(base: str, current: str, proposed: str) -> str:
    """Combine separated hunks in base coordinates, preserving line endings."""
    original = _lines(base)
    edits = []
    for text in (current, proposed):
        lines = _lines(text)
        matcher = SequenceMatcher(None, original, lines, autojunk=False)
        shared = set(original).intersection(lines)
        for tag, start, end, left, right in matcher.get_opcodes():
            if tag != "equal":
                # Don't infer the intended occurrence of a repeated or moved line.
                if not shared.isdisjoint(original[start:end] + lines[left:right]):
                    raise ValueError
                edits.append((start, end, lines[left:right]))
    merged: list[str] = []
    cursor = 0
    for index, (start, end, replacement) in enumerate(sorted(edits)):
        if index and start <= cursor:
            raise ValueError
        merged.extend(original[cursor:start])
        merged.extend(replacement)
        cursor = end
    return "".join(merged + original[cursor:])


def _candidate(log: ChatLog, board: Board, event: Execution) -> dict[str, bytes]:
    """Return only overlapping file candidates. Never pass these to an acceptance plan."""
    if chat_accept.application_state(log, event) != "pending":
        raise ValueError
    jobs = chat_accept._reviewed_jobs(log, board, event)
    if len({a.job.parent for a in jobs}) != len(jobs):
        raise ValueError
    store = log.location[0]
    base = chat_worktree.path_for(store, event.key).parent / "base"
    revisions = []
    for attempt in jobs:
        objective = chat_delivery._brief(log, store, attempt.job)
        assert attempt.job.code
        scope = attempt.job.code.scope
        scope.check_paths()
        with _store_dir(base) as fd:
            files = code_contract.read_sources(
                fd, (*scope.editable, *scope.context), tuple(scope.create), profile=scope.profile
            )
        revisions.append(chat_delivery._read_revision(log, store, attempt, objective, files))
    original, changes = chat_code.combine([(r.scope, r.files, r.changes) for r in revisions])
    profile = revisions[0].scope.profile
    chat_accept._verify_bundle(log, event, original, changes, profile)
    scope = chat_code.Scope(
        profile=profile,
        editable=[name for r in revisions for name in r.scope.editable],
        create=[name for r in revisions for name in r.scope.create],
        context=list(dict.fromkeys(name for r in revisions for name in r.scope.context)),
    )
    current = chat_code.snapshot(log.project.root, scope)
    overlaps = {path for path in original if original[path] != current[path]}
    if not overlaps or not overlaps <= changes.keys():
        raise ValueError
    try:
        merged = {path: _merge(original[path], current[path], changes[path]) for path in overlaps}
        code_contract.make_patch(current, changes | merged, profile=profile)
    except ValueError:
        raise _Ambiguous(len(overlaps)) from None
    if current != chat_code.snapshot(log.project.root, scope):
        raise ValueError
    return {path: text.encode() for path, text in merged.items()}


def conflict_report(log: ChatLog, board: Board, event: Execution) -> dict[str, object]:
    """Summarize a stale integration without disclosing any inputs or changing its state."""
    try:
        merged = _candidate(log, board, event)
    except _Ambiguous as error:
        return {"decision": "manual-review", "overlapping_files": error.count}
    except (OSError, ValueError):
        return {"decision": "unavailable", "overlapping_files": 0}
    return {"decision": "needs-retest", "overlapping_files": len(merged)}
