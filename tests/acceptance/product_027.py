"""One evolving room planner. Only the current goal and snapshot go to participants."""

COUNT = 4
GOALS = (
    "Implement busy(rows) for a room planner. Consume an iterable of pairs of plain "
    "integer minutes once. Intervals are half-open with start strictly before end. "
    "Return a sorted list of tuples merging overlapping or touching intervals. "
    "Do not mutate inputs. All inputs are valid. Standard library only.",
    "Extend the room planner with free(rows, opening, closing). Using busy, return "
    "the sorted list of maximal nonempty free intervals as tuples inside the half-open "
    "opening window. Clip bookings to that window. All inputs are valid, opening and "
    "closing are integer minutes, opening may equal closing. Keep existing behavior. "
    "Support one-pass rows without mutation. Standard library only.",
    "Extend the room planner with starts(rows, opening, closing, duration, step). "
    "Using free, list every possible meeting start minute in ascending order, "
    "including overlapping alternatives. Align to opening plus a nonnegative multiple "
    "of step. The full duration must fit in one gap. Raise ValueError unless duration "
    "and step are positive plain ints, even for empty windows. Other inputs are valid. "
    "Preserve both prior functions and one-pass input support. Standard library only.",
)
_STUBS = (
    "def busy(rows):\n    return list(rows)\n",
    "def free(rows, opening, closing):\n    return []\n",
    "def starts(rows, opening, closing, duration, step):\n    return []\n",
)
_PUBLIC = (
    """
    def test_empty(self):
        self.assertEqual(busy([]), [])

    def test_merge(self):
        rows = [(6, 8), (2, 4), (3, 5), (5, 6)]
        self.assertEqual(busy(iter(rows)), [(2, 8)])

    def test_nested(self):
        self.assertEqual(busy([(0, 9), (2, 3), (0, 9)]), [(0, 9)])

    def test_order(self):
        rows = [(7, 9), (1, 3)]
        self.assertEqual(busy(rows), [(1, 3), (7, 9)])
        self.assertEqual(rows, [(7, 9), (1, 3)])
""",
    """
    def test_clip(self):
        self.assertEqual(free(iter([(8, 15), (1, 5)]), 3, 10), [(5, 8)])

    def test_open(self):
        self.assertEqual(free([], 4, 9), [(4, 9)])

    def test_closed(self):
        self.assertEqual(free([], 5, 5), [])

    def test_gaps(self):
        self.assertEqual(free([(5, 7), (3, 5), (8, 9)], 1, 10),
                         [(1, 3), (7, 8), (9, 10)])
""",
    """
    def test_aligned(self):
        self.assertEqual(starts(iter([(8, 11)]), 3, 19, 3, 4), [3, 11, 15])

    def test_overlap(self):
        self.assertEqual(starts([], 0, 10, 4, 2), [0, 2, 4, 6])

    def test_too_short(self):
        self.assertEqual(starts([(4, 5)], 0, 9, 5, 1), [])

    def test_invalid_steps(self):
        for bad in (0, -1, True, 2.0):
            with self.assertRaises(ValueError):
                starts([], 0, 0, bad, 1)
            with self.assertRaises(ValueError):
                starts([], 0, 0, 1, bad)
""",
)
_HIDDEN = (
    """
    def test_bridge(self):
        self.assertEqual(busy([(14, 17), (8, 10), (9, 15), (16, 20)]), [(8, 20)])

    def test_negative(self):
        self.assertEqual(busy(iter([(-2, 4), (-6, -2)])), [(-6, 4)])

    def test_pair_lists(self):
        rows = [[1, 5], [2, 8], [9, 10]]
        self.assertEqual(busy(rows), [(1, 8), (9, 10)])
        self.assertEqual(rows, [[1, 5], [2, 8], [9, 10]])

    def test_equal_start(self):
        self.assertEqual(busy([(7, 11), (7, 8), (11, 13)]), [(7, 13)])
""",
    """
    def test_outside(self):
        self.assertEqual(free([(0, 3), (12, 14)], 4, 10), [(4, 10)])

    def test_boundaries(self):
        self.assertEqual(free([(4, 6), (9, 10)], 6, 9), [(6, 9)])

    def test_swallowed(self):
        self.assertEqual(free([(-1, 20)], 1, 15), [])

    def test_cross_zero(self):
        self.assertEqual(free(iter([(-6, -3), (2, 3)]), -5, 6), [(-3, 2), (3, 6)])
""",
    """
    def test_off_grid(self):
        self.assertEqual(starts([(6, 9)], 2, 17, 2, 4), [2, 10, 14])

    def test_exact_slot(self):
        self.assertEqual(starts(iter([(0, 3), (7, 12)]), 0, 12, 4, 3), [3])

    def test_full(self):
        self.assertEqual(starts([(3, 10), (1, 4)], 2, 8, 1, 1), [])

    def test_real_ints_only(self):
        class Special(int):
            pass
        for bad in (None, "1", Special(2)):
            with self.assertRaises(ValueError):
                starts([], 5, 12, bad, 1)
            with self.assertRaises(ValueError):
                starts([], 5, 12, 1, bad)
""",
)


def _suite(stage: int, *, withheld: bool) -> str:
    if stage not in (1, 2, 3):
        raise ValueError("Unknown increment")
    imports = ", ".join(("busy", "free", "starts")[:stage])
    cases = _HIDDEN if withheld else _PUBLIC
    name = "Withheld" if withheld else "Public"
    return (
        f"import unittest\nfrom room{stage} import {imports}\n\nclass {name}(unittest.TestCase):\n"
        + "".join(cases[:stage])
    )


def snapshot(stage: int, prior: str | None) -> dict[str, str]:
    tests = _suite(stage, withheld=False)
    if (stage == 1 and prior is not None) or (stage > 1 and not (prior or "").strip()):
        raise ValueError("Use the previous proposal only after increment one")
    source = (prior + "\n\n" if prior else "") + _STUBS[stage - 1]
    return {f"room{stage}.py": source, f"test_room{stage}.py": tests}


def hidden(stage: int) -> str:
    return _suite(stage, withheld=True)


_BUSY = """def busy(rows):
    result = []
    for a, b in sorted((a, b) for a, b in rows):
        if result and result[-1][1] >= a:
            start, end = result[-1]
            result[-1] = (start, max(b, end))
        else:
            result.append((a, b))
    return result
"""
_FREE = (
    _BUSY
    + """
def free(rows, opening, closing):
    result = []
    cursor = opening
    for a, b in busy(rows):
        if cursor < min(a, closing):
            result.append((cursor, min(a, closing)))
        cursor = max(cursor, b)
    if cursor < closing:
        result.append((cursor, closing))
    return result
"""
)
_STARTS = (
    _FREE
    + """
def starts(rows, opening, closing, duration, step):
    if any(type(x) is not int or x <= 0 for x in (duration, step)):
        raise ValueError
    result = []
    for a, b in free(rows, opening, closing):
        first = a + (opening - a) % step
        result.extend(range(first, b - duration + 1, step))
    return result
"""
)
REFERENCE = (_BUSY, _FREE, _STARTS)
