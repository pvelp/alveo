"""Post-run controls. No candidate code, hidden outputs or new model calls."""

import pytest
from horizon import LINES, cases
from test_horizon import quote


@pytest.mark.parametrize("line", range(5))
@pytest.mark.parametrize(("offset", "column"), ((10, 4), (25, 7)))
def test_one_independent_example_exposes_missing_and_wrong_discounts(line, offset, column):
    case = cases()[offset + line]
    rule = LINES[line]
    _, unit, step, grace, _, _, cap, _ = rule
    discount = rule[column]
    # One paid block after grace, exactly one active discount and no capping.
    assert step >= 2 and 0 < discount < unit < cap
    args = (grace + 2, offset == 10, offset == 25)
    assert args not in case.public | case.delta | case.retained
    expected = unit - discount
    assert quote(case.reference)(*args) == expected

    # Compare one omission and all four other lines' amounts. This uses
    # only the hand-written fixture implementations, never model output.
    alternatives = {other[column] for other in LINES} - {discount}
    assert len(alternatives) == 4
    incorrect = [case.base] + [
        case.reference.replace(f"fare -= {discount}\n", f"fare -= {other}\n")
        for other in sorted(alternatives)
    ]
    for program in incorrect:
        fn = quote(program)
        assert all(fn(*x) == y for x, y in case.public.items())
        assert fn(*args) != expected
        assert any(fn(*x) != y for x, y in case.delta.items())
