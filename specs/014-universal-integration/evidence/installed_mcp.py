"""Use the same isolated, synthetic SDK fixture as the Core tests against a wheel CLI."""

import asyncio
import json
import os
import runpy
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml
from mcp import Client, StdioServerParameters
from mcp.shared.exceptions import MCPError


async def run(binary, home):
    fixture = runpy.run_path("tests/contract/sidecar/test_mcp.py")
    _, root, _ = fixture["launch"].__wrapped__(home)
    feature = fixture["_FEATURE"]
    config = home / "config.json"
    document = json.loads(config.read_bytes())
    document["tokens"][0]["role"] = "reader"
    config.write_text(json.dumps(document))
    tasks = root / feature / "tasks.md"
    tasks.write_text("- [x] T001 Private prose\n- [ ] T002 Waiting\n")
    src = Path("integrations")
    example = json.loads((src / "openclaw/mcp.example.json").read_bytes())["mcp"]["servers"][
        "alveo"
    ]
    codex = json.loads((src / "codex/mcp.example.json").read_bytes())["mcpServers"]["alveo"]
    assert example == codex
    args = example["args"]
    assert args == [
        "sidecar",
        "mcp",
        "--config",
        "/private/example/server.json",
        "--token-file",
        "/private/example/token",
        "--workforce",
    ]
    args[3], args[5] = str(config), str(home / "credential")
    empty = home / "empty"
    empty.mkdir()
    (step,) = yaml.safe_load((src / "lobster/status.lobster").read_bytes())["steps"]
    cmd = shlex.split(step["run"])
    assert cmd[:3] == ["python3", "-I", "-c"] and len(cmd) == 4

    def render(payload):
        proc = subprocess.run(
            [sys.executable, *cmd[1:]],
            cwd=empty,
            env={"ALVEO_STATUS_JSON": json.dumps(payload, separators=(",", ":"))},
            capture_output=True,
            text=True,
            timeout=6,
            check=True,
        )
        assert not proc.stderr and not list(empty.iterdir())
        return proc.stdout.strip()

    def connect():
        transport = StdioServerParameters(
            command=str(binary),
            args=args,
            cwd=str(empty),
            env={"HOME": str(home), "TMPDIR": str(home), "UV_OFFLINE": "1", "NO_COLOR": "1"},
        )
        return Client(transport, read_timeout_seconds=20)

    query = {"feature": feature, "tenant": "primary", "project": "accounts"}
    async with connect() as client:
        tools = (await client.list_tools()).tools
        assert {t.name for t in tools} == {"project_status", "project_blockers", "team_templates"}
        assert all(t.annotations.read_only_hint for t in tools)
        response = await client.call_tool("project_status", query)
        assert not response.is_error and response.structured_content == {"completed": 1, "open": 1}
        assert render(response.structured_content) == "1 of 2 completed"
        foreign = await client.call_tool("project_status", query | {"project": "other"})
        assert foreign.is_error and "Private prose" not in foreign.content[0].text
    tasks.write_text("- [x] T001 Private prose\n- [x] T002 Done\n")
    async with connect() as client:
        response = await client.call_tool("project_status", query)
        assert not response.is_error and response.structured_content == {"completed": 2, "open": 0}
        assert render(response.structured_content) == "2 of 2 completed"
        document["tokens"][0]["expires_at"] = "2000-01-01T00:00:00Z"
        config.write_text(json.dumps(document))
        try:
            await client.call_tool("project_status", query)
        except MCPError as err:
            assert "authorization changed" in str(err)
        else:
            raise AssertionError("A stale project grant was accepted.")
    print("MCP status, isolation, restart and grant expiry passed")


if __name__ == "__main__":
    if sys.flags.optimize or len(sys.argv) != 2 or not Path(sys.argv[1]).is_absolute():
        raise SystemExit("Supply the absolute wheel CLI path without Python optimization.")
    with tempfile.TemporaryDirectory() as temp:
        os.environ["HOME"] = temp
        asyncio.run(run(Path(sys.argv[1]), Path(temp)))
