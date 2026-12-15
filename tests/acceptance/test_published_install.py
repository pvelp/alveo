"""Rehearse the read-only, post-publication checks against an installed local wheel."""

import os
import subprocess
import tomllib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_both_channels_require_post_publish_verification():
    jobs = yaml.safe_load((ROOT / ".github/workflows/publish.yml").read_text())["jobs"]
    check = jobs["confirm"]
    assert set(check["needs"]) == {"verify", "github", "pypi"}
    assert check["permissions"] == {"contents": "read"}
    for destination in ("github", "pypi"):
        assert f"needs.{destination}.result == 'success'" in check["if"]
        assert f"inputs.destination == '{destination}'" in check["if"]
    assert "confirm" in jobs["finalize"]["needs"]
    assert "needs.confirm.result == 'success'" in jobs["finalize"]["if"]
    script = "\n".join(step.get("run", "") for step in check["steps"])
    for line in (
        "gh release download",
        "diff -qr core published",
        "sha256sum --check",
        "alveo-cli==$PACKAGE",
        "start",
        "guide",
        "practice",
    ):
        assert line in script
    for step in check["steps"]:
        if "run" in step:
            subprocess.run(["bash", "-n"], input=step["run"], text=True, check=True)
            if "GH_TOKEN" in step.get("env", {}):
                assert "uv tool install" not in step["run"]


def test_confirm_exact_wheel_rejects_modified_installed_bytes(distribution, wheel_cli, tmp_path):
    jobs = yaml.safe_load((ROOT / ".github/workflows/publish.yml").read_text())["jobs"]
    step = next(i for i in jobs["confirm"]["steps"] if i.get("id") == "installed")
    assert step["shell"] == "bash"
    package = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    store = wheel_cli.parent.parent / "store"
    env = {
        "PACKAGE": package,
        "HOME": str(tmp_path),
        "PATH": os.environ["PATH"],
        "UV_TOOL_DIR": str(store),
        "UV_TOOL_BIN_DIR": str(wheel_cli.parent),
        "GITHUB_STEP_SUMMARY": str(tmp_path / "report"),
    }

    def check():
        return subprocess.run(
            ["bash", "-eo", "pipefail", "-c", step["run"]],
            cwd=distribution,
            env=env,
            capture_output=True,
            text=True,
            timeout=40,
        )

    ok = check()
    assert ok.returncode == 0, ok.stderr
    page = next(store.glob("alveo-cli/lib/python*/site-packages/alveo/ui/office.html"))
    # Replace the directory entry, never modify a possible uv cache hard link.
    original = page.with_suffix(".original")
    page.rename(original)
    try:
        page.write_text("changed")
        assert check().returncode != 0
    finally:
        original.replace(page)
