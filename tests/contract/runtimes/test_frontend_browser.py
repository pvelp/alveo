"""Synthetic Chromium checks using the separately prepared, offline browser store."""

import os
from pathlib import Path

import pytest

from alveo.providers.runtimes import testbox

pytestmark = pytest.mark.skipif(
    not os.getenv("ALVEO_BROWSER_STORE"), reason="requires the approved offline browser toolchain"
)

_VIEWPORT = b'<!doctype html><meta name="viewport" content="width=device-width">'


def _check(
    assets: dict[str, bytes], scenarios: dict[str, list[dict[str, str]]]
) -> dict[str, object]:
    return testbox.run_browser(
        assets, scenarios, store=Path(os.environ["ALVEO_BROWSER_STORE"]), current=lambda: None
    )


def test_fresh_context_per_scenario_and_setting_with_real_interactions() -> None:
    assets = {
        "index.html": _VIEWPORT
        + b"""
        <input><button>Apply</button><h1>Ready</h1>
        <footer style="margin-top:200vh">End</footer>
        <a href="/about">About</a>
        <script type="module" src="/_next/static/main.js?v=1"></script>""",
        "_next/static/main.js": b"""
        if (localStorage.visited) throw Error('reused context');
        localStorage.visited = 'yes';
        console.log('passed 42');
        const find = name => document.querySelector(name);
        const data = await fetch('/about.txt?_rsc=token').then(r => r.text());
        find('button').onclick = () => {
          find('h1').innerText = data + ' ' + find('input').value + '!';
        };
        addEventListener('scroll', () => { find('footer').innerText = 'Scrolled'; });
        """,
        "about.txt": b"Hello",
        "about/index.html": _VIEWPORT + b'<a href="/more">More</a>',
        "more.html": _VIEWPORT + b"<p>Details</p>",
    }
    scenarios = {
        "input.pw.json": [
            {"goto": "/"},
            {"visible": "button"},
            {"fill": "input", "value": "Ada"},
            {"press": "button", "value": "Enter"},
            {"text": "h1", "value": "Hello Ada"},
            {"scroll": "footer"},
            {"text": "footer", "value": "Scrolled"},
        ],
        "links.pw.json": [
            {"goto": "/"},
            {"click": "a"},
            {"url": "/about"},
            {"click": "a"},
            {"text": "p", "value": "Details"},
            {"url": "/more"},
        ],
    }
    assert _check(assets, scenarios) == {"status": "passed", "tests": 8}


@pytest.mark.parametrize("device", ["min-width: 900px", "max-width: 500px"])
@pytest.mark.parametrize("motion", ["no-preference", "reduce"])
def test_horizontal_overflow_in_any_one_configuration_fails(device: str, motion: str) -> None:
    css = f"@media ({device}) and (prefers-reduced-motion: {motion}) {{h1 {{width:200vw}}}}"
    page = _VIEWPORT + b"<h1>Ready</h1><style>" + css.encode() + b"</style>"
    cases = {"layout.pw.json": [{"goto": "/"}, {"visible": "h1"}]}
    assert _check({"index.html": page}, cases) == {"status": "failed", "tests": 4}


@pytest.mark.parametrize(
    "markup",
    [
        b"<script>throw Error('private')</script>",
        b"<script>setTimeout(() => { throw Error('late') }, 50)</script>",
        b'<img src="/missing.png">',
        b"<script>fetch('https://outside.invalid/').catch(() => {})</script>",
        b"<script>fetch('/', {method:'POST'}).catch(() => {})</script>",
        b"<script>window.open('about:blank')</script>",
        b"<script>new WebSocket('wss://outside.invalid/')</script>",
        b"<script>new Worker(URL.createObjectURL(new Blob([''])))</script>",
        b"<script>navigator.serviceWorker.register('/sw.js').catch(() => {})</script>",
    ],
)
def test_invalid_page_cannot_pass_even_when_assertion_succeeds(markup: bytes) -> None:
    page = _VIEWPORT + b"<h1>Ready</h1>" + markup
    cases = {"checks.pw.json": [{"goto": "/"}, {"visible": "h1"}]}
    assert _check({"index.html": page}, cases) == {"status": "failed", "tests": 4}


@pytest.mark.parametrize("effect", [b"throw Error('late')", b"document.body.style.width='200vw'"])
def test_async_failure_after_last_interaction_fails(effect: bytes) -> None:
    page = _VIEWPORT + (b'<button onclick="setTimeout(() => {' + effect + b'}, 50)">Apply</button>')
    cases = {"apply.pw.json": [{"goto": "/"}, {"click": "button"}, {"visible": "button"}]}
    assert _check({"index.html": page}, cases) == {"status": "failed", "tests": 4}


def test_transient_success_cannot_publish_screenshots_of_a_failed_save() -> None:
    page = (
        _VIEWPORT
        + b"""
        <button>Save</button><h1>Ready</h1>
        <script>
        document.querySelector('button').onclick = () => {
          const heading = document.querySelector('h1');
          heading.innerText = 'Saved';
          setTimeout(() => { heading.innerText = 'Failed'; }, 150);
        };
        </script>"""
    )
    steps = [{"goto": "/"}, {"click": "button"}, {"text": "h1", "value": "Saved"}]
    captures: list[bytes] = []
    result = testbox.run_browser(
        {"index.html": page},
        {"save.pw.json": steps},
        store=Path(os.environ["ALVEO_BROWSER_STORE"]),
        current=lambda: None,
        save=captures.append,
    )
    assert result == {"status": "failed", "tests": 4}
    assert not captures


@pytest.mark.parametrize(
    "assertion",
    [{"text": "h1", "value": "Absent"}, {"visible": "p"}, {"url": "/wrong"}],
)
def test_assertion_failure_is_distinct_from_an_unverified_run(assertion: dict[str, str]) -> None:
    page = _VIEWPORT + b"<h1>Ready</h1><p hidden>Hidden</p>"
    cases = {"checks.pw.json": [{"goto": "/"}, assertion]}
    assert _check({"index.html": page}, cases) == {"status": "failed", "tests": 4}


@pytest.mark.parametrize("name", ["../bad.html", "/etc/passwd", "script.cjs", "a//b.css"])
def test_untrusted_asset_map_rejects_malformed_names_even_when_unused(name: str) -> None:
    assets = {"index.html": _VIEWPORT + b"<h1>Ready</h1>", name: b"ignored"}
    with pytest.raises(ValueError):
        _check(assets, {"checks.pw.json": [{"goto": "/"}, {"visible": "h1"}]})
