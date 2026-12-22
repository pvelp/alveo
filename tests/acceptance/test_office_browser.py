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
def test_office_browser(tmp_path: Path) -> None:
    data = example()
    data["people"].append(dict(role="architect", state="ready", task=""))
    data["session"] = "synthetic"
    data["demo"] = False
    data["timeline"] = {
        "omitted": 4,
        "rows": [
            dict(event="grant", role="", task=""),
            dict(event="change", role="qa", task="T016"),
            dict(event="proposed", role="qa", task="T016", elapsed_ms=1250),
            dict(event="test-failed", role="qa", task="T016", elapsed_ms=None),
            dict(event="failed", role="backend", task="T020"),
            dict(event="regression-passed", role="qa", task="T016", elapsed_ms=0),
        ],
    }
    metrics = dict(
        attempts=2,
        accepted=1,
        elapsed_ms=15000,
        human_ms=4000,
        defects=1,
        context_errors=4,
        trend=[3, 1],
    )
    data["measurements"] = dict(
        matched=0,
        balanced=metrics,
        direct=dict(metrics, accepted=0, trend=[1, 3]),
    )
    page = tmp_path / "office.html"
    page.write_text(render(data), encoding="utf-8")
    subprocess.run(
        ["node", Path(__file__).with_name("office.cjs"), page.as_uri()], timeout=60, check=True
    )


@pytest.mark.skipif(
    os.environ.get("ALVEO_OFFICE_PLAYWRIGHT") != "1",
    reason="Needs local Node Playwright and Chromium",
)
def test_office_decision_inbox(tmp_path: Path) -> None:
    data = example()
    data.update(
        demo=False,
        session="synthetic",
        checks={"backend": "stale-input"},
        decisions=[
            dict(role="qa", task="T016", action="patch"),
            dict(role="backend", task="T020", action="inspect"),
            dict(role="architect", task="T021", action="application"),
        ],
    )
    data["people"][4]["state"] = data["work"][3]["state"] = "stale"
    architect = dict(role="architect", state="reconcile", task="T021")
    data["people"].append(architect)
    data["work"].append(architect)
    page = tmp_path / "decisions.html"
    page.write_text(render(data), encoding="utf-8")
    subprocess.run(
        ["node", Path(__file__).with_name("office_inbox.cjs"), page.as_uri()],
        timeout=30,
        check=True,
    )
