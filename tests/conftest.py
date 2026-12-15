"""Hermetic distribution fixtures shared by the install and acceptance journeys."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def distribution(tmp_path_factory):
    output = tmp_path_factory.mktemp("distribution").resolve()
    subprocess.run(
        ["sh", "scripts/build_distribution.sh", output], cwd=ROOT, check=True, timeout=120
    )
    return output


@pytest.fixture(scope="session")
def clean_install(tmp_path_factory, distribution):
    stores = []

    def install(source):
        root = tmp_path_factory.mktemp("tools").resolve()
        env = {
            "PATH": os.environ["PATH"],
            "HOME": str(root),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "UV_CACHE_DIR": subprocess.check_output(["uv", "cache", "dir"], text=True).strip(),
            "UV_TOOL_DIR": str(root / "store"),
            "UV_TOOL_BIN_DIR": str(root / "bin"),
            "UV_PYTHON_DOWNLOADS": "never",
            "UV_OFFLINE": "1",
        }
        subprocess.run(
            [
                "uv",
                "tool",
                "install",
                "--no-config",
                "--python",
                sys.executable,
                "--constraints",
                distribution / "constraints.txt",
                source,
            ],
            env=env,
            cwd=root,
            check=True,
            timeout=120,
        )
        command = root / "bin/alveo"
        stores.append((root, env, command))
        assert command.resolve(strict=True).is_relative_to(root / "store")
        return command

    yield install
    for root, env, command in stores:
        subprocess.run(
            ["uv", "tool", "uninstall", "--no-config", "alveo-cli"],
            env=env,
            cwd=root,
            check=True,
            timeout=30,
        )
        assert not command.exists() and not command.is_symlink()
        assert not (root / "store/alveo-cli").exists()


@pytest.fixture(scope="session")
def wheel_cli(clean_install, distribution):
    return clean_install(next(distribution.glob("*.whl")))


@pytest.fixture
def installed_command(tmp_path):
    """Run only the selected entry point, with no user site or provider clients on PATH."""
    root = tmp_path.resolve()

    def run(command, *args, answers="", timeout=30):
        result = subprocess.run(
            [command, *args],
            cwd=root,
            env={
                "HOME": str(root.parent),
                "PATH": str(command.parent),
                "NO_COLOR": "1",
                "COLUMNS": "80",
            },
            input=answers,
            capture_output=True,
            text=True,
            timeout=timeout,
            start_new_session=True,
        )
        assert result.returncode == 0, result.stderr
        return result.stdout

    return run
