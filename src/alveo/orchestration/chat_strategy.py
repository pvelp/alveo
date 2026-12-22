"""Conservative prompt selection. No strategy can alter permissions or test gates."""

from __future__ import annotations

import ast
import math
import re
import unicodedata
import warnings
from typing import TYPE_CHECKING

from alveo.orchestration.chat_protocol import Board
from alveo.providers.runtimes.chat_code import Scope
from alveo.providers.runtimes.code_contract import source_candidate, test_paths
from alveo.registry.catalog import load_builtin_catalog

if TYPE_CHECKING:
    from alveo.orchestration.chat_delivery import Revision

# This heuristic only chooses instructions. It is not a security boundary.
_ACCESS = re.compile(
    r"auth|credential|secret|password|token|session|permission|access.control|privilege|"
    r"login|sign.?in|admin|access|cookie|oauth|csrf|cors|passwd|api.key|bearer|private.key|"
    r"админ|вход|пользовател|парол|авторизац|доступ",
    re.IGNORECASE,
)
_MONEY = re.compile(r"checkout|invoice|billing|payment|оплат|платеж", re.IGNORECASE)
_PROTECTED = re.compile(
    r"(?<![a-z])(?:acl|rbac|pii|gdpr)(?![a-z])|personal[ _-]*data|"
    r"privacy|consent|entitlement|персональн\w* данн",
    re.IGNORECASE,
)
_SENSITIVE = re.compile(
    rf"{_ACCESS.pattern}|{_MONEY.pattern}|localstorage|innerhtml|account|sudo|root.user|"
    r"crypto|security|migrat|deploy|publish|database|sql|subprocess|"
    r"public[ _-]+(?:api|interface|contract)|network|__import__|webhook|httpx|"
    r"socket|requests\.|urllib|fetch\(|https?://|\b(?:exec|eval|open|os|sys|shutil|"
    r"pickle|pathlib|require|process|delete|drop|chmod|shell)\b|"
    r"безопасност|миграц|удалени",
    re.IGNORECASE,
)
_GENERIC = frozenset(
    "please it this that do fix change update something everything improve the bug issue maybe "
    "пожалуйста это всё все исправь сделай поправь улучши ошибку что нибудь".split()
)


def select(
    objective: bytes, scope: Scope, files: dict[str, str], changes: dict[str, str] | None = None
) -> dict[str, str]:
    """Only one existing module plus a test qualifies. Check both sides of a change."""
    names = (*scope.editable, *scope.context)
    tests = set(test_paths(names, scope.profile))
    if (
        scope.profile not in ("unittest", "web")
        or scope.create
        or len(names) != 2
        or set(names) != files.keys()
        or len(tests) != 1
        or not set(scope.editable).difference(tests)
    ):
        return {"path": "full", "reason": "scope"}
    if changes and tests.intersection(changes):
        return {"path": "full", "reason": "changed-test"}
    contents = [*files.values(), *(changes or {}).values()]
    words = re.findall(r"\w+", objective.decode().casefold())
    if (
        len(words) < 2
        or not set(words).difference(_GENERIC)
        or any(not content.strip() for content in contents)
        or len(objective) > 1024
        or sum(len(s.encode()) for s in contents) > 8192
    ):
        return {"path": "full", "reason": "size-or-uncertainty"}
    if any(
        _SENSITIVE.search(unicodedata.normalize("NFKC", s))
        for s in [objective.decode(), *names, *contents]
    ):
        return {"path": "full", "reason": "risk-signal"}
    return {"path": "light", "reason": "isolated-change"}


def introduction(board: Board, role: str, *, before_group: str | None = None) -> str:
    """Attached chats have no ALVEO greeting. Initialize with the first real job."""
    if any(
        row["role"] == role
        and row["thread"] == board.members.get(role)
        and (not before_group or board.groups.get(str(row["token"])) != before_group)
        and row["state"] not in ("not-sent", "cancelled", "failed")
        for row in board.results
    ):
        return ""
    mission = next(
        member.mission
        for member in load_builtin_catalog().roles
        if member.identity.id == role and member.identity.namespace == "alveo"
    )
    return f"{mission} Keep this role for future turns. The owner can ask you directly. "


FULL_REVIEW = (
    "Full review. Trace changed data through every affected file. Check failure paths, "
    "permissions, compatibility, test integrity and any prior finding. "
)


def full_review(objective: bytes, files: dict[str, str], changes: dict[str, str]) -> str:
    """Provide concrete review steps without echoing any untrusted input."""
    inputs = (objective.decode(), *files, *files.values(), *changes, *changes.values())
    signals = [unicodedata.normalize("NFKC", text) for text in inputs]
    guidance = FULL_REVIEW
    if any(_ACCESS.search(text) for text in signals):
        guidance += (
            "Trace allowed and denied cases against the stated policy. Check missing, "
            "unknown and differently cased identities where applicable. Distinguish "
            "assertions from manual reasoning. Never claim an unexecuted test passed. "
        )
    if any(_MONEY.search(text) for text in signals):
        guidance += (
            "Check units, rounding and limit boundaries. Trace the effect of duplicate "
            "requests if the change moves money. "
        )
    return guidance


def _known_operands(fn: ast.FunctionDef) -> bool:
    """Only direct calls may reference a builtin. Require definite local inputs."""
    args = (*fn.args.posonlyargs, *fn.args.args)
    for annotation in (fn.returns, *(arg.annotation for arg in args)):
        if annotation and (
            not isinstance(annotation, ast.Name) or annotation.id not in {"int", "float", "bool"}
        ):
            return False
    known = {arg.arg for arg in args}
    for statement in fn.body:
        nodes = list(ast.walk(statement))
        callees = {node.func for node in nodes if isinstance(node, ast.Call)}
        for node in nodes:
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                if node.id not in known and node not in callees:
                    return False
            if isinstance(node, ast.AugAssign):
                if not isinstance(node.target, ast.Name) or node.target.id not in known:
                    return False
        # A conditional assignment alone cannot establish a value on every path.
        if isinstance(statement, ast.Assign):
            known.update(target.id for target in statement.targets if isinstance(target, ast.Name))
    return True


def _uncertain_arithmetic(node: ast.AST) -> bool:
    """Keep lossy, indirect and potentially undefined operations in full review."""
    if isinstance(node, (ast.BinOp, ast.AugAssign)):
        if isinstance(node.op, (ast.FloorDiv, ast.Mod)):
            divisor = node.right if isinstance(node, ast.BinOp) else node.value
            return not (
                isinstance(divisor, ast.Constant)
                and type(divisor.value) is int
                and divisor.value > 0
            )
        return not isinstance(node.op, (ast.Add, ast.Sub, ast.Mult))
    return isinstance(node, (ast.In, ast.NotIn, ast.Is, ast.IsNot, ast.Invert))


def _simple_signature(source: str, *, evidence_review: bool) -> tuple[str, str, str | None] | None:
    """Bound the shape of one arithmetic function. Never import project code."""
    if len(source.encode()) > 8192:
        return None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", SyntaxWarning)
            (fn,) = ast.parse(source).body
    except (ValueError, SyntaxError, SyntaxWarning, RecursionError):
        return None
    if not isinstance(fn, ast.FunctionDef) or fn.decorator_list or fn.type_params:
        return None
    if fn.args.vararg or fn.args.kwarg or fn.args.kwonlyargs or fn.args.defaults:
        return None
    nodes = list(ast.walk(fn))
    if len(nodes) > 160 or not any(isinstance(n, ast.Return) for n in nodes):
        return None
    if evidence_review and (
        not isinstance(fn.body[-1], ast.Return) or any(map(_uncertain_arithmetic, nodes))
    ):
        return None
    # Python binds locals across the entire function, including after a call.
    bound = {fn.name, *(arg.arg for arg in (*fn.args.posonlyargs, *fn.args.args))}
    bound.update(n.id for n in nodes if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store))
    branches = statements = 0
    for node in nodes:
        if node is fn:
            continue
        if isinstance(node, ast.stmt):
            if not isinstance(node, (ast.Assign, ast.AugAssign, ast.If, ast.Return)):
                return None
            statements += 1
        if isinstance(node, (ast.Pow, ast.LShift, ast.RShift)):
            return None
        if isinstance(node, ast.Return) and node.value is None:
            return None
        if isinstance(node, ast.Constant) and not (
            isinstance(node.value, int)
            or isinstance(node.value, float)
            and math.isfinite(node.value)
        ):
            return None
        if isinstance(node, ast.Call):
            if (
                not isinstance(node.func, ast.Name)
                or node.func.id not in {"abs", "min", "max", "int", "bool", "round"}
                or node.func.id in bound
                or node.keywords
            ):
                return None
        elif isinstance(node, ast.expr) and not isinstance(
            node,
            (ast.BinOp, ast.UnaryOp, ast.Compare, ast.BoolOp, ast.IfExp, ast.Name, ast.Constant),
        ):
            return None
        if isinstance(node, (ast.If, ast.IfExp)):
            branches += 1
        if isinstance(node, ast.BoolOp):
            branches += len(node.values) - 1
        if isinstance(node, ast.Compare):
            branches += len(node.ops) - 1
    if branches > 2 or statements > 12 or not _known_operands(fn):
        return None
    return fn.name, ast.dump(fn.args), ast.dump(fn.returns) if fn.returns else None


def simple_change(
    scope: Scope, files: dict[str, str], changes: dict[str, str], *, evidence_review: bool = False
) -> bool:
    """Unrecognized languages or interfaces retain the full independent review."""
    if scope.profile != "unittest" or len(scope.editable) != 1:
        return False
    source = scope.editable[0]
    if source not in files or changes.keys() != {source}:
        return False
    original = _simple_signature(files[source], evidence_review=evidence_review)
    return original is not None and original == _simple_signature(
        changes[source], evidence_review=evidence_review
    )


def focused_review(
    board: Board,
    group: str,
    objective: bytes,
    scope: Scope,
    files: dict[str, str],
    changes: dict[str, str],
    *,
    revisions: dict[str, Revision] | None = None,
) -> bool:
    """Only focus an isolated, tested change when the full wave is low risk."""
    claim = board.grants[group]
    assert claim.grant
    if claim.grant.itinerary or claim.supersedes:
        return False
    if not revisions or revisions.keys() != {job.token for job in claim.pending}:
        return False
    seen: set[str] = set()
    found = False
    for job in claim.pending:
        revision = revisions[job.token]
        attempt = board.attempts.get(job.token)
        if (
            not job.code
            or job.code.failure
            or job.code.handoff
            or job.token in board.repairs
            or job.token in board.reassessments
            or not attempt
            or not attempt.test
            or not attempt.test.tests
            or attempt.test.state != "passed"
            or attempt.next_step() not in ("review", "integrate")
            or seen.intersection(revision.files)
        ):
            return False
        seen.update(revision.files)
        route = select(revision.objective, revision.scope, revision.files, revision.changes)
        if claim.grant.evidence_review and any(
            _PROTECTED.search(unicodedata.normalize("NFKC", text))
            for text in (
                revision.objective.decode(),
                *revision.files,
                *revision.files.values(),
                *revision.changes.values(),
            )
        ):
            return False
        if not local_author_eligible(route["path"], revision.scope) or not simple_change(
            revision.scope,
            revision.files,
            revision.changes,
            evidence_review=claim.grant.evidence_review,
        ):
            return False
        if (revision.objective, revision.scope, revision.files, revision.changes) == (
            objective,
            scope,
            files,
            changes,
        ):
            found = True
    return found


def local_author_eligible(path: str, scope: Scope) -> bool:
    """Narrow a light recommendation to a single source with immutable tests."""
    return (
        path == "light"
        and not scope.create
        and len(scope.editable) == len(scope.context) == 1
        and source_candidate(scope.editable[0], scope.profile)
        and bool(test_paths(tuple(scope.context), scope.profile))
    )


def exact_edit(
    objective: bytes, scope: Scope, files: dict[str, str]
) -> tuple[dict[str, object], str] | None:
    """Prepare a unique whole-line replacement. Keep indentation and line endings."""
    import json

    from alveo.providers.runtimes.code_contract import parse_change

    if not local_author_eligible(select(objective, scope, files)["path"], scope):
        return None
    request = objective.decode().removesuffix("\n").removesuffix("\r")
    if not request.isprintable():
        return None
    match = re.fullmatch(
        r"Replace `([^`]+)` with `([^`]+)` in `([^`]+)`\.?", request, re.IGNORECASE
    ) or re.fullmatch(r"Замени `([^`]+)` на `([^`]+)` в `([^`]+)`\.?", request, re.IGNORECASE)
    if not match:
        return None
    old, new, path = match.groups()
    if path != scope.editable[0] or old == new or old.strip() != old or new.strip() != new:
        return None
    # Python accepts bare CR and JavaScript also recognizes Unicode line
    # separators. A hidden duplicate must never look like a unique match.
    if re.search(r"\r(?!\n)|[\v\f\x1c-\x1e\x85\u2028\u2029]", files[path]):
        return None
    lines = files[path].split("\n")
    matches = [i for i, line in enumerate(lines) if line.removesuffix("\r").lstrip(" \t") == old]
    if len(matches) != 1:
        return None
    index = matches[0]
    before = lines[index].removesuffix("\r")
    after = before.removesuffix(old) + new
    lines[index] = after + lines[index][len(before) :]
    content = "\n".join(lines)
    if select(objective, scope, files, {path: content})["path"] != "light":
        return None
    body = json.dumps(
        {"files": [{"path": path, "content": content}], "test": scope.profile}, ensure_ascii=False
    )
    try:
        parse_change(body, files, scope.targets, scope.profile)
    except ValueError:
        return None
    return {"path": path, "line": index + 1, "before": before, "after": after}, body
