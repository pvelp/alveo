"""One fictional warehouse. Both arms use the same three disjoint scopes."""

FEATURE = "specs/001-stock"
GOALS = {
    "T001": (
        "Fix stock.py so available(total, held) returns total minus held, floored "
        "at zero, for all nonnegative integers. Change only the return "
        "expression."
    ),
    "T002": (
        "Fix crates.py so needed(units) returns the smallest number of four-unit "
        "crates that can hold units, for all nonnegative integers. Change only "
        "the return expression."
    ),
    "T003": (
        "Fix aisles.py so aisle(index) returns the one-based aisle number for a "
        "zero-based bin index with five bins per aisle, for all nonnegative "
        "integers. Change only the return expression."
    ),
}
BASE = {
    "stock.py": "def available(total, held):\n    return total - held\n",
    "crates.py": "def needed(units):\n    return units // 4\n",
    "aisles.py": "def aisle(index):\n    return index // 5\n",
}
SCOPE = {t: dict(editable=[m], context=["test_" + m]) for t, m in zip(GOALS, BASE, strict=True)}


def suite(module, signature, first, second):
    return f"""import unittest
from {module} import {signature}


class Examples(unittest.TestCase):
    def test_lower(self):
        self.assertEqual({signature}{first})

    def test_upper(self):
        self.assertEqual({signature}{second})
"""


CHECKS = {
    "test_stock.py": suite("stock", "available", "(9, 3), 6", "(2, 5), 0"),
    "test_crates.py": suite("crates", "needed", "(12), 3", "(5), 2"),
    "test_aisles.py": suite("aisles", "aisle", "(4), 1", "(5), 2"),
}
HIDDEN = {
    "test_stock.py": suite("stock", "available", "(0, 0), 0", "(102, 110), 0"),
    "test_crates.py": suite(
        "crates", "needed", "(0), 0", "(400000000000000001), 100000000000000001"
    ),
    "test_aisles.py": suite(
        "aisles", "aisle", "(0), 1", "(500000000000000004), 100000000000000001"
    ),
}
REFERENCE = {
    "stock.py": "def available(total, held):\n    return max(0, total - held)\n",
    "crates.py": "def needed(units):\n    return (units + 3) // 4\n",
    "aisles.py": "def aisle(index):\n    return index // 5 + 1\n",
}
FILES = (
    BASE
    | CHECKS
    | {
        ".specify/memory/constitution.md": (
            "Preserve source until owner acceptance. Test each proposed change offline.\n"
        ),
        FEATURE + "/spec.md": "Independent integer operations for warehouse stock and packaging.\n",
        FEATURE + "/plan.md": "Each module has its own unittest suite and independent review.\n",
        FEATURE + "/tasks.md": "".join(f"- [ ] {t} [P] {goal}\n" for t, goal in GOALS.items()),
    }
)


def snapshot(task):
    name = SCOPE[task]["editable"][0]
    return {name: BASE[name], "test_" + name: CHECKS["test_" + name]}
