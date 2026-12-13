"""Check the installed Workspace CLI in disposable, independent local stores."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from dulwich.repo import Repo


def verify_workspace(command: str, environment: dict[str, str]) -> None:
    with TemporaryDirectory(prefix="alveo-workspace-") as directory:
        root = Path(directory).resolve()
        source = root / "private"
        target = root / "other-machine"
        source.mkdir(mode=0o700)
        target.mkdir(mode=0o700)
        env = {k: v for k, v in environment.items() if not k.startswith("ALVEO_")}
        env["ALVEO_WORKSPACE_STORE"] = str(source)

        def run(*args: str, expected: int = 0) -> dict:
            result = subprocess.run(
                [command, *args], cwd=root, env=env, capture_output=True, text=True, timeout=30
            )
            if result.returncode != expected:
                raise ValueError(f"Workspace check failed for {args[0]} with {result.returncode}.")
            return json.loads(result.stdout) if expected == 0 else {}

        pins = {}
        for name in ("studio", "agency"):
            notes = root / f"{name} notes"
            notes.mkdir()
            repo = root / name
            Repo.init(repo, mkdir=True).close()
            args = [
                "workspace",
                "bind",
                name,
                "--source",
                str(notes),
                "--repo",
                str(repo),
                "--starter",
                "codex",
                "--json",
            ]
            preview = run(*args)
            pin = preview["digest"]
            if pins:
                run(*args, "--approve", pins["studio"], expected=2)
            pins[name] = pin
            run(*args, "--approve", pin)
            role = run(
                "workspace", "show", name, "--project", name, "--employee", "architect", "--json"
            )
            if role["scope"]["workspace"] != name or role["granted_permissions"]:
                raise ValueError("A starter assignment crossed its scope or received permissions.")
        visible = run("workspace", "list", "--json")
        if not visible["complete"] or visible["workspaces"] != [
            {"workspace_id": name, "status": "current"} for name in sorted(pins)
        ]:
            raise ValueError("Workspace identities could not be rebuilt.")
        portable = run("workspace", "export", "studio")
        if str(root) in json.dumps(portable):
            raise ValueError("Portable export exposed a local path.")
        config = root / "studio.json"
        config.write_text(json.dumps(portable), encoding="utf-8")
        notes = root / "new notes"
        notes.mkdir()
        repo = root / "new repo"
        Repo.init(repo, mkdir=True).close()
        env["ALVEO_WORKSPACE_ROOTS"] = json.dumps({"notes": str(notes), "repo-1": str(repo)})
        args = [
            "setup",
            "--workspace",
            "studio",
            "--config",
            str(config),
            "--non-interactive",
            "--workspace-store",
            str(target),
            "--json",
        ]
        preview = run(*args, "--dry-run")
        run(*args, "--approve-plan", pins["studio"], expected=2)
        run(*args, "--approve-plan", preview["digest"])
        if run("workspace", "export", "studio", "--store", str(target)) != portable:
            raise ValueError("Workspace declaration changed after transfer.")
        if run("workspace", "show", "studio", "--json")["digest"] != pins["studio"]:
            raise ValueError("Workspace transfer changed the source binding.")


if __name__ == "__main__":
    verify_workspace(sys.argv[1], os.environ.copy())
    print("Workspace verification passed")
