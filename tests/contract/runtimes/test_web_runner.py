"""Synthetic web cases. ALVEO_WEB_STORE opts into pinned local Docker and tools."""

import os
from pathlib import Path

import pytest

from alveo.providers.runtimes import testbox

pytestmark = pytest.mark.skipif(
    not os.getenv("ALVEO_WEB_STORE"), reason="requires the approved offline web toolchain"
)

_PASS = "import test from 'node:test'; test('ok', () => {});"


def _check(files: dict[str, str]) -> dict[str, object]:
    store = Path(os.environ["ALVEO_WEB_STORE"])
    return testbox.run_tests(files, "web", current=lambda: None, store=store)


def test_builds_browser_entries_and_counts_only_node_tests() -> None:
    files = {
        "pages/index.html": (
            '<!doctype html><link rel="stylesheet" href="/styles/main.css?v=1">'
            '<script type="module" src="../src/main.ts"></script>'
            '<script type="module">import "../src/main.ts"</script>'
            '<a href="#top">up</a>'
        ),
        "styles/main.css": '@import "./base.css"; body { color: red }',
        "styles/base.css": "body { margin: 0 }",
        "src/main.ts": ('import { add } from "./add.ts"; document.title = String(add(1, 2));'),
        "src/add.ts": "export const add = (a: number, b: number) => a + b;",
        "tests/math.test.ts": (
            'import { add } from "../src/add.ts"; import test from "node:test";'
            'import assert from "node:assert/strict";'
            'test("sum", () => assert.equal(add(3, 5), 8));'
        ),
        "server.cjs": '// @ts-nocheck\nmodule.exports = require("node:fs").existsSync;',
        "server.test.cjs": (
            'const test = require("node:test"); const exists = require("./server.cjs");'
            'test("selected", () => require("node:assert")(exists("server.cjs")));'
            'console.error("private diagnostic"); console.log("passed 42");'
        ),
    }
    assert _check(files) == {"status": "passed", "tests": 2}


@pytest.mark.parametrize(
    "source",
    [
        "console.log('passed 42')",
        "import test from 'node:test'; test.skip('skip', () => {})",
        "import test from 'node:test'; test.todo('later')",
        "import test from 'node:test'; test('early', () => process.exit(0))",
        "import test from 'node:test'; test('fail', () => { throw Error('private') })",
        "import { describe } from 'node:test'; describe('empty', () => {})",
    ],
)
def test_each_explicit_suite_must_report_complete_results(source: str) -> None:
    files = {"first.test.js": _PASS, "second.test.mjs": source}
    assert _check(files)["status"] == "failed"


def test_one_suite_cannot_rewrite_later_tests() -> None:
    files = {
        "a.test.js": (
            'import fs from "node:fs"; try { fs.writeFileSync("b.test.js", '
            f'"{_PASS}"); }} catch {{}} ' + _PASS
        ),
        "b.test.js": "import test from 'node:test'; test('fail', () => { throw 1 })",
    }
    assert _check(files) == {"status": "failed", "tests": 2}


def test_interrupted_worker_cannot_supply_a_verified_result() -> None:
    with pytest.raises(ValueError):
        _check({"worker.test.js": "process.kill(process.pid, 'SIGKILL')"})


@pytest.mark.parametrize(
    "markup, status",
    [
        ("<title>Lilac</title>", "passed"),
        ('<base href="index.html">', "failed"),
        ('<img srcset="image.png 2x">', "failed"),
        ('<iframe srcdoc="inline"></iframe>', "failed"),
    ],
)
def test_html_reference_boundaries(markup: str, status: str) -> None:
    report = _check({"ok.test.js": _PASS, "index.html": markup})
    assert report == {"status": status, "tests": int(status == "passed")}


@pytest.mark.parametrize(
    "broken",
    [
        {"index.html": '<script src="unknown.js"></script>'},
        {"index.html": '<link rel="stylesheet" href="missing.css">'},
        {"index.html": '<script src="https://invalid.example/main.js"></script>'},
        {"index.html": '<a href="missing.html">next</a>'},
        {"index.html": '<script src="app.js" src="app.js"></script>', "app.js": ""},
        {"index.html": "<script>const = ;</script>"},
        {"theme.css": "body { color: red"},
        {"theme.css": '@import "./missing.css";'},
        {"index.html": '<script src="app.js"></script>', "app.js": 'import "node:fs"'},
        {"index.html": '<script src="app.js"></script>', "app.js": 'import "./missing.js"'},
        {"index.html": '<script src="app.js"></script>', "app.js": 'import "parse5"'},
        {"unused.ts": "export const x: number = 'str';"},
        {"disabled.mts": "// @ts-nocheck\nexport const x: number = 'str';"},
        {"unused.ts": "export function identity(x) { return x }"},
        {"unused.js": "export const = 1;"},
    ],
)
def test_static_checks_block_an_otherwise_green_suite(broken: dict[str, str]) -> None:
    assert _check({"ok.test.js": _PASS, **broken}) == {"status": "failed", "tests": 0}
