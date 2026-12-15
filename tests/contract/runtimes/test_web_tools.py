"""Approved local acquisition and immutable web archive cache."""

import base64
import hashlib
import json
import os
import re

import pytest
from typer.testing import CliRunner

from alveo.cli import app
from alveo.providers.runtimes import web_tools as web


@pytest.fixture
def scope(tmp_path, monkeypatch):
    store = tmp_path / "store"
    root = tmp_path / "root"
    for path in (root, store):
        path.mkdir(mode=0o700)
    calls = []

    def download(package):
        calls.append(package.name)
        return b"known"

    monkeypatch.setattr(
        web,
        "PACKAGES",
        (web.Package("one", "1.0", base64.b64encode(hashlib.sha512(b"known").digest()).decode()),),
    )
    monkeypatch.setattr(web, "_download", download)
    monkeypatch.setattr(web, "_present", lambda: "pull" in calls)
    monkeypatch.setattr(web, "_pull", lambda: calls.append("pull"))
    return root, store, calls


def test_preview_approval_drift_and_reuse(scope):
    root, store, calls = scope
    args = ["team", "web", "--root", str(root), "--store", str(store)]

    def invoke(*extra):
        result = CliRunner().invoke(app, args + list(extra))
        assert not result.exit_code, result.output
        return json.loads(result.stdout)

    p = invoke()
    assert p["state"] == "preview" and not calls and not list(store.iterdir())
    archive = "https://registry.npmjs.org/one/-/one-1.0.tgz"
    assert p["download"] == [archive]
    assert [package["url"] for package in p["packages"]] == [archive]
    assert re.fullmatch(r"docker\.io/library/node:24-bookworm-slim@sha256:[a-f0-9]{64}", p["image"])
    with pytest.raises(ValueError):
        web.provision(root, store, "wrong")
    assert not calls
    assert invoke("--approve-plan", p["digest"])["state"] == "ready"
    assert invoke()["state"] == "ready"
    assert web.archives(store) == {"one": b"known"} and calls == ["one", "pull"]
    with pytest.raises(ValueError):
        web.provision(root, store, p["digest"])


@pytest.mark.parametrize("damage", ["hardlink", "symlink", "public", "modified"])
def test_damage_stops_cache_reads_and_repair(scope, damage):
    root, store, calls = scope
    web.provision(root, store, web.provision(root, store, None)["digest"])
    (target,) = store.iterdir()
    if damage == "hardlink":
        os.link(target, root / "copy")
    elif damage == "symlink":
        target.rename(root / "copy")
        target.symlink_to(root / "copy")
    elif damage == "public":
        target.chmod(0o644)
    else:
        target.write_bytes(b"other")
    with pytest.raises(ValueError):
        web.archives(store)
    with pytest.raises(ValueError):
        web.provision(root, store, None)
    assert calls == ["one", "pull"]


def test_changed_store_and_mismatched_download_fail_closed(scope, monkeypatch):
    root, store, calls = scope
    old = web.provision(root, store, None)
    store.rename(root / "old")
    store.mkdir(mode=0o700)
    with pytest.raises(ValueError):
        web.provision(root, store, old["digest"])
    with pytest.raises(ValueError):
        web.provision(root, root, None)
    assert not calls
    monkeypatch.setattr(web, "_download", lambda package: b"corrupt")
    with pytest.raises(ValueError):
        web.provision(root, store, web.provision(root, store, None)["digest"])
    assert not list(store.iterdir()) and not calls


def test_no_implicit_fetch(scope):
    _, store, calls = scope
    with pytest.raises(ValueError):
        web.archives(store)
    assert not calls and not list(store.iterdir())


def test_web_cannot_downgrade_python_or_run_an_unpinned_command(tmp_path, monkeypatch):
    from alveo.providers.runtimes import testbox

    assert testbox.profile_identity("unittest").endswith(
        "108ccc93ac30fefeb9dd32d342bbd7c00ed7f3fa11e5154033fcc774f953f204"
    )
    assert web.IMAGE in testbox.profile_identity("web")
    cmd = testbox._web_command()
    assert {
        "--pull=never",
        "--network=none",
        "--read-only",
        "--user=65534:65534",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--log-driver=none",
    } <= set(cmd)
    assert not any(v.startswith(("--volume", "--mount", "--env")) for v in cmd)
    monkeypatch.setattr(testbox, "_observe", lambda *a, **k: pytest.fail("Docker must not run"))
    for files in ({"app.py": "x=1"}, {"package.json": "{}"}, {"x.test.js": "console.log('x')"}):
        with pytest.raises(ValueError):
            testbox.run_tests(files, "web", current=lambda: None, store=tmp_path)


def test_pinned_download_uses_registry_https_and_refuses_redirects():
    from unittest.mock import patch

    package = web.Package("@types/example", "1.2.3", "")
    with patch.object(web.http.client, "HTTPSConnection", autospec=True) as connect:
        conn = connect.return_value
        response = conn.getresponse.return_value.__enter__.return_value
        response.status = 302
        with pytest.raises(ValueError, match="unavailable"):
            web._download(package)
        connect.assert_called_once_with("registry.npmjs.org", timeout=30)
        conn.request.assert_called_once_with("GET", "/@types/example/-/example-1.2.3.tgz")
        response.read.assert_not_called()
        conn.close.assert_called_once_with()
