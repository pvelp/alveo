"""Fixture contracts for isolated unittest sensitivity checks."""

import json
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from alveo.providers.runtimes import mutations, testbox


def test_isolated_observations_are_relative_to_the_unchanged_suite(monkeypatch) -> None:
    files = {"rules.py": "one = x > 0", "context.py": "x = 3"}
    source = "one = x >= 0\ntwo = x + 1\nthree = x != 0"
    changes = {"rules.py": source, "test_rules.py": "assert one == True"}
    postimage = files | changes
    expected = iter(
        [
            (source.replace(">=", ">"), b"assertion 2\n"),
            (source.replace("+", "-"), b"passed 2\n"),
            (source.replace("!=", "=="), b"failed 1\n"),
        ]
    )

    def observe(
        root: Path,
        payload: bytes,
        current: Callable[[], None],
        entry: tuple[str, ...],
        timeout: int,
    ) -> bytes:
        assert entry[:-1] == testbox._COMMAND[:-1] and entry[-1] != testbox._COMMAND[-1]
        mutant, summary = next(expected)
        assert json.loads(payload) == postimage | {"rules.py": mutant}
        current()
        return summary

    monkeypatch.setattr(testbox, "_container", observe)
    results = mutations.probe(files, changes, tests=2, current=lambda: None)
    assert [result.site() for result in results] == mutations.sites(files, changes)
    assert [result.outcome for result in results] == ["killed", "survived", "inconclusive"]
    assert files | changes == postimage


def test_revocation_is_not_a_kill_and_stops_before_execution(monkeypatch) -> None:
    monkeypatch.setattr(testbox, "_docker", lambda: "/usr/bin/docker")
    monkeypatch.setattr(testbox, "_run", lambda *args: pytest.fail("Revoked execution"))

    def revoked() -> None:
        raise ValueError("private reason")

    with pytest.raises(ValueError) as error:
        mutations.probe({}, {"app.py": "x = a < b\ny = a - b"}, tests=1, current=revoked)
    assert "private reason" not in str(error.value)


@pytest.mark.parametrize("count", [0, -1, True, 1_000_000])
def test_invalid_baseline_cannot_qualify_mutants(monkeypatch, count) -> None:
    monkeypatch.setattr(testbox, "_docker", lambda: pytest.fail("No valid baseline"))
    with pytest.raises(ValueError):
        mutations.probe({}, {"app.py": "x = a < b"}, tests=count, current=lambda: None)


def test_unsupported_changes_do_not_start_containers(monkeypatch) -> None:
    monkeypatch.setattr(testbox, "_docker", lambda: pytest.fail("Nothing to probe"))
    assert mutations.probe({}, {"test_app.py": "assert a > b"}, tests=2, current=lambda: None) == []


def test_probe_identity_is_distinct_and_preserves_ordinary_command() -> None:
    normal = testbox.profile_identity("unittest")
    assert normal.endswith("108ccc93ac30fefeb9dd32d342bbd7c00ed7f3fa11e5154033fcc774f953f204")
    identity = mutations.profile_identity()
    assert identity != normal and testbox._IMAGE in identity


@pytest.mark.parametrize("out", [b"assertion 0\n", b"error 1\n", b"passed 1\nprivate output"])
def test_ambiguous_probe_cannot_count_as_killed_or_allow_retries(monkeypatch, out: bytes) -> None:
    headers = iter([out])
    monkeypatch.setattr(testbox, "_container", lambda *args: next(headers))
    with pytest.raises(ValueError) as error:
        mutations.probe({}, {"app.py": "x = a < b\ny = a - b"}, tests=1, current=lambda: None)
    assert "private output" not in str(error.value)


@pytest.mark.parametrize(
    ("statement", "expected"),
    [
        ("self.fail()", "killed"),
        ("with self.subTest(): self.fail()", "killed"),
        ("raise RuntimeError()", "inconclusive"),
        ("self.skipTest('skip')", "inconclusive"),
        ("self.failureException = ValueError; raise ValueError()", "inconclusive"),
        ("with self.subTest(): self.skipTest('skip')", "inconclusive"),
        ("pass", "survived"),
    ],
)
def test_only_assertions_are_evidence_for_kills(monkeypatch, tmp_path, statement, expected):
    # Exercise the entry program with these fixed trusted fixtures only.
    def synthetic(root, payload, current, entry, timeout):
        code, out, err = testbox._run(
            (sys.executable, *entry[entry.index(testbox._IMAGE) + 1 :]),
            tmp_path,
            {"HOME": str(tmp_path)},
            payload,
            time.monotonic() + timeout,
        )
        assert not code and not err
        return out

    monkeypatch.setattr(testbox, "_container", synthetic)
    suite = (
        "import unittest\nclass Case(unittest.TestCase):\n"
        f"    def test_outcome(self):\n        {statement}\n"
    )
    results = mutations.probe(
        {"test_case.py": suite}, {"app.py": "x = 1 + 1"}, tests=1, current=lambda: None
    )
    assert [result.outcome for result in results] == [expected]


if __name__ == "__main__":
    # Separate live verification with only synthetic inputs and the cached image.
    testbox.preflight("unittest")
    originals = {
        "test_rules.py": """import os, unittest
import rules
class Checks(unittest.TestCase):
    def test_isolation(self):
        self.assertEqual(os.getuid(), 65534)
        self.assertTrue(os.statvfs('/').f_flag & os.ST_RDONLY)
        self.assertFalse(os.path.exists('/var/run/docker.sock'))
    def test_threshold(self):
        self.assertTrue(rules.permitted)
    def test_value(self):
        self.assertEqual(4 / rules.denominator, 2)
""",
    }
    proposal = {"rules.py": "permitted = 2 >= 2\nunused = 3 + 2\ndenominator = 1 + 1\n"}
    baseline = testbox.run_tests(originals | proposal, "unittest", current=lambda: None)
    assert baseline == {"status": "passed", "tests": 3}
    checks = mutations.probe(originals, proposal, tests=3, current=lambda: None)
    assert [item.outcome for item in checks] == ["killed", "survived", "inconclusive"]
    print(mutations.profile_identity(), baseline, [item.model_dump() for item in checks])
