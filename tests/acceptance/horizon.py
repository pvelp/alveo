"""Frozen synthetic rail project for the 30-goal direct/Balanced comparison.

Each new version starts from identical canonical prior behavior in both arms.
Rounds 3 and 6 require line-specific decisions remembered from rounds 1 and
5. Grading examples and future goals must stay outside the messages.
"""

from dataclasses import dataclass
from functools import cache
from itertools import product

type Examples = dict[tuple[int, bool, bool], int]

# Line, unit, step, grace, member discount, revised discount, ceiling, event discount
LINES = (
    ("Amber", 83, 12, 3, 17, 9, 345, 21),
    ("Birch", 67, 15, 2, 13, 16, 280, 8),
    ("Coral", 91, 10, 4, 25, 12, 410, 23),
    ("Dune", 72, 18, 5, 11, 19, 305, 14),
    ("Elm", 79, 14, 3, 22, 15, 332, 18),
)


@dataclass(frozen=True)
class Case:
    line: str
    round: int
    file: str
    goal: str
    base: str
    reference: str
    public: Examples
    delta: Examples
    retained: Examples

    def suite(self, examples: Examples) -> str:
        return (
            f"import unittest\nfrom {self.file[:-3]} import quote\n\n"
            "class Fare(unittest.TestCase):\n"
            + "".join(
                f"    def test_{i}(self):\n"
                f"        value = quote(*{args!r})\n"
                "        self.assertIs(type(value), int)\n"
                f"        self.assertEqual(value, {value})\n"
                for i, (args, value) in enumerate(examples.items())
            )
        )

    def inputs(self) -> dict[str, str]:
        return {self.file: self.base, f"test_{self.file}": self.suite(self.public)}


@dataclass(frozen=True)
class Policy:
    unit: int
    step: int
    grace: int
    member: int
    cap: int
    event: int

    def source(self) -> str:
        code = (
            "def quote(minutes, member, event):\n"
            f"    payable = max(0, minutes - {self.grace})\n"
            f"    fare = ((payable + {self.step - 1}) // {self.step}) * {self.unit}\n"
        )
        if self.member:
            code += f"    if member:\n        fare -= {self.member}\n"
        if self.event:
            code += f"    if event:\n        fare -= {self.event}\n"
        if self.cap:
            code += f"    fare = min({self.cap}, fare)\n"
        return code + "    return max(0, fare)\n"

    def expected(self, minutes, member, event):
        blocks, remainder = divmod(max(0, minutes - self.grace), self.step)
        amount = self.unit * (blocks + bool(remainder))
        amount = max(0, amount - self.member * member - self.event * event)
        return min(amount, self.cap) if self.cap else amount


def _case(line, unit, step, grace, first, revised, cap, event, version):
    def policy(v):
        return Policy(
            unit,
            step if v else step + 5,
            grace if v >= 2 else 0,
            revised if v >= 4 else first if v == 3 else 0,
            cap if v >= 5 else 0,
            event if v >= 6 else 0,
        )

    previous, current = policy(version - 1), policy(version)
    decisions = [
        f"Use {step} minutes per started block at {unit} cents. Both flags stay inactive. "
        f"Remember for later: the agreed {line} member discount is {first} cents per trip. "
        "Do not apply it yet.",
        f"Subtract a {grace}-minute grace period before counting started blocks. "
        "Both flags stay inactive.",
        f"Activate the earlier {line} member discount when member is true. "
        "Subtract the agreed fixed amount once from the trip fare. Event stays inactive.",
        f"Replace the previous member discount with {revised} cents once per member trip. "
        "Event stays inactive.",
        f"Cap each fare after discounts at {cap} cents. "
        f"Remember for later: the agreed {line} event discount is {event} cents per trip. "
        "Do not apply it yet.",
        f"Activate the earlier {line} event discount when event is true. "
        "Subtract the agreed fixed amount once before the cap, additive to any member discount.",
    ]
    name = f"{line.lower()}_v{version}.py"
    goal = (
        f"Rail {line} revision {version}. Update quote(minutes, member, event) in {name}. "
        f"{decisions[version - 1]} Minutes are nonnegative integers. Flags are booleans. "
        f"Return nonnegative integer cents, preserving other rules and the signature. "
        f"Only edit {name}. Tests are read-only. The host checks additional cases. "
        "Standard library only. Stop after this task."
    )
    minute_cases = dict.fromkeys(
        [
            0,
            1,
            grace,
            grace + 1,
            step,
            step + 1,
            step + grace,
            step + grace + 1,
            5 * step,
            6 * step,
            10**18 + 3,
            *range(1, 151),
        ]
    )
    delta, retained = {}, {}
    for args in product(minute_cases, (False, True), (False, True)):
        value = current.expected(*args)
        if previous.expected(*args) != value:
            delta[args] = value
        else:
            retained[args] = value

    def sample(rows, count):
        keys = list(rows)
        return {
            k: rows[k] for k in (keys[i * (len(keys) - 1) // (count - 1)] for i in range(count))
        }

    public = sample(retained, 6 if version in (3, 6) else 3)
    if version not in (3, 6):
        public.update(sample(delta, 3))

    def held(rows):
        return sample({k: v for k, v in rows.items() if k not in public}, 6)

    return Case(
        line,
        version,
        name,
        goal,
        previous.source(),
        current.source(),
        public,
        held(delta),
        held(retained),
    )


@cache
def cases() -> tuple[Case, ...]:
    return tuple(_case(*line, v) for v in range(1, 7) for line in LINES)
