"""Offline installer boundary tests. The native host has a separate macOS probe."""

import platform
import runpy
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

CATALOG = Path(__file__).parents[2] / "integrations/codex"
SCRIPT = CATALOG / "setup.py"


def test_missing_host_falls_back_without_profile_changes(tmp_path):
    result = subprocess.run(
        [sys.executable, "-I", SCRIPT, "--install"],
        cwd=tmp_path,
        env={"PATH": str(tmp_path), "HOME": str(tmp_path)},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode and "alveo start --guide" in result.stderr
    assert not list(tmp_path.iterdir())


@pytest.fixture
def setup(tmp_path):
    root = tmp_path / "trusted catalog"
    shutil.copytree(CATALOG, root)
    configure = runpy.run_path(str(root / "setup.py"))["configure"]
    return root, lambda action, host: configure(action, host, tmp_path)


@pytest.mark.parametrize("extra", ["hook", "linked", "modified"])
def test_check_payload_before_contacting_host(setup, extra):
    root, configure = setup
    plugin = root / "plugins/alveo"
    if extra == "linked":
        (plugin / "extra").symlink_to(plugin)
    elif extra == "hook":
        (plugin / ".mcp.json").write_text("{}")
    else:
        (plugin / "skills/alveo-start/SKILL.md").write_text("different")
    with pytest.raises(ValueError, match="catalog"):
        configure("install", lambda *args: pytest.fail(str(args)))


@pytest.mark.parametrize("mode", ["preview", "install", "remove"])
def test_mismatched_marketplace_never_replaced(setup, mode):
    _, configure = setup

    def host(*args):
        if args == ("marketplace", "list"):
            return {"marketplaces": [{"name": "alveo-local", "root": "/other"}]}
        if args == ("list",):
            return {"installed": []}
        pytest.fail(str(args))

    with pytest.raises(ValueError, match="marketplace"):
        configure(mode, host)


def test_preview_only_lists_and_unknown_host_response_stops(setup):
    _, configure = setup
    calls = []

    def host(*args):
        calls.append(args)
        return {("marketplace", "list"): {"marketplaces": []}, ("list",): {"installed": []}}.get(
            args, {}
        )

    assert "install" in configure("preview", host)
    assert len(calls) == 2
    with pytest.raises(ValueError):
        configure("install", host)
    assert calls[-1][0:2] == ("marketplace", "add")
    assert len(calls) == 5
    with pytest.raises(ValueError):
        configure("install", lambda *args: {})


@pytest.mark.parametrize("flag", ["--i", "--r"])
def test_abbreviated_actions_are_never_consent(flag, tmp_path):
    result = subprocess.run(
        [sys.executable, "-I", SCRIPT, flag],
        cwd=tmp_path,
        env={"PATH": str(tmp_path), "HOME": str(tmp_path)},
        capture_output=True,
        timeout=10,
    )
    assert result.returncode == 2


def test_reuse_known_marketplace_but_preserve_unmanaged_cache(setup, tmp_path):
    root, configure = setup
    market = {
        "name": "alveo-local",
        "root": str(root),
        "marketplaceSource": {"sourceType": "local", "source": str(root)},
    }

    def host(*args):
        return {("marketplace", "list"): {"marketplaces": [market]}, ("list",): {"installed": []}}[
            args
        ]

    preview = configure("preview", host)
    assert "Reuse" in preview and "--remove" in preview
    stale = tmp_path / "plugins/cache/alveo-local/alveo/0.1.0"
    stale.mkdir(parents=True)
    (stale / "keep").write_text("private")
    with pytest.raises(ValueError, match="cache"):
        configure("install", host)
    assert (stale / "keep").read_text() == "private"


def test_interrupted_registration_reconciles_before_retry(setup, capsys):
    root, configure = setup
    markets = []
    writes = []

    def host(*args):
        if args == ("marketplace", "list"):
            return {"marketplaces": markets}
        if args == ("list",):
            return {"installed": []}
        writes.append(args)
        if args == ("marketplace", "add", str(root)):
            markets.append(
                {
                    "name": "alveo-local",
                    "root": str(root),
                    "marketplaceSource": {"sourceType": "local", "source": str(root)},
                }
            )
            return {"marketplaceName": "alveo-local", "installedRoot": str(root)}
        raise subprocess.TimeoutExpired("codex", 20)

    with pytest.raises(subprocess.TimeoutExpired):
        configure("install", host)
    assert "Marketplace registered" in capsys.readouterr().err
    assert "Reuse" in configure("preview", host)
    assert writes == [("marketplace", "add", str(root)), ("add", "alveo@alveo-local")]
    with pytest.raises(subprocess.TimeoutExpired):
        configure("install", host)
    assert writes[2:] == [("add", "alveo@alveo-local")]


@pytest.mark.parametrize(
    "reported",
    [
        b"codex-cli 0.46.0",
        b"codex-cli 0.180.0-alpha.5.10",
        b"codex-cli 0.180.0-alpha.5",
        b"codex-cli 0.180.0",
        b"codex-cli 0.175.00",
        b"codex-cli 0.175.0\nextra",
    ],
)
def test_wrong_client_stops_before_plugin_access(monkeypatch, tmp_path, reported):
    run = runpy.run_path(str(SCRIPT))["run"]
    calls = []

    def version(command, **kwargs):
        calls.append(command)
        assert kwargs["env"]["CODEX_HOME"] == str(tmp_path.resolve())
        return subprocess.CompletedProcess(command, 0, stdout=reported)

    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    monkeypatch.setattr(subprocess, "run", version)
    with pytest.raises(ValueError, match="0.175.0"):
        run("install", ["codex"])
    assert calls == [["codex", "--version"]]


@pytest.mark.parametrize("reported", ["0.175.0", "0.180.0-alpha.5.1"])
def test_exact_discovery_versions_share_the_read_only_preview(monkeypatch, tmp_path, reported):
    run = runpy.run_path(str(SCRIPT))["run"]
    calls = []

    def invoke(command, **kwargs):
        calls.append(command[1:])
        assert kwargs["env"]["CODEX_HOME"] == str(tmp_path.resolve())
        output = {
            ("--version",): f"codex-cli {reported}\n".encode(),
            ("plugin", "marketplace", "list", "--json"): b'{"marketplaces":[]}',
            ("plugin", "list", "--json"): b'{"installed":[]}',
        }[tuple(command[1:])]
        return subprocess.CompletedProcess(command, 0, stdout=output)

    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    monkeypatch.setattr(subprocess, "run", invoke)
    assert "Ready to install" in run("preview", ["/explicit/tool"])
    assert calls == [
        ["--version"],
        ["plugin", "marketplace", "list", "--json"],
        ["plugin", "list", "--json"],
    ]
    assert not list(tmp_path.iterdir())


def test_explicit_chatgpt_target_is_exclusive_with_a_client_path(tmp_path):
    result = subprocess.run(
        [sys.executable, "-I", SCRIPT, "--chatgpt", "--codex", "/bin/false"],
        cwd=tmp_path,
        env={"HOME": str(tmp_path), "PATH": str(tmp_path)},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 2 and "not allowed with argument" in result.stderr
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("kind", ["missing", "link", "replaced", "unsigned", "expected", "intel"])
def test_verify_selected_desktop_client_before_invoking(kind, tmp_path, monkeypatch):
    import hashlib

    target = runpy.run_path(str(SCRIPT))["chatgpt_binary"]
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(platform, "machine", lambda: "x86_64" if kind == "intel" else "arm64")
    binary = tmp_path.resolve() / "client"
    contents = b"local-test-data"
    expected = hashlib.sha256(contents).hexdigest()
    if kind == "link":
        sibling = binary.with_name("other")
        sibling.write_bytes(contents)
        sibling.chmod(0o700)
        binary.symlink_to(sibling)
    elif kind != "missing":
        binary.write_bytes(contents if kind != "replaced" else b"different")
        binary.chmod(0o700)
    monkeypatch.setitem(target.__globals__, "CHATGPT_BINARY", binary)
    monkeypatch.setitem(target.__globals__, "CHATGPT_SHA256", expected)
    verified = []

    def invoke(command, **kwargs):
        assert [str(i) for i in command] == [
            "/usr/bin/codesign",
            "--verify",
            "--strict",
            str(binary),
        ]
        assert kwargs["check"] and kwargs["timeout"] <= 20
        verified.append(True)
        if kind == "unsigned":
            raise subprocess.CalledProcessError(1, command)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, "run", invoke)
    if kind == "expected":
        assert Path(target()[0]) == binary
    else:
        with pytest.raises((ValueError, subprocess.CalledProcessError)):
            target()
    assert verified == ([True] if kind in ("unsigned", "expected") else [])


@pytest.mark.parametrize("when", ["signature", "older", "list", "registration"])
def test_selected_bundle_update_never_switches_to_a_different_client(tmp_path, monkeypatch, when):
    import hashlib

    main = runpy.run_path(str(SCRIPT))["main"]
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(platform, "machine", lambda: "arm64")
    monkeypatch.setattr(sys, "argv", ["setup.py", "--chatgpt", "--install"])
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    binary = tmp_path.resolve() / "client"
    contents = b"local-test-data"
    binary.write_bytes(contents)
    binary.chmod(0o700)
    monkeypatch.setitem(main.__globals__, "CHATGPT_BINARY", binary)
    monkeypatch.setitem(main.__globals__, "CHATGPT_SHA256", hashlib.sha256(contents).hexdigest())
    calls = []

    def replace():
        updated = binary.with_name("new-client")
        updated.write_bytes(contents)
        updated.chmod(0o700)
        updated.replace(binary)

    def invoke(command, **kwargs):
        if command[0] == "/usr/bin/codesign":
            if when == "signature":
                replace()
            return subprocess.CompletedProcess(command, 0)
        calls.append(command[1:])
        if command[1] == "--version":
            if when == "list":
                replace()
            answer = b"codex-cli 0.175.0" if when == "older" else b"codex-cli 0.180.0-alpha.5.1"
        elif command[2] == "marketplace" and command[3] == "list":
            if when == "registration":
                replace()
            answer = b'{"marketplaces":[]}'
        else:
            pytest.fail("A changed bundle must not be used by a later command")
        return subprocess.CompletedProcess(command, 0, stdout=answer)

    monkeypatch.setattr(subprocess, "run", invoke)
    with pytest.raises(SystemExit):
        main()
    assert len(calls) == {"signature": 0, "older": 1, "list": 1, "registration": 2}[when]
