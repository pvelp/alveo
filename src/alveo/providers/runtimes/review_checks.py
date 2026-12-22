"""Reconstruct passed literal assertions without evaluating project code."""

import ast

from . import behavior


def summary(files: dict[str, str], changes: dict[str, str], tests: int) -> str:
    """The caller verifies a passing public report and focused-review eligibility."""
    try:
        (source,) = changes
        original, params = behavior._source(files, source, allow_empty=True)
        proposed, _ = behavior._source(files | changes, source, allow_empty=True)
        if (
            type(tests) is not int
            or original.name != proposed.name
            or ast.dump(original.args) != ast.dump(proposed.args)
            or (original.returns and ast.dump(original.returns))
            != (proposed.returns and ast.dump(proposed.returns))
        ):
            return ""
        rows, count = behavior._public(files, source, original.name, len(params))
        if count != tests:
            return ""
        checks = []
        for row in rows.values():
            call = f"{original.name}({', '.join(map(repr, row.args))})"
            if row.typed:
                checks.append(f"{call} -> {row.expected} (typed)")
            else:
                checks.append(f"{call} == {row.expected} (equality only)")
        result = ", ".join(checks)
        return result if len(result) <= 1024 else ""
    except (ValueError, SyntaxError, SyntaxWarning, TypeError, RecursionError):
        return ""
