"""Derive one requirement example from a bounded pre-proposal unittest snapshot."""

import ast
import re
import sys
import warnings
from dataclasses import dataclass
from typing import Literal

from . import code_contract

# Keep bool distinct from int even in lookup keys (True == 1 in Python).
type Arguments = tuple[int, ...]
_NAME = r"[A-Za-z][A-Za-z0-9_]{0,63}"
_LITERAL = r"(?:True|False|0|-?[1-9][0-9]{0,18})"
_UNSUPPORTED = "Select one explicit literal example or a supported reviewed fixed adjustment."


@dataclass(frozen=True)
class Example:
    module: str
    function: str
    args: Arguments
    expected: int
    provenance: str
    tests: int
    coverage: Literal["covered", "missing"]

    def _call(self) -> str:
        return f"{self.function}({', '.join(map(repr, self.args))})"

    def summary(self) -> str:
        return f"{self._call()} -> {self.expected} ({self.coverage}, {self.provenance})"

    def suite(self) -> str:
        if self.coverage != "missing":
            raise ValueError("The public suite already covers this example.")
        return (
            f"import unittest\nfrom {self.module} import {self.function}\n\n"
            "class Requirement(unittest.TestCase):\n"
            "    def test_example(self):\n"
            f"        value = {self._call()}\n"
            f"        self.assertIs(type(value), {type(self.expected).__name__})\n"
            f"        self.assertEqual(value, {self.expected})\n"
        )


def _parse(text: str) -> list[ast.stmt]:
    # Never load the project's codec, import it or call its functions.
    if any(re.match(r"\s*#.*coding[:=]", line) for line in text.splitlines()[:2]):
        raise ValueError
    with warnings.catch_warnings():
        warnings.simplefilter("error", SyntaxWarning)
        return ast.parse(text).body


def _signature(node: ast.stmt, *, allow_empty: bool = False) -> tuple[str, ...]:
    if not isinstance(node, ast.FunctionDef) or node.decorator_list or node.type_params:
        raise ValueError
    args = node.args
    if args.vararg or args.kwarg or args.kwonlyargs or args.posonlyargs or args.defaults:
        raise ValueError
    for annotation in (node.returns, *(arg.annotation for arg in args.args)):
        if annotation and ast.unparse(annotation) not in {"int", "bool", "None"}:
            raise ValueError
    names = tuple(arg.arg for arg in args.args)
    if (not names and not allow_empty) or len(names) > 8 or len(set(names)) != len(names):
        raise ValueError
    return names


def _literal(value: ast.expr) -> int:
    match value:
        case ast.Constant(value=n) if isinstance(n, int):
            result: int = n
        case ast.UnaryOp(op=ast.USub(), operand=ast.Constant(value=n)) if type(n) is int:
            result = -n
        case _:
            raise ValueError
    if not -(2**63) <= result < 2**63:
        raise ValueError
    return result


def _inputs(call: ast.expr, function: str, arity: int) -> Arguments:
    if (
        not isinstance(call, ast.Call)
        or not isinstance(call.func, ast.Name)
        or call.func.id != function
        or call.keywords
    ):
        raise ValueError
    args = call.args
    if len(args) == 1 and isinstance(args[0], ast.Starred) and isinstance(args[0].value, ast.Tuple):
        args = args[0].value.elts
    if len(args) != arity:
        raise ValueError
    return tuple(map(_literal, args))


def _assertion(method: ast.FunctionDef, function: str, arity: int) -> tuple[Arguments, int]:
    if not method.name.startswith("test") or _signature(method) != ("self",):
        raise ValueError
    *setup, last = method.body
    if (
        not isinstance(last, ast.Expr)
        or not isinstance(last.value, ast.Call)
        or ast.unparse(last.value.func) != "self.assertEqual"
        or last.value.keywords
    ):
        raise ValueError
    actual, expected = last.value.args
    result = _literal(expected)
    if setup:
        assignment, *guards = setup
        if not isinstance(assignment, ast.Assign) or not isinstance(actual, ast.Name):
            raise ValueError
        name = actual.id
        if (
            name in {"self", function, "type", "int", "bool"}
            or [ast.unparse(t) for t in assignment.targets] != [name]
            or (
                guards
                and [ast.unparse(g) for g in guards]
                != [f"self.assertIs(type({name}), {type(result).__name__})"]
            )
        ):
            raise ValueError
        actual = assignment.value
    return _inputs(actual, function, arity), result


@dataclass(frozen=True)
class _Assertion:
    args: Arguments
    expected: int
    location: str
    typed: bool


def _public(
    files: dict[str, str], source: str, function: str, arity: int
) -> tuple[dict[str, _Assertion], int]:
    rows: dict[str, _Assertion] = {}
    count = 0
    for path in sorted(files.keys() - {source}):
        if not re.fullmatch(r"test\w{0,60}\.py", path, re.ASCII):
            raise ValueError
        first, second, cls = _parse(files[path])
        imports = {"import unittest", f"from {source[:-3]} import {function}"}
        if (
            {ast.unparse(first), ast.unparse(second)} != imports
            or not isinstance(cls, ast.ClassDef)
            or cls.decorator_list
            or cls.keywords
            or cls.type_params
            or cls.name in {function, "unittest", "int", "bool", "type"}
            or [ast.unparse(b) for b in cls.bases] != ["unittest.TestCase"]
        ):
            raise ValueError
        methods: set[str] = set()
        for method in cls.body:
            if not isinstance(method, ast.FunctionDef) or method.name in methods:
                raise ValueError
            methods.add(method.name)
            args, expected = _assertion(method, function, arity)
            key = repr(args)
            if key in rows and repr(rows[key].expected) != repr(expected):
                raise _Conflict
            typed = len(method.body) == 3
            if key not in rows or typed:
                rows[key] = _Assertion(args, expected, f"{path}:{method.lineno}", typed)
            count += 1
    if not count:
        raise ValueError
    return rows, count


class _Conflict(ValueError):
    pass


def _adjustment(
    objective: str,
    decision: str,
    params: tuple[str, ...],
    rows: dict[str, _Assertion],
    function: str,
    reserve: bool,
    distinct: bool,
) -> tuple[Arguments, int, str]:
    fact = re.fullmatch(
        rf"[Tt]he agreed ({_NAME}) ({_NAME}) (discount|rebate|fee|bonus) "
        rf"is ([1-9][0-9]{{0,18}}) ({_NAME}) per ({_NAME})\.",
        decision,
    )
    if not fact:
        raise ValueError
    name, flag, kind, amount, unit, basis = fact.groups()
    decrease = kind in {"discount", "rebate"}
    action = "Subtract" if decrease else "Add"
    delta = -int(amount) if decrease else int(amount)
    rule = re.fullmatch(
        rf"(?:Activate|Apply) the earlier {name} {flag} {kind} when {flag} is true\. "
        rf"{action} the agreed fixed amount once(?: from the {basis} {_NAME}|"
        rf"(?P<cap> before the cap)(?:, additive to any (?P<other>{_NAME}) discount)?)?\."
        rf"(?: (?P<inactive>{_NAME}) stays inactive\.)?"
        rf"(?: (?P<quantity>{_NAME}) are nonnegative integers\. Flags are booleans\. "
        rf"Return nonnegative integer {unit}, preserving other rules and the signature\.)?",
        objective,
    )
    if not rule or (not decrease and " from the " in objective):
        raise ValueError
    index = params.index(flag)
    for extra in (rule["other"], rule["inactive"]):
        if extra and (extra.lower() not in params or extra.lower() == flag):
            raise ValueError
    ceiling = max(row.expected for row in rows.values())
    candidates = []
    boundaries = []
    for row in rows.values():
        if type(row.args[index]) is not bool or type(row.expected) is not int:
            raise ValueError
        if rule["quantity"]:
            position = params.index(rule["quantity"].lower())
            for i, value in enumerate(row.args):
                if i == position:
                    if type(value) is not int or value < 0:
                        raise ValueError
                elif type(value) is not bool:
                    raise ValueError
        # A capped value hides its pre-cap amount. A floor could erase the difference.
        expected = row.expected + delta
        if row.args[index] or expected >= 2**63:
            continue
        # A nonnegative return and a fixed discount also imply a floor at zero.
        # This can check clamping, but cannot establish the discount amount.
        boundary = reserve and rule["quantity"] and decrease and row.expected == 0
        if boundary:
            expected = 0
        elif min(row.expected, expected) <= 0:
            continue
        if rule["cap"] and max(row.expected, expected) >= ceiling:
            continue
        args = (*row.args[:index], True, *row.args[index + 1 :])
        public = rows.get(repr(args))
        if public and public.expected != expected:
            raise _Conflict
        origin = f"{row.location} {function}({', '.join(map(repr, row.args))}) -> {row.expected}"
        if boundary:
            boundaries.append((args, expected, f"nonnegative floor from {origin}"))
        else:
            candidates.append((args, expected, f"decision {delta:+d} from {origin}"))

    def coverage_rank(item: tuple[Arguments, int, str]) -> int:
        present = rows.get(repr(item[0]))
        return 0 if present is None else 1 + int(present.typed)

    first = min(candidates, key=coverage_rank)
    if not reserve:
        return first
    # Older grants commit to the original interior-first ordering. An
    # opted-in reserve must check a different branch of this same rule.
    for candidate in boundaries if distinct else [*candidates, *boundaries]:
        if candidate != first and coverage_rank(candidate) == 0:
            return candidate
    raise ValueError


def _source(
    files: dict[str, str], source: str, *, allow_empty: bool = False
) -> tuple[ast.FunctionDef, tuple[str, ...]]:
    if (
        source not in files
        or not re.fullmatch(rf"{_NAME}\.py", source)
        or source[:-3] in sys.stdlib_module_names
        or not code_contract.source_candidate(source, "unittest")
    ):
        raise ValueError
    code_contract._snapshot(files, (source,))
    (node,) = _parse(files[source])
    if not isinstance(node, ast.FunctionDef):
        raise ValueError
    function = node.name
    params = _signature(node, allow_empty=allow_empty)
    if not all(re.fullmatch(_NAME, n) for n in (function, *params)) or function in {
        "unittest",
        "self",
        "type",
        "bool",
        "int",
        "value",
        "Requirement",
    }:
        raise ValueError
    return node, params


def derive(
    objective: str,
    decision: str | None,
    files: dict[str, str],
    source: str,
    *,
    reserve: bool = False,
    distinct: bool = False,
) -> Example:
    """Reject unsupported shapes rather than infer a gap from an incomplete scan."""
    try:
        if len(objective) > 4096 or (decision is not None and len(decision) > 512):
            raise ValueError
        node, params = _source(files, source)
        function = node.name
        rows, tests = _public(files, source, function, len(params))
        # Match complete instructions, allowing only known non-behavioral clauses.
        objective = objective.strip()
        if decision:
            scope = re.match(rf"[Tt]he agreed ({_NAME}) ", decision)
            if scope:
                objective = re.sub(rf"^{_NAME} {scope[1]} revision [0-9]+\. ", "", objective)
        objective = objective.removeprefix(f"Update {function}({', '.join(params)}) in {source}. ")
        for constraint in (
            "Stop after this task.",
            "Standard library only.",
            "The host checks additional cases.",
            "Tests are read-only.",
            f"Only edit {source}.",
        ):
            objective = objective.removesuffix(f" {constraint}")
        if decision is not None:
            args, expected, provenance = _adjustment(
                objective, decision, params, rows, function, reserve, distinct
            )
        else:
            if reserve:
                raise ValueError
            explicit = re.fullmatch(
                rf"(?:Example: )?({function}\({_LITERAL}(?:, ?{_LITERAL}){{0,7}}\)) "
                rf"(?:returns|must return|->) ({_LITERAL})\.?",
                objective,
            )
            if not explicit:
                raise ValueError
            args = _inputs(ast.parse(explicit[1], mode="eval").body, function, len(params))
            expected = _literal(ast.parse(explicit[2], mode="eval").body)
            provenance = "objective"
        public = rows.get(repr(args))
        if public:
            if repr(public.expected) != repr(expected):
                raise _Conflict
            label = "asserted" if public.typed else "equality only"
            provenance += f", {label} at {public.location}"
        return Example(
            source[:-3],
            function,
            args,
            expected,
            provenance,
            tests,
            "covered" if public and public.typed else "missing",
        )
    except _Conflict:
        raise ValueError("Public assertions conflict with the requirement or each other.") from None
    except (ValueError, SyntaxError, SyntaxWarning, TypeError, RecursionError):
        raise ValueError(_UNSUPPORTED) from None
