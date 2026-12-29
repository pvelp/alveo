"""Check optional configuration and the isolated status formatter without host clients."""

import json
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parents[2] / "integrations"


def test_read_only_server_examples():
    codex = json.loads((ROOT / "codex/mcp.example.json").read_text())
    claw = json.loads((ROOT / "openclaw/mcp.example.json").read_text())
    assert codex["mcpServers"] == claw["mcp"]["servers"]
    assert codex["mcpServers"] == {
        "alveo": {
            "command": "/absolute/trusted/alveo",
            "args": [
                "sidecar",
                "mcp",
                "--config",
                "/private/example/server.json",
                "--token-file",
                "/private/example/token",
                "--workforce",
            ],
        }
    }


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ('{"completed":2,"open":1}', "2 of 3 completed"),
        ('{"completed":0,"open":0}', "0 of 0 completed"),
        ('{"completed":1,"open":1}'.ljust(512), "1 of 2 completed"),
        ('{"completed":1,"open":1}'.ljust(513), ""),
        ('{"completed":0,"open":2,"completed":9}', ""),
        ('{"completed":2,"open":3,"open":3}', ""),
        (r'{"completed":1,"open":2,"op\u0065n":0}', ""),
        ('{"completed":1.0,"open":0}', ""),
        ('{"completed":0,"open":null}', ""),
        ('{"completed":0,"open":{"value":2}}', ""),
        ('{"completed":false,"open":0}', ""),
        ('{"completed":1,"open":-1}', ""),
        ('{"completed":1,"open":1,"text":"private"}', ""),
        (" " * 513 + '{"completed":1,"open":1}', ""),
        ("invalid", ""),
    ],
)
def test_status_formatter(payload, expected):
    (step,) = yaml.safe_load((ROOT / "lobster/status.lobster").read_text())["steps"]
    command = shlex.split(step["run"])
    assert command[:3] == ["python3", "-I", "-c"]
    result = subprocess.run(
        [sys.executable, *command[1:]],
        env={"ALVEO_STATUS_JSON": payload},
        text=True,
        capture_output=True,
        timeout=5,
    )
    assert result.stdout.strip() == expected and not result.stderr
    assert (result.returncode == 0) == bool(expected)
