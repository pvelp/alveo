"""Recheck mutable runner inputs, but avoid duplicate preparation inside a request."""

import base64
import hashlib

import pytest
from test_balanced import change, configured, result, runner, start
from test_team_chat import COORD

from alveo.bootstrap.start_environment import environment
from alveo.orchestration.chat_cycle import Cycle, progress
from alveo.orchestration.chat_session import Session, request
from alveo.providers.runtimes import testbox, web_tools


@pytest.fixture
def ready(tmp_path, monkeypatch):
    root, store = tmp_path / "app", tmp_path / "private"
    root.mkdir()
    store.mkdir(mode=0o700)
    inspections = []

    def inspect(argv, *args):
        assert argv[-5:-1] == ("image", "inspect", "--format", "{{.Id}}")
        inspections.append(argv[-1])
        return 0, b"sha256:" + b"a" * 64 + b"\n", b""

    for runtime in (web_tools, testbox):
        monkeypatch.setattr(runtime, "_run", inspect)
    monkeypatch.setattr(testbox, "_docker", lambda: "/usr/bin/docker")
    monkeypatch.setattr(web_tools, "_pull", lambda *args: pytest.fail("unexpected pull"))
    monkeypatch.setattr(web_tools, "_download", lambda *args: pytest.fail("unexpected download"))
    return root, store, inspections


def test_reuse_ready_unittest_store_checks_docker_once_per_approval(ready):
    root, store, inspections = ready
    plan = environment(root, store, "unittest")
    assert inspections == [testbox._IMAGE]
    for _ in range(2):
        inspections.clear()
        assert environment(root, store, "unittest", plan["digest"])["prepared"]
        assert inspections == [testbox._IMAGE]


def test_fresh_journal_creation_requires_final_readiness_check(ready):
    root, store, inspections = ready
    store = store.with_name("new")
    plan = environment(root, store, "unittest")
    inspections.clear()
    assert environment(root, store, "unittest", plan["digest"])["prepared"]
    assert inspections == [testbox._IMAGE] * 2


def test_missing_image_blocks_reuse_before_any_pull(ready, monkeypatch):
    root, store, _ = ready
    plan = environment(root, store, "unittest")
    monkeypatch.setattr(web_tools, "_present", lambda image: False)
    with pytest.raises(ValueError, match="changed"):
        environment(root, store, "unittest", plan["digest"])


@pytest.mark.parametrize("profile", ["web", "react", "next"])
def test_warm_web_setup_skips_provisioning_but_confirms_archives(ready, monkeypatch, profile):
    root, store, inspections = ready
    phases = [profile] if profile == "web" else [profile, "browser"]
    native = []
    monkeypatch.setattr(web_tools, "check_native", lambda: native.append(1))

    def packages(phase):
        digest = base64.b64encode(hashlib.sha512(phase.encode()).digest()).decode()
        return (web_tools.Package(phase, "1.0", digest),)

    monkeypatch.setattr(web_tools, "packages", packages)
    for phase in phases:
        archive = store / packages(phase)[0].file
        archive.write_bytes(phase.encode())
        archive.chmod(0o600)
    plan = environment(root, store, profile)
    inspections.clear()
    native.clear()
    assert environment(root, store, profile, plan["digest"])["prepared"]
    images = [web_tools.IMAGE] + ([] if profile == "web" else [web_tools.BROWSER])
    assert inspections == images * 2
    assert len(native) == (2 if profile == "next" else 0)
    archive.write_bytes(b"changed")
    with pytest.raises(ValueError):
        environment(root, store, profile, plan["digest"])


def test_same_profile_command_is_hashed_once_per_chat_request(tmp_path, monkeypatch):
    paths = configured(tmp_path)
    group, op = start(paths)
    result(paths, op, change())
    runner(monkeypatch, "passed")
    sha = hashlib.sha256
    checks = []

    def measure(data=b"", **kwargs):
        if data == "\0".join(testbox._COMMAND).encode():
            checks.append(data)
        return sha(data, **kwargs)

    monkeypatch.setattr(hashlib, "sha256", measure)
    session = Session()
    with request(session, None):
        reply = progress(*paths, Cycle(coordinator=COORD, group=group))
        assert (reply["state"], reply["step"]) == ("refresh", "review")
        assert len(checks) == 1
        original = testbox.profile_identity("unittest")
        assert len(checks) == 1
        with monkeypatch.context() as patch:
            patch.setattr(testbox, "_COMMAND", (*testbox._COMMAND, "different"))
            assert testbox.profile_identity("unittest") != original
        assert testbox.profile_identity("web") != original
    with request(session, None):
        assert testbox.profile_identity("unittest") == original
        assert len(checks) == 3


def test_web_pin_refreshes_even_inside_one_request(monkeypatch):
    with request(Session(), None):
        before = testbox.profile_identity("web")
        with monkeypatch.context() as patch:
            patch.setattr(web_tools, "PACKAGES", web_tools.PACKAGES[:-1])
            assert testbox.profile_identity("web") != before
        assert testbox.profile_identity("web") == before


def test_active_chat_never_reuses_previous_preflight(ready, monkeypatch):
    _, _, inspections = ready
    with request(Session(), None):
        testbox.preflight("unittest")
        assert inspections == [testbox._IMAGE]
        monkeypatch.setattr(testbox, "_run", lambda *args: (1, b"", b"missing"))
        with pytest.raises(ValueError, match="Docker"):
            testbox.preflight("unittest")
