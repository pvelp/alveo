"""Offline local plugin discovery in a disposable macOS profile. No model calls."""

import hashlib
import json
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

from codex_skill_probe import BINARY, _request

SKILL = "plugins/alveo/skills/alveo-start/SKILL.md"
CATALOG = (".agents/plugins/marketplace.json", "plugins/alveo/.codex-plugin/plugin.json", SKILL)


def discover(command, env, project, expected):
    with subprocess.Popen(
        [*command, "app-server", "--listen", "stdio://"],
        cwd=project,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    ) as process:
        try:
            init = _request(
                process,
                {
                    "id": 0,
                    "method": "initialize",
                    "params": {"clientInfo": {"name": "alveo_plugin_probe", "version": "1.0"}},
                },
            )
            assert "0.175.0" in init["userAgent"]
            _request(process, {"method": "initialized"})
            response = _request(
                process,
                {
                    "id": 1,
                    "method": "skills/list",
                    "params": {"cwds": [str(project)], "forceReload": True},
                },
            )
            (row,) = response["data"]
            assert row["cwd"] == str(project) and not row["errors"]
            matches = [it for it in row["skills"] if it["name"] == "alveo:alveo-start"]
            if not matches:
                return False
            (item,) = matches
            assert item["enabled"] and item["scope"] == "user"
            path = Path(item["path"]).resolve(strict=True)
            assert path.is_relative_to(project.parent) and path.read_bytes() == expected
            return True
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


def probe(binary):
    if not __debug__:
        raise RuntimeError("Probe requires enabled assertions.")
    if (
        not binary.is_absolute()
        or binary.resolve() != binary
        or not binary.is_file()
        or hashlib.sha256(binary.read_bytes()).hexdigest() != BINARY
    ):
        raise ValueError("Select the reviewed native Codex executable.")
    subprocess.run(["/usr/bin/codesign", "--verify", "--strict", binary], check=True, timeout=15)
    with tempfile.TemporaryDirectory(dir="/private/tmp") as tmp:
        base = Path(tmp)
        home, catalog, project = (base / name for name in ("home", "catalog", "project"))
        for path in (home, home / ".codex", catalog, project):
            path.mkdir(mode=0o700)
        source = Path(__file__).resolve().parents[2] / "integrations/codex"
        for relative in (*CATALOG, "setup.py"):
            file = source / relative
            if file.resolve(strict=True) != file:
                raise ValueError("Linked plugin input.")
            target = catalog / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(file.read_bytes())
        expected = (catalog / SKILL).read_bytes()
        profile = """
(version 1)
(allow default)
(deny network*)
(deny file-read-data file-write* (subpath "/Users") (subpath "/Volumes"))
"""
        command = ["/usr/bin/sandbox-exec", "-p", profile, str(binary)]
        env = {
            "HOME": str(home),
            "CODEX_HOME": str(home / ".codex"),
            "PATH": "/usr/bin:/bin",
            "TMPDIR": tmp,
            "LANG": "en_US.UTF-8",
        }

        wrapper = base / "codex"
        wrapper.write_text("#!/bin/sh\nexec " + shlex.join(command) + ' "$@"\n')
        wrapper.chmod(0o700)

        def setup(*args):
            result = subprocess.run(
                [sys.executable, "-I", catalog / "setup.py", "--codex", wrapper, *args],
                cwd=base,
                env=env,
                timeout=60,
                capture_output=True,
            )
            assert result.returncode == 0, result.stderr
            return result.stdout

        def visible():
            return discover(command, env, project, expected)

        results = [visible()]
        assert b"Ready to install" in setup()
        results.append(visible())
        assert b"enabled" in setup("--install")
        results.extend([visible(), visible()])
        assert b"enabled" in setup("--install")
        results.append(visible())
        assert b"absent" in setup("--remove")
        results.append(visible())
        assert b"absent" in setup("--remove")
        results.append(visible())
        assert results == [False, False, True, True, True, False, False]
        assert not list(project.iterdir())
        return {
            "visibility": results,
            "skill_sha256": hashlib.sha256(expected).hexdigest(),
            "model_invoked": False,
        }


if __name__ == "__main__":
    print(json.dumps(probe(Path(sys.argv[1]))))
