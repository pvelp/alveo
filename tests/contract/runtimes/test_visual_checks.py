"""Private, explicitly approved observations of a selected synthetic site."""

import json
import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.cli import app
from alveo.providers.runtimes import testbox, web_tools

_CASE = '{"path":"/","actions":[{"click":"button"}],"expect":{"text":"h1","value":"Lilac"}}'
_PAGE = (
    '<meta name="viewport" content="width=device-width">'
    "<button onclick=\"document.querySelector('h1').innerText='Lilac'\">Open</button>"
    "<h1>Private content</h1>"
)


def invoke(*args, case=_CASE, error=False):
    result = CliRunner().invoke(app, ["team", "checks", *args], input=case)
    if error:
        assert result.exit_code == 2, result.output
        assert "Private content" not in result.output
        assert "Lilac" not in result.output
        return result.output
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)


@pytest.fixture
def site(tmp_path):
    root, store = tmp_path.resolve() / "site", tmp_path.resolve() / "private"
    root.mkdir()
    store.mkdir(mode=0o700)
    page = root / "index.html"
    page.write_text(_PAGE)
    return ["--root", str(root), "--file", page.name, "--store", str(store)], page, store


def test_generate_reviewable_test_and_playwright_scenario_without_project():
    proposal = invoke()
    assert proposal["state"] == "draft"
    assert proposal["test"] == {
        "given": "Open /",
        "when": ["Click button"],
        "then": "h1 contains Lilac",
    }
    assert proposal["scenario.pw.json"] == [
        {"goto": "/"},
        {"click": "button"},
        {"text": "h1", "value": "Lilac"},
    ]
    assert "digest" not in proposal
    assert invoke(case='{"path":"/help","expect":{"visible":"main"}}')["test"]["then"] == (
        "main is visible"
    )


@pytest.mark.parametrize(
    "case",
    [
        '{"path":"//other","expect":{"visible":"h1"}}',
        '{"path":"/","expect":{"click":"button"}}',
        '{"path":"/","actions":[{"evaluate":"run()"}],"expect":{"url":"/login"}}',
        '{"path":"/","actions":[{"url":"/login"}],"expect":{"url":"/"}}',
        '{"path":"/","expect":{"visible":"#ok; node script.js"}}',
        '{"path":"/","expect":{"visible":"main"},"command":"node script.js"}',
        '{"path":"/","path":"/other","expect":{"visible":"main"}}',
        '{"path":"/","expect":{"text":"h1","value":"token\\u003dLilac"}}',
        '{"path":"/","expect":{"text":"h1","value":" "}}',
        "[]",
        " " * 24001,
    ],
)
def test_invalid_or_executable_behavior_never_generates_a_draft(case):
    assert "behavior" in invoke(case=case, error=True)


def test_preview_is_read_only_and_approval_binds_to_exact_run(site, monkeypatch):
    args, page, store = site
    monkeypatch.setattr(testbox, "_phase", lambda *a: pytest.fail("No run"))
    monkeypatch.setattr(web_tools, "_present", lambda *a: pytest.fail("No Docker"))
    digest = invoke(*args)["digest"]
    assert invoke(*args)["screenshots"] is False
    assert "approval" in invoke(*args, "--screenshots", "--approve-plan", digest, error=True)
    assert "approval" in invoke(
        *args, "--approve-plan", digest, case=_CASE.replace("Lilac", "Other"), error=True
    )
    page.write_text("changed")
    assert "approval" in invoke(*args, "--approve-plan", digest, error=True)
    page.write_text(_PAGE)
    store.rename(store.with_suffix(".old"))
    store.mkdir(mode=0o700)
    assert "approval" in invoke(*args, "--approve-plan", digest, error=True)
    assert not list(store.iterdir())


def test_no_store_in_checkout_and_no_symlink_sources(site):
    args, page, store = site
    private = page.parent / "private"
    private.mkdir(mode=0o700)
    invoke(*args[:-1], str(private), error=True)
    page.unlink()
    page.symlink_to(store / "target")
    (store / "target").write_text(_PAGE)
    invoke(*args, error=True)
    invoke("--screenshots", error=True)


def test_missing_cache_cannot_trigger_a_download_or_a_capture(site, monkeypatch):
    args, _, store = site
    monkeypatch.setattr(web_tools, "_present", lambda *a: True)
    monkeypatch.setattr(web_tools, "_download", lambda *a: pytest.fail("No download"))
    monkeypatch.setattr(testbox, "_container", lambda *a, **k: pytest.fail("No execution"))
    digest = invoke(*args, "--screenshots")["digest"]
    invoke(*args, "--screenshots", "--approve-plan", digest, error=True)
    assert not list(store.iterdir())


@pytest.mark.skipif(not os.getenv("ALVEO_BROWSER_STORE"), reason="requires approved browser tools")
def test_offline_capture_only_on_success_and_explicit_consent(site):
    args, page, store = site
    archives = web_tools.archives(Path(os.environ["ALVEO_BROWSER_STORE"]), profile="browser")
    for package in web_tools.packages("browser"):
        path = store / package.file
        path.write_bytes(archives[package.name])
        path.chmod(0o600)
    before = set(store.iterdir())

    def run(*extra, case=_CASE):
        plan = invoke(*args, *extra, case=case)
        return invoke(*args, *extra, "--approve-plan", plan["digest"], case=case)

    assert run() == {"state": "passed", "tests": 4}
    failed = run("--screenshots", case=_CASE.replace("Lilac", "Missing"))
    assert failed == {"state": "failed", "tests": 4}
    assert set(store.iterdir()) == before
    result = run("--screenshots")
    assert result["state"] == "passed" and result["tests"] == 4
    assert set(result) == {"state", "tests", "directory"}
    directory = Path(result["directory"])
    assert directory.parent == store and directory.stat().st_mode & 0o077 == 0
    assert set(store.iterdir()) - before == {directory}
    assert {file.name for file in directory.iterdir()} == {
        "desktop.png",
        "desktop-reduced.png",
        "phone.png",
        "phone-reduced.png",
    }
    for file in directory.iterdir():
        assert file.stat().st_mode & 0o077 == 0
        data = file.read_bytes()
        assert data.startswith(b"\x89PNG\r\n\x1a\n")
        assert int.from_bytes(data[16:20], "big") == (390 if "phone" in file.name else 1280)
    assert page.read_text() == _PAGE and list(page.parent.iterdir()) == [page]


def test_typing_navigation_and_scroll_are_compiled_as_data():
    draft = invoke(
        case=json.dumps(
            {
                "path": "/search",
                "actions": [
                    {"scroll": "input"},
                    {"fill": "input", "value": "blue"},
                    {"press": "input", "value": "Enter"},
                ],
                "expect": {"url": "/results?color=blue"},
            }
        )
    )
    assert draft["test"] == {
        "given": "Open /search",
        "when": ["Scroll to input", "Fill input with blue", "Press Enter on input"],
        "then": "URL is /results?color=blue",
    }


def test_reject_unsupported_profile_even_without_a_snapshot():
    invoke("--profile", "unittest", error=True)


@pytest.mark.parametrize(
    "reply", [b"failed 4\njunk", b"passed 4\n", b"passed 4\n\xff\xff\xff\xffinvalid"]
)
def test_failed_or_malformed_image_sets_never_reach_disk(site, monkeypatch, reply):
    args, _, store = site
    monkeypatch.setattr(web_tools, "_present", lambda *a: True)
    monkeypatch.setattr(testbox, "_phase", lambda *a: reply)
    digest = invoke(*args, "--screenshots")["digest"]
    invoke(*args, "--screenshots", "--approve-plan", digest, error=True)
    assert not list(store.iterdir())


def test_capture_publication_aborts_on_drift_and_preserves_prior_results(site):
    from alveo.providers.runtimes.visual_checks import _publish
    from alveo.storage import owner_storage_location

    _, _, store = site
    location = owner_storage_location(store)

    def changed():
        raise ValueError("Source changed")

    with pytest.raises(ValueError):
        _publish(location, "review", {"phone.png": b"private"}, changed)
    assert not list(store.iterdir())
    earlier = store / "review"
    earlier.mkdir()
    (earlier / "old").write_bytes(b"earlier")
    with pytest.raises(ValueError):
        _publish(location, "review", {"phone.png": b"private"}, lambda: None)
    assert list(store.iterdir()) == [earlier]
    assert (earlier / "old").read_bytes() == b"earlier"
