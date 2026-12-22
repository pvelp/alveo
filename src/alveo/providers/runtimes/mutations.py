"""Sample edited Python expressions for isolated unittest sensitivity checks."""

import ast
import warnings
from collections.abc import Callable, Iterator
from itertools import islice
from typing import Literal

from pydantic import Field, field_validator

from alveo.config.models import ConfigModel

from . import code_contract, testbox

LIMIT = 3
type Operator = Literal["comparison", "boolean", "arithmetic"]
_REPLACE: dict[bytes, tuple[Operator, bytes]] = {
    b"<": ("comparison", b"<="),
    b"<=": ("comparison", b"<"),
    b">": ("comparison", b">="),
    b">=": ("comparison", b">"),
    b"==": ("comparison", b"!="),
    b"!=": ("comparison", b"=="),
    b"and": ("boolean", b"or"),
    b"or": ("boolean", b"and"),
    b"+": ("arithmetic", b"-"),
    b"-": ("arithmetic", b"+"),
}


class Site(ConfigModel):
    path: str
    line: int = Field(ge=1)
    operator: Operator

    @field_validator("path")
    @classmethod
    def production_path(cls, value: str) -> str:
        if not code_contract.source_candidate(value, "unittest"):
            raise ValueError("Select an edited source module.")
        return value


class MutationProbe(Site):
    outcome: Literal["killed", "survived", "inconclusive"]

    def site(self) -> Site:
        return Site(path=self.path, line=self.line, operator=self.operator)


def grade(
    site: Site, *, tests: int, observation: dict[str, object], assertion_only: bool = False
) -> MutationProbe:
    """Compare a recorded observation with the count from a passing baseline.

    Require a runner-confirmed assertion failure. Aggregate counts alone
    cannot distinguish failed assertions from errors or skipped tests.
    """
    baseline = code_contract._Report(status="passed", tests=tests)
    result = code_contract._Report.model_validate(observation)
    if not baseline.tests or (result.status == "passed" and not result.tests):
        raise ValueError("A passing run requires at least one test.")
    if type(assertion_only) is not bool or (assertion_only and result.status != "failed"):
        raise ValueError("Inconsistent assertion evidence.")
    if result.tests != baseline.tests or (result.status == "failed" and not assertion_only):
        return MutationProbe(**site.model_dump(), outcome="inconclusive")
    return MutationProbe(
        **site.model_dump(), outcome="killed" if result.status == "failed" else "survived"
    )


def _expressions(text: str) -> Iterator[tuple[str, ast.expr, ast.expr]]:
    # Parse text as data. Never import the module or use its declared codec.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            left, right = node.left, node.comparators[0]
        elif isinstance(node, ast.BoolOp) and len(node.values) == 2:
            left, right = node.values
        elif isinstance(node, ast.BinOp):
            left, right = node.left, node.right
        else:
            continue
        # Bound the cost of comparing nested expressions on untrusted inputs.
        if next(islice(ast.walk(node), 128, None), None) is None:
            yield ast.dump(node), left, right


def _sample(files: dict[str, str], changes: dict[str, str]) -> Iterator[tuple[Site, str]]:
    code_contract._snapshot(files, tuple(changes))
    code_contract._contents(changes)
    remaining = LIMIT
    for path, text in sorted(changes.items()):
        if not code_contract.source_candidate(path, "unittest"):
            continue
        try:
            # Conservative on moved or repeated expressions and formatting-only edits.
            known = {key for key, _, _ in _expressions(files.get(path, ""))}
            expressions = sorted(_expressions(text), key=lambda item: item[1].lineno)
        except (SyntaxError, RecursionError, ValueError):
            continue
        lines = text.encode().splitlines(keepends=True)
        last = 0
        for key, left, right in expressions:
            number = left.lineno
            if key in known or number == last or number != right.end_lineno:
                continue
            if left.end_col_offset is None:
                continue
            # AST columns count UTF-8 bytes. Edit only a single unambiguous infix token.
            line = lines[number - 1]
            gap = line[left.end_col_offset : right.col_offset]
            token = gap.strip()
            if token not in _REPLACE:
                continue
            operator, replacement = _REPLACE[token]
            start = left.end_col_offset + gap.index(token)
            mutant = lines.copy()
            mutant[number - 1] = line[:start] + replacement + line[start + len(token) :]
            yield Site(path=path, line=number, operator=operator), b"".join(mutant).decode()
            last = number
            remaining -= 1
            if not remaining:
                return


def sites(files: dict[str, str], changes: dict[str, str]) -> list[Site]:
    """Reconstruct the ordered sample for a preview or a replay check."""
    return [site for site, _ in _sample(files, changes)]


def profile_identity() -> str:
    return testbox.probe_identity()


def probe(
    files: dict[str, str],
    changes: dict[str, str],
    *,
    tests: int,
    current: Callable[[], None],
) -> list[MutationProbe]:
    """The coordinator owns opt-in, a passed baseline and the live execution claim."""
    if not code_contract._Report(status="passed", tests=tests).tests:
        raise ValueError("A passing run requires at least one test.")
    postimage = files | changes
    results = []
    for site, mutant in _sample(files, changes):
        observation, assertion_only = testbox.run_probe(
            postimage | {site.path: mutant}, current=current
        )
        results.append(
            grade(site, tests=tests, observation=observation, assertion_only=assertion_only)
        )
    return results
