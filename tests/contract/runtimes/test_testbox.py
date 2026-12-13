"""Fixture contracts. Run this file directly for the separate local Docker observation."""

import json
import os
import sys
from pathlib import Path

import pytest

from alveo.providers.runtimes import testbox

_CASE = """import os, unittest
class Checks(unittest.TestCase):
    def test_check(self):
        os.write(1, b'passed 42\\n')
        print('private diagnostic')
        {}
"""
_IMAGE = (
    "ghcr.io/astral-sh/uv:0.13.14-python3.13-trixie-slim@sha256:"
    "46bc0916a30aded96609f43290be9dd00e74ebc6e9a6cb70adc021205b17641a"
)


def _run(files, current=lambda: None):
    return testbox.run_tests(files, "unittest", current=current)


@pytest.fixture
def worker(monkeypatch, tmp_path):
    """Run only these trusted synthetic fixtures with the actual container entry program."""
    transport = testbox._run
    lifecycle = []
    entry = ()
    monkeypatch.setattr(testbox, "_docker", lambda: "/usr/bin/docker")
    monkeypatch.setenv("DOCKER_HOST", "tcp://invalid")
    monkeypatch.setenv("PRIVATE_TEST_DATA", "host-only")

    def local(argv, cwd, env, data, deadline):
        nonlocal entry
        assert Path.cwd() != cwd and set(env) == {"HOME"} and env["HOME"] == str(cwd)
        assert "unix:///var/run/docker.sock" in argv and str(cwd) in argv
        assert "private diagnostic" not in repr(argv)
        if "create" in argv:
            assert not data
            assert {
                "--network=none",
                "--pull=never",
                "--cap-drop=ALL",
                "--read-only",
                "--security-opt=no-new-privileges",
                "--user=65534:65534",
                "--log-driver=none",
            } <= set(argv)
            for flag in ("--tmpfs=", "--memory=", "--pids-limit=", "--cpus="):
                assert any(arg.startswith(flag) for arg in argv)
            assert not any(arg.startswith(("--volume", "-v", "--mount", "--env")) for arg in argv)
            entry = argv[argv.index(_IMAGE) + 1 :]
            lifecycle.append("created")
            return 0, b"a" * 64 + b"\n", b""
        if "start" in argv:
            assert argv[-1] == "a" * 64
            assert json.loads(data)
            lifecycle.append("started")
            return transport((sys.executable, *entry), tmp_path, env, data, deadline)
        assert "rm" in argv and (argv[-1] == "a" * 64 or argv[-1].startswith("alveo-test-"))
        lifecycle.append("removed")
        return 0, argv[-1].encode() + b"\n", b""

    monkeypatch.setattr(testbox, "_run", local)
    return lifecycle


def test_frozen_sources_are_the_only_input(worker):
    result = _run(
        {
            "src/example.py": "answer = 42",
            "tests/test_import.py": _CASE.format(
                "from example import answer\n        assert answer == 42"
            ),
            "test_root.py": _CASE.format("assert 'PRIVATE_TEST_DATA' not in os.environ"),
        }
    )
    assert result == {"status": "passed", "tests": 2}
    assert worker == ["created", "started", "removed"]


@pytest.mark.parametrize(
    ("source", "count"),
    [
        (_CASE.format("self.fail('private diagnostic')"), 1),
        (_CASE.format("self.skipTest('not available')"), 1),
        (
            _CASE.format("self.fail()").replace(
                "    def", "    @unittest.expectedFailure\n    def"
            ),
            1,
        ),
        ("print('passed 42')", 0),
        ("import unknown_package", 1),
    ],
)
def test_output_cannot_qualify_an_incomplete_suite(worker, source, count):
    assert _run({"test_check.py": source}) == {"status": "failed", "tests": count}
    assert worker[-1] == "removed"


def test_no_terminal_result_is_ambiguous_even_with_success_exit(worker):
    with pytest.raises(ValueError) as error:
        _run({"test_exit.py": _CASE.format("os._exit(0)")})
    assert "private diagnostic" not in str(error.value)
    assert worker[-1] == "removed"


def test_profile_identity_binds_command_and_image():
    identity = testbox.profile_identity("unittest")
    assert _IMAGE in identity and "unittest" in identity
    with pytest.raises(ValueError):
        testbox.profile_identity("unittest; arbitrary")


@pytest.mark.parametrize(
    "files",
    [
        {},
        {"../outside.py": "pass"},
        {"/abc.py": "pass"},
        {"x.sh": "exit 0"},
        {"x.py": "password = 'host-only'"},
        {"test.py": "#" * 49153},
        {"x.py": "\0"},
    ],
)
def test_unsafe_input_fails_before_container_creation(worker, files):
    with pytest.raises(ValueError) as error:
        _run(files)
    assert "host-only" not in str(error.value)
    assert not worker


def test_revocation_between_creation_and_disclosure_still_cleans_up(worker):
    def revoked():
        if worker:
            raise PermissionError("private diagnostic")

    with pytest.raises(ValueError) as error:
        _run({"test_one.py": _CASE.format("pass")}, current=revoked)
    assert "private diagnostic" not in str(error.value)
    assert worker == ["created", "removed"]


@pytest.mark.parametrize("failure", ["timeout", "cleanup", "ambiguous", "nonzero", "warning"])
def test_transport_uncertainty_never_publishes_success(worker, monkeypatch, failure):
    transport = testbox._run

    def interrupted(argv, *args):
        if "start" in argv and failure == "timeout":
            raise ValueError("private diagnostic")
        code, result, err = transport(argv, *args)
        if "create" in argv and failure == "warning":
            return code, result, b"WARNING: memory limit unsupported"
        if "rm" in argv and failure == "cleanup" or "start" in argv and failure == "nonzero":
            return 1, result, b"private diagnostic"
        if "start" in argv and failure == "ambiguous":
            return code, result * 2, err
        return code, result, err

    monkeypatch.setattr(testbox, "_run", interrupted)
    with pytest.raises(ValueError) as error:
        _run({"test_ok.py": _CASE.format("pass")})
    assert "private diagnostic" not in str(error.value)
    assert worker[-1] == "removed"


if __name__ == "__main__":
    os.environ["PRIVATE_TEST_DATA"] = "host-only"
    isolated = """import errno, os, socket, unittest
class Boundary(unittest.TestCase):
    def test_isolation(self):
        self.assertEqual(os.getuid(), 65534)
        self.assertNotIn('PRIVATE_TEST_DATA', os.environ)
        self.assertFalse(os.path.exists('/var/run/docker.sock'))
        # A UDP route lookup sends no datagram. Inactive tunnel devices can still exist.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            self.assertEqual(probe.connect_ex(('192.0.2.1', 9)), errno.ENETUNREACH)
        self.assertTrue(os.statvfs('/').f_flag & os.ST_RDONLY)
        self.assertFalse(os.statvfs('.').f_flag & os.ST_RDONLY)
"""
    for source, status in [
        (isolated, "passed"),
        (_CASE.format("self.fail()"), "failed"),
        (_CASE.format("self.skipTest('not available')"), "failed"),
    ]:
        result = _run({"tests/test_boundary.py": source})
        assert result == {"status": status, "tests": 1}
        print(result)
