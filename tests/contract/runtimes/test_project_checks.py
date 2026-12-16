"""Contract checks plus a direct offline Docker observation with a pinned Node image."""

import hashlib
import io
import tarfile

import pytest

from alveo.providers.runtimes import project_checks as checks
from alveo.providers.runtimes import testbox, web_tools

_IMAGE = web_tools.IMAGE
_ARGV = ("/usr/local/bin/node", "--test", "--test-reporter=junit", "tests/demo.test.mjs")
_FILES = {
    "sum.mjs": "export const sum = (a,b) => a+b;",
    "tests/demo.test.mjs": """
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { sum } from '../sum.mjs';
test('adds numbers', () => {
    assert.equal(process.getuid(), 65534);
    assert.equal(sum(2, 3), 5);
});
""",
}
_OK = b'<testsuites><testcase name="one"/></testsuites>'


@pytest.mark.parametrize(
    "image", ["node:24", "node@sha256:abc", "--volume=/tmp" + _IMAGE, "", None]
)
def test_bad_pin(image):
    with pytest.raises(ValueError):
        checks.validate(image, _ARGV)


@pytest.mark.parametrize(
    "argv",
    [
        (),
        ("node",),
        ("/bin/sh", "-c", "echo"),
        ("/tmp/check",),
        ("/usr/bin/test", "abc;exit"),
        _ARGV + ("\0",),
    ],
)
def test_bad_argv(argv):
    with pytest.raises(ValueError):
        checks.validate(_IMAGE, argv)


@pytest.mark.parametrize(
    "xml",
    [
        b"<testsuites/>",
        b"<testsuite tests='20'/>",
        b"<html/>",
        b"<testcase/>",
        b"<testsuite><testcase/></testsuite>",
        _OK + _OK,
        b'<testsuite tests="2"><testcase name="one"/></testsuite>',
        b'<testsuite><testcase name="one" status="skipped"/></testsuite>',
        b'<!DOCTYPE testsuites [<!ENTITY x "x">]>' + _OK,
        _OK.replace(b"one", b"x" * 300000),
        b'<testsuite><testcase name="demo.js" classname="test" file="/tmp/demo.js"/></testsuite>',
    ],
)
def test_invalid_reports_cannot_pass(xml):
    with pytest.raises(ValueError):
        checks._summary(xml, 0)


def test_reports():
    checks.validate(_IMAGE, _ARGV)
    assert checks.identity() == checks.identity()
    assert checks._summary(_OK, 0) == {"status": "passed", "tests": 1}
    for element in (b"skipped", b"failure", b"error"):
        xml = b'<testsuite><testcase name="nice"><' + element + b"/></testcase></testsuite>"
        assert checks._summary(xml, 0) == {"status": "failed", "tests": 1}


@pytest.fixture
def local_engine(monkeypatch):
    commands = []

    def inspect(argv, cwd, env, data, deadline):
        commands.append(argv)
        assert not data and argv[-1] == _IMAGE
        assert env == {"HOME": str(cwd)}
        assert "unix:///var/run/docker.sock" in argv and "image" in argv
        assert "inspect" in argv and ".Config.Volumes" in argv[-2]
        return 0, b"sha256:" + b"a" * 64 + b" null\n", b""

    monkeypatch.setattr(testbox, "_docker", lambda: "/usr/bin/docker")
    monkeypatch.setattr(checks, "_run", inspect)
    return commands


@pytest.mark.parametrize("volumes", [b'{"/var/lib/db":{}}', b"", b"null\nextra"])
def test_preflight_rejects_anonymous_volumes_and_invalid_replies(
    local_engine, monkeypatch, volumes
):
    monkeypatch.setattr(
        checks, "_run", lambda *_: (0, b"sha256:" + b"a" * 64 + b" " + volumes + b"\n", b"")
    )
    with pytest.raises(ValueError):
        checks.preflight(_IMAGE)


def test_archive_is_exact_and_argv_is_never_interpolated(local_engine, monkeypatch):
    seen = []

    def observe(root, payload, current, entry, timeout):
        assert set(testbox._CONFINEMENT) <= set(entry)
        assert "--no-healthcheck" in entry and "--entrypoint=/bin/sh" in entry
        assert entry[-len(_ARGV) :] == _ARGV
        manifest = entry[-len(_ARGV) - 1]
        for name, body in _FILES.items():
            assert hashlib.sha256(body.encode()).hexdigest() + "  " + name in manifest
        script = entry[entry.index(_IMAGE) + 2]
        assert '"$@"' in script and _ARGV[0] not in script
        with tarfile.open(fileobj=io.BytesIO(payload)) as archive:
            assert set(archive.getnames()) == set(_FILES)
            for info in archive:
                assert (
                    info.isfile() and archive.extractfile(info).read() == _FILES[info.name].encode()
                )
        current()
        return _OK + b"\nalveo-project-exit 0\n"

    monkeypatch.setattr(testbox, "_container", observe)
    assert checks.run(_IMAGE, _ARGV, _FILES, current=lambda: seen.append(True)) == {
        "status": "passed",
        "tests": 1,
    }
    assert len(seen) == 2 and len(local_engine) == 1


@pytest.mark.parametrize(
    "bad",
    [
        {},
        {"../outside": "x"},
        {"src/key.pem": "x"},
        {"x.bin": "x"},
        {"x": "\0"},
        {"a": "x", "a/b": "x"},
        {"x": "ü" * 25000},
    ],
)
def test_bad_files_never_reach_docker(local_engine, bad):
    with pytest.raises(ValueError):
        checks.run(_IMAGE, _ARGV, bad, current=lambda: None)
    assert not local_engine


@pytest.mark.parametrize(
    "data",
    [
        _OK,
        _OK + b"\nalveo-project-exit 1\n",
        _OK + b"\nalveo-project-exit 127\n",
        b"private diagnostic\nalveo-project-exit 0\n",
    ],
)
def test_missing_or_conflicting_exit_never_exposes_diagnostics(local_engine, monkeypatch, data):
    monkeypatch.setattr(testbox, "_container", lambda *_: data)
    with pytest.raises(ValueError) as error:
        checks.run(_IMAGE, _ARGV, _FILES, current=lambda: None)
    assert "private diagnostic" not in str(error.value)


@pytest.mark.parametrize(
    "xml",
    [
        b'<testsuite pending="1"><testcase name="pending"/></testsuite>',
        b'<testsuite><testcase name="one">failed</testcase></testsuite>',
        b'<testsuite><testcase name="one"/>failed</testsuite>',
        b'<testsuite><testcase name="one" disabled="true"/></testsuite>',
        b'<testsuite tests="1" failures="1"><testcase name="one"/></testsuite>',
        b"<testsuite>" * 14 + _OK + b"</testsuite>" * 14,
    ],
)
def test_unrecognised_report_is_never_green(xml):
    with pytest.raises(ValueError):
        checks._summary(xml, 0)


if __name__ == "__main__":
    for snapshot, status in (
        ({**_FILES, "sum.mjs": _FILES["sum.mjs"] + " " * 39000}, "passed"),
        ({**_FILES, "sum.mjs": "export const sum = (a,b) => a-b;"}, "failed"),
        (
            {
                **_FILES,
                "tests/demo.test.mjs": "import t from 'node:test'; t.skip('skipped',()=>{});",
            },
            "failed",
        ),
    ):
        result = checks.run(_IMAGE, _ARGV, snapshot, current=lambda: None)
        assert result == {"status": status, "tests": 1}
        print(result)

    for mode in ("alter", "symlink", "remove"):
        mutate = """
import fs from 'node:fs';
const path = 'sum.mjs';
fs.chmodSync(path, 0o600);
if (MODE === 'alter') {
    fs.appendFileSync(path, ' ');
} else if (MODE === 'symlink') {
    fs.renameSync(path, 'kept.mjs');
    fs.symlinkSync('kept.mjs', path);
} else {
    fs.unlinkSync(path);
}
""".replace("MODE", repr(mode))
        altered = {**_FILES, _ARGV[-1]: _FILES[_ARGV[-1]] + mutate}
        with pytest.raises(ValueError):
            checks.run(_IMAGE, _ARGV, altered, current=lambda: None)
        print(f"Rejected input change: {mode}")

    # A second runtime uses the same adapter, with no stack-specific host code.
    suite = """
import unittest
from xml.etree import ElementTree as ET
from arithmetic import add

class Check(unittest.TestCase):
    def test_sum(self):
        self.assertEqual(add(2, 3), 5)

outcome = unittest.TestResult()
unittest.defaultTestLoader.loadTestsFromTestCase(Check).run(outcome)
assert outcome.testsRun == 1
xml = ET.Element("testsuite", tests="1")
case = ET.SubElement(xml, "testcase", name="sum")
if not outcome.wasSuccessful():
    ET.SubElement(case, "failure")
print(ET.tostring(xml, encoding="unicode"))
raise SystemExit(0 if outcome.wasSuccessful() else 1)
"""
    for op, status in (("+", "passed"), ("-", "failed")):
        result = checks.run(
            testbox._IMAGE,
            ("/usr/local/bin/python", "-B", "check.py"),
            {"arithmetic.py": f"def add(a,b): return a {op} b", "check.py": suite},
            current=lambda: None,
        )
        assert result == {"status": status, "tests": 1}
        print(result)
