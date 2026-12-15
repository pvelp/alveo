"""Profile-specific preview, pins, transport and cleanup."""

import base64
import json

import pytest
from typer.testing import CliRunner

from alveo.cli import app
from alveo.providers.runtimes import testbox, web_tools


def test_separate_preparation(tmp_path, monkeypatch):
    root, store = tmp_path / "site", tmp_path / "store"
    root.mkdir()
    store.mkdir(mode=0o700)
    monkeypatch.setattr(web_tools, "_present", lambda *args: False)
    args = ["team", "web", "--root", str(root), "--store", str(store), "--profile"]
    result = CliRunner().invoke(app, [*args, "react"])
    assert result.exit_code == 0, result.output
    react = json.loads(result.stdout)
    assert react["state"] == "preview" and react["browser_pull"] and react["pull"]
    assert {p["name"] for p in react["packages"]} >= {"react", "react-dom", "playwright-core"}
    assert "next" not in {p["name"] for p in react["packages"]}
    plan = web_tools.provision(root, store, None, "next")
    names = {p["name"] for p in plan["packages"]}
    assert "next" in names and len([n for n in names if n.startswith("@next/swc-")]) == 1
    assert "esbuild-wasm" not in names
    with pytest.raises(ValueError):
        web_tools.provision(root, store, react["digest"], "next")
    with pytest.raises(ValueError):
        web_tools.provision(root, store, None, "browser")
    assert not list(store.iterdir())


def test_pins_distinct_and_both_phases_confined():
    assert testbox.profile_identity("web").endswith(
        "3dc3cfea170ccb0c32a836e01aacc1b876c164191032f2e080a097be330cc709"
    )
    assert testbox.profile_identity("next") != testbox.profile_identity("react")
    for phase in ("next", "react", "browser"):
        cmd = testbox._frontend_command(phase)
        assert {
            "--pull=never",
            "--network=none",
            "--user=65534:65534",
            "--read-only",
            "--cap-drop=ALL",
        } <= set(cmd)
        assert not any(c.startswith(("--volume", "--mount", "--publish")) for c in cmd)


@pytest.mark.parametrize(
    "path", ["../a.js", "/x.html", "a//b.js", ".env", "abc.exe", "a/../b.txt", "a%00.js"]
)
def test_invalid_static_output(path):
    with pytest.raises(ValueError):
        testbox._assets(json.dumps({"index.html": "YQ==", path: "YQ=="}).encode())


def test_build_output_must_be_unambiguous_and_bounded():
    for value in (
        b'{"index.html":"YQ==","index.html":"YQ=="}',
        b"{}",
        b'{"index.html":"$"}',
        json.dumps({"index.html": base64.b64encode(bytes(8388609)).decode()}).encode(),
    ):
        with pytest.raises(ValueError):
            testbox._assets(value)


def test_foreign_tool_cache_fails_before_running(tmp_path, monkeypatch):
    monkeypatch.setattr(web_tools, "_present", lambda *args: True)
    monkeypatch.setattr(web_tools, "check_native", lambda: None)
    monkeypatch.setattr(web_tools, "_download", lambda *_: pytest.fail("No download"))
    monkeypatch.setattr(testbox, "_container", lambda *_: pytest.fail("No execution"))
    tmp_path.chmod(0o700)
    for profile in ("react", "next"):
        with pytest.raises(ValueError):
            testbox.preflight(profile, store=tmp_path)
    for phase in ("react", "next", "browser"):
        pin = web_tools.packages(phase)[0]
        cache = tmp_path / pin.file
        cache.write_bytes(b"changed")
        cache.chmod(0o600)
        with pytest.raises(ValueError):
            web_tools.archives(tmp_path, profile=phase)


@pytest.mark.parametrize(
    "response", [b"passed 1\n", b"passed 8\n", b"failed 0\n", b"passed 4\nextra"]
)
def test_browser_counts_all_required_contexts(tmp_path, monkeypatch, response):
    monkeypatch.setattr(testbox, "_phase", lambda *a: response)
    with pytest.raises(ValueError):
        testbox.run_browser(
            {"index.html": b"page"},
            {"test.pw.json": [{"goto": "/"}, {"visible": "main"}]},
            store=tmp_path,
            current=lambda: None,
        )


@pytest.mark.parametrize("failure", ["none", "stale", "cleanup", "output"])
def test_stage_inputs_and_order(monkeypatch, tmp_path, failure):
    calls = []

    def invoke(phase, body, store, current, expected):
        calls.append(phase)
        if phase == "react":
            assert body == {"profile": "react", "files": {"main.jsx": "source"}}
            if failure == "cleanup":
                raise ValueError
            if failure == "output":
                return b'{"../file":"YQ=="}'
            if failure == "stale":
                current()
            return b'{"index.html":"YQ=="}'
        assert body == {"assets": {"index.html": "YQ=="}, "scenarios": {"blog.pw.json": steps}}
        return b"passed 4\n"

    def current():
        if failure == "stale":
            raise ValueError

    steps = [{"goto": "/"}, {"visible": "h1"}]
    monkeypatch.setattr(testbox, "_phase", invoke)
    files = {"main.jsx": "source", "blog.pw.json": json.dumps(steps)}
    if failure == "none":
        result = testbox.run_tests(files, "react", store=tmp_path, current=current)
        assert result == {"status": "passed", "tests": 4} and calls == ["react", "browser"]
    else:
        with pytest.raises(ValueError):
            testbox.run_tests(files, "react", store=tmp_path, current=current)
        assert calls == ["react"]


def test_next_only_native_directory_permits_execution():
    cmd = testbox._frontend_command("next")
    assert any(s.startswith("--tmpfs=/tmp:") and ",noexec," in s for s in cmd)
    assert any(s.startswith("--tmpfs=/opt/alveo-native:") and ",exec," in s for s in cmd)


def test_wrong_engine_architecture_cannot_consume_next_claim(tmp_path, monkeypatch):
    monkeypatch.setattr(web_tools.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(web_tools, "_present", lambda *a: True)
    monkeypatch.setattr(web_tools, "_docker", lambda *a, **k: (0, b"linux/amd64\n", b""))
    monkeypatch.setattr(web_tools, "archives", lambda *a, **k: {})
    with pytest.raises(ValueError, match="architecture"):
        testbox.preflight("next", store=tmp_path)
