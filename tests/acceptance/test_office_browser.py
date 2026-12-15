"""Opt-in Chromium interaction test with an already installed local Playwright."""

import os
import subprocess
from pathlib import Path

import pytest

from alveo.ui.office import example, render


@pytest.mark.skipif(
    os.environ.get("ALVEO_OFFICE_PLAYWRIGHT") != "1",
    reason="Needs local Node Playwright and Chromium",
)
def test_office_browser(tmp_path):
    data = example()
    data["people"].append(dict(role="architect", state="ready", task=""))
    data["session"] = "synthetic"
    data["demo"] = False
    page = tmp_path / "office.html"
    page.write_text(render(data), encoding="utf-8")
    subprocess.run(
        ["node", Path(__file__).with_name("office.cjs"), page.as_uri()], timeout=60, check=True
    )
