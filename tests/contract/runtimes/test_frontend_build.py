"""Opt in to synthetic production builds and Chromium with the offline tool store."""

import os
from pathlib import Path

import pytest

from alveo.providers.runtimes import testbox

pytestmark = pytest.mark.skipif(
    not os.getenv("ALVEO_BROWSER_STORE"), reason="requires approved offline browser tools"
)


def _check(profile: str, files: dict[str, str]) -> dict[str, object]:
    return testbox.run_tests(
        {**files, "site.pw.json": '[{"goto":"/"},{"visible":"h1"}]'},
        profile,
        store=Path(os.environ["ALVEO_BROWSER_STORE"]),
        current=lambda: None,
    )


_REACT = (
    'import {createRoot} from "react-dom/client";'
    'createRoot(document.getElementById("root")).render(<h1>Home</h1>);'
)
_PAGE = "export default function Home() {return <h1>Home</h1>}"


def test_react_loads_typed_components_and_scoped_styles() -> None:
    files = {
        "src/main.tsx": (
            'import {createRoot} from "react-dom/client";'
            'import {Home} from "./Home";'
            'import "./global.css";'
            'createRoot(document.getElementById("root")!).render(<Home title="Home"/>);'
        ),
        "src/Home.tsx": (
            'import styles from "./Home.module.css";'
            "export function Home({title}: {title: string}) {"
            "return <h1 className={styles.title}>{title}</h1>}"
        ),
        "src/global.css": "h1 {display: none}",
        "src/Home.module.css": ".title {display: block}",
    }
    assert _check("react", files) == {"status": "passed", "tests": 4}


def test_react_root_entry_with_automatic_jsx() -> None:
    assert _check("react", {"main.jsx": _REACT}) == {"status": "passed", "tests": 4}


def test_next_builds_app_router_and_keeps_build_output_private() -> None:
    files = {
        "app/layout.tsx": (
            "export default function Layout({children}: {children: React.ReactNode}) {"
            "return <html><body>{children}</body></html>}"
        ),
        "app/page.tsx": 'console.log("failed"); console.error("build diagnostic");' + _PAGE,
    }
    assert _check("next", files) == {"status": "passed", "tests": 4}


def test_next_builds_pages_router() -> None:
    assert _check("next", {"pages/index.jsx": _PAGE}) == {"status": "passed", "tests": 4}


@pytest.mark.parametrize(
    "profile, files",
    [
        ("react", {"main.jsx": _REACT, "unused.ts": "export const id = x => x"}),
        ("react", {"main.jsx": _REACT, "unused.ts": "// @ts-nocheck\nconst n: number = ''"}),
        ("react", {"main.jsx": 'import "./missing.css";' + _REACT}),
        ("next", {"pages/index.tsx": "const n: number = 'x';" + _PAGE}),
        ("next", {"pages/index.jsx": "export function getServerSideProps() {return {}}" + _PAGE}),
    ],
)
def test_build_failure_stops_before_chromium(profile: str, files: dict[str, str]) -> None:
    assert _check(profile, files) == {"status": "failed", "tests": 0}


def test_documented_blog_menu_opens_in_next(tmp_path: Path) -> None:
    import json
    import re

    from alveo.providers.runtimes.chat_code import Scope, snapshot

    guide = Path(__file__).resolve().parents[3] / "docs" / "cli-guide.md"
    section = guide.read_text().split("## Test React and Next.js with Playwright")[1]
    scenario, assignment = re.findall(r"```json\n(.*?)\n```", section, re.S)[:2]
    scope = Scope.model_validate(json.loads(assignment)["request.md"])
    (tmp_path / "menu.pw.json").write_text(scenario)
    (tmp_path / "app").mkdir()
    (tmp_path / "app/layout.jsx").write_text(
        "export default function Layout({children}){return <html><body>{children}</body></html>}"
    )
    (tmp_path / "app/page.jsx").write_text(
        '"use client";import {useState} from "react";'
        "export default function Blog(){const [open,show]=useState(false);"
        'return <nav><button id="menu" onClick={()=>show(true)}>Menu</button>'
        '{open && <a id="articles" href="#notes">Articles</a>}</nav>}'
    )
    result = testbox.run_tests(
        snapshot(tmp_path, scope),
        scope.profile,
        store=Path(os.environ["ALVEO_BROWSER_STORE"]),
        current=lambda: None,
    )
    assert result == {"status": "passed", "tests": 4}
