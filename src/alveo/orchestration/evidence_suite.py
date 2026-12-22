"""Plan an ephemeral unittest snapshot without importing project code."""

from dataclasses import dataclass

from alveo.orchestration.behavior_evidence import TEST_PATH, Plan
from alveo.orchestration.runs import _digest
from alveo.providers.runtimes.behavior import Example
from alveo.providers.runtimes.code_contract import _Report, _snapshot

RESERVE_PATH = "test_alveo_reserve.py"


@dataclass(frozen=True)
class Bundle:
    source: str
    additions: tuple[tuple[str, str], ...]
    tests: int
    digest: str

    def overlay(self, files: dict[str, str]) -> dict[str, str]:
        names = {path.casefold() for path in files}
        if self.source not in files or any(path.casefold() in names for path, _ in self.additions):
            raise ValueError("Check the original source and reserved unittest filenames.")
        prepared = files | dict(self.additions)
        _snapshot(prepared, (self.source,))
        return prepared

    def verify(self, report: _Report) -> None:
        if report.status == "passed" and report.tests != self.tests:
            raise ValueError("Require the exact approved number of tests.")


def bundle(plan: Plan, reserve: Example | None = None) -> Bundle:
    first = plan.example
    extra = []
    if first.coverage == "missing":
        extra.append((TEST_PATH, first.suite()))
    if reserve:
        if (
            reserve.module != first.module
            or reserve.function != first.function
            or reserve.tests != first.tests
            or reserve.coverage != "missing"
            or reserve.args == first.args
        ):
            raise ValueError("Select distinct checks for the same approved rule.")
        extra.append((RESERVE_PATH, reserve.suite()))
    count = first.tests + len(extra)
    digest = _digest(["unittest-bundle-v1", plan.digest, count, extra])
    return Bundle(plan.source, tuple(extra), count, digest)


def rebuild(
    plan: Plan,
    objective: str,
    fact: str | None,
    original: dict[str, str],
    digest: str,
    *,
    recovery: bool,
) -> Bundle:
    """Compare a reconstructed bundle with a frozen digest, never caller assertions."""
    from alveo.providers.runtimes.behavior import derive

    inputs = objective, fact, original, plan.source
    if derive(*inputs) != plan.example:
        raise ValueError("The original requirement check has changed.")
    alternate = derive(*inputs, reserve=True) if recovery else None
    rebuilt = bundle(plan, alternate)
    if rebuilt.digest != digest:
        raise ValueError("The approved check set has changed.")
    return rebuilt
