"""Exercise the installed CLI on a disposable copy of the pinned upstream example."""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def main(checkout: Path) -> None:
    with tempfile.TemporaryDirectory() as work:
        root = Path(work).resolve() / "fintech"
        shutil.copytree(checkout / "examples/fintech", root, symlinks=True)
        args = [str(root), "--release-checkout", str(checkout), "--tenant", "openbot", "--json"]

        def invoke(command, *options):
            return json.loads(
                subprocess.check_output(["alveo", "openbot", command, *args, *options])
            )

        before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
        inventory = invoke("inspect")
        assert len(inventory["files"]) == 6
        assert inventory["default_agent_ids"] == ["general-assistant", "knowledge"]
        assert inventory["conditional_endpoints"] == ["picked-harness", "risk-analyst"]
        assert dict(inventory["default_channel_agents"])["risk-and-compliance"] == ["knowledge"]
        role = ["--role", "documentation"]
        plan = invoke("preview", *role)
        assert plan == invoke("preview", *role)
        target = root / "agents/alveo-documentation.yaml"
        assert not target.exists()
        options = [*role, "--confirm", plan["digest"]]
        result = invoke("apply", *options)
        assert result["status"] == "created"
        assert target.read_bytes() == plan["contents"].encode()
        assert invoke("apply", *options)["status"] == "already-present"
        assert target.stat().st_ino == result["receipt"]["inode"]
        assert all(p.read_bytes() == data for p, data in before.items())
        observed = invoke("inspect")
        assert len(observed["files"]) == 7
        assert observed["agent_ids"] == ["alveo-documentation", *inventory["agent_ids"]]
        assert observed["default_channel_agents"] == inventory["default_channel_agents"]
        print("Verified fintech merge and replay", inventory["release_commit"], len(before))


if __name__ == "__main__":
    main(Path(sys.argv[1]).absolute())
