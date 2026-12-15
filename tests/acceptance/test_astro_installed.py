"""Opt-in real compiler observation with the approved temporary offline inventory."""

import hashlib
import json
import os
from pathlib import Path

import pytest


@pytest.mark.skipif(not os.getenv("ALVEO_ASTRO_QUALIFICATION"), reason="requires approved cache")
def test_real_astro_static_export(wheel_cli, installed_command, tmp_path):
    inputs = Path(os.environ["ALVEO_ASTRO_QUALIFICATION"])
    for name, digest in {
        "package.json": "ae456420e7483622a7fb6276ecc13fc95779950701263090f62df4c7e547f94b",
        "package-lock.json": "39324571342a7a8209a92f47530e155aa0d0f10ea81a14744ad8d9331dc4dd78",
    }.items():
        raw = (inputs / "site" / name).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == digest
        (tmp_path / name).write_bytes(raw)
    page = tmp_path / "src/pages/index.astro"
    page.parent.mkdir(parents=True)
    args = [
        "team",
        "astro",
        "--npm-cache",
        str(inputs / "cache"),
        "--file",
        "src/pages/index.astro",
    ]

    def build(markup):
        page.write_text(markup)
        preview = json.loads(installed_command(wheel_cli, *args))
        assert preview["state"] == "preview" and len(preview["packages"]) == 266
        result = json.loads(
            installed_command(wheel_cli, *args, "--approve-plan", preview["digest"], timeout=170)
        )
        assert result["digest"] == preview["digest"]
        assert page.read_text() == markup
        assert not (tmp_path / "node_modules").exists() and not (tmp_path / "dist").exists()
        return result

    assert build('---\nconst title = "Autumn";\n---\n<h1>{title}</h1>')["pages"] == 1
    assert build('---\nimport Absent from "./absent.astro";\n---\n<Absent />')["state"] == "failed"
