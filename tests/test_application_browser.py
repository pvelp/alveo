"""An application export enters the real loopback Office without any outbound requests."""

import json
import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path
from threading import Thread

import pytest
from test_application_delivery import launch

from alveo.orchestration.live_office import LiveOffice
from alveo.ui.office_server import OfficeServer


@pytest.mark.skipif(os.getenv("ALVEO_TEST_OFFICE_BROWSER") != "1", reason="Needs local Chromium")
def test_application_browser(tmp_path, monkeypatch):
    cache = Path.home() / ("Library/Caches" if sys.platform == "darwin" else ".cache")
    monkeypatch.setenv(
        "PLAYWRIGHT_BROWSERS_PATH",
        os.environ.get("PLAYWRIGHT_BROWSERS_PATH", str(cache / "ms-playwright")),
    )
    monkeypatch.setenv("HOME", str(tmp_path))
    root, export = launch(tmp_path, "Travel agency", ["sales", "website", "social"])
    earlier = (date.fromisoformat(export["end"]) - timedelta(days=1)).isoformat()
    cash = dict(
        export,
        source="src-0000000000000007",
        completeness={"cash": {"EUR": "complete", "USD": "complete"}},
        events=[e for e in export["events"] if "minor" in e],
    )
    (root / "cash.json").write_text(
        json.dumps(dict(cash, end=earlier, as_of=earlier + "T00:00:00Z"))
    )
    cash["events"][0]["minor"] += 2000
    (root / "updated.json").write_text(json.dumps(cash))
    page = LiveOffice(root)
    server = OfficeServer(page)
    thread = Thread(target=server.serve, daemon=True)
    thread.start()
    try:
        subprocess.run(
            ["node", Path(__file__).with_name("application_import.cjs")],
            input=server.url,
            text=True,
            timeout=70,
            check=True,
            env={
                k: os.environ[k]
                for k in ("PATH", "HOME", "TMPDIR", "NODE_PATH", "PLAYWRIGHT_BROWSERS_PATH")
                if k in os.environ
            },
        )
        assert page(dict(op="state"))["revision"] == 6
    finally:
        server.close()
        thread.join(2)
        page.close()
