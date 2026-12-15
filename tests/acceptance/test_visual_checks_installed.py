"""Wheel to offline JSX build and private Playwright screenshots."""

import json
import os
from pathlib import Path

import pytest

from alveo.providers.runtimes.web_tools import archives, packages


@pytest.mark.parametrize("stage", ["preview", "execute"])
def test_installed_private_review(wheel_cli, installed_command, tmp_path, tmp_path_factory, stage):
    source = tmp_path / "main.jsx"
    source.write_text(
        'import {createRoot} from "react-dom/client";'
        'createRoot(document.getElementById("root")).render(<h1>Private title</h1>);'
    )
    store = tmp_path_factory.mktemp("visual-checks").resolve()
    store.chmod(0o700)
    behavior = '{"path":"/","expect":{"visible":"h1"}}'

    def cli(*extra):
        output = installed_command(
            wheel_cli, "team", "checks", *extra, answers=behavior, timeout=300
        )
        assert "Private title" not in output and "iVBOR" not in output
        return json.loads(output)

    proposal = cli()
    args = ("--file", "main.jsx", "--profile", "react", "--store", str(store), "--screenshots")
    plan = cli(*args)
    assert plan["scenario.pw.json"] == proposal["scenario.pw.json"]
    assert plan["screenshots"] and not list(store.iterdir())
    if stage == "preview":
        return
    if not os.getenv("ALVEO_BROWSER_STORE"):
        pytest.skip("Offline run requires a prepared browser store.")
    for phase in ("react", "browser"):
        tools = archives(Path(os.environ["ALVEO_BROWSER_STORE"]), profile=phase)
        for package in packages(phase):
            target = store / package.file
            target.write_bytes(tools[package.name])
            target.chmod(0o600)
    result = cli(*args, "--approve-plan", plan["digest"])
    assert result["state"] == "passed" and result["tests"] == 4
    directory = Path(result["directory"])
    assert directory.parent == store and len(list(directory.glob("*.png"))) == 4
    assert list(tmp_path.iterdir()) == [source]
