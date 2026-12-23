"""Portable checks of the repository's contributor boundaries."""

import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_ignore_local_data_without_hiding_public_inputs(tmp_path):
    subprocess.run(["git", "init", "-q", tmp_path], check=True)
    (tmp_path / ".gitignore").write_bytes((ROOT / ".gitignore").read_bytes())
    private = {
        ".env",
        "ops/.env.local",
        "prod.env",
        ".envrc",
        ".aws/credentials",
        ".ssh/config",
        ".netrc",
        ".npmrc",
        ".pypirc",
        "credentials.json",
        "auth.json",
        "tokens.json",
        "worker/id_rsa",
        "id_ed25519",
        "id_ecdsa",
        "signing.key",
        "signing.p12",
        "key.pfx",
        "events.sqlite3-shm",
        "private.db",
        "private.db-wal",
        "debug.log",
        "debug.log.1",
        ".alveo-workspaces/project.json",
        "alveo-state/output.md",
        "client-replies/task-x.md",
        ".codex/auth.json",
        "integrations/codex/plugins/alveo/.mcp.json",
        "integrations/openclaw/openclaw.json",
        "PROJECT_IMPLEMENTATION_PROMPT.md",
        "exchange-authority.json",
    }
    public = {
        ".env.example",
        "uv.lock",
        ".specify/tooling/uv.lock",
        "src/alveo/storage.py",
        ".agents/skills/speckit-implement/SKILL.md",
        ".github/workflows/verify.yml",
        "tests/fixtures/example.json",
        "docs/assets/readme/alveo-cover.svg",
        "integrations/codex/.agents/plugins/marketplace.json",
        "integrations/codex/plugins/alveo/.codex-plugin/plugin.json",
        "integrations/codex/mcp.example.json",
        "integrations/openclaw/mcp.example.json",
    }
    result = subprocess.run(
        ["git", "-c", "core.excludesFile=/dev/null", "check-ignore", "--no-index", "--stdin"],
        input="\n".join(sorted(private | public)),
        cwd=tmp_path,
        check=True,
        text=True,
        capture_output=True,
    )
    assert set(result.stdout.splitlines()) == private


def test_history_scan_is_an_independent_read_only_job():
    workflow = yaml.safe_load((ROOT / ".github/workflows/verify.yml").read_text())
    assert {"push", "pull_request"} <= workflow["on"].keys()
    assert workflow["permissions"] == {"contents": "read"}
    job = workflow["jobs"]["secrets"]
    assert "if" not in job and "needs" not in job
    assert job["steps"][0]["with"] == {"persist-credentials": False, "fetch-depth": 0}
    assert "secrets" in workflow["jobs"]["offline-verification"]["needs"]
