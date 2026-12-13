"""Resolve Compose offline, exercise the image entry point, optionally start Docker."""

import json
import os
import runpy
import secrets
import shutil
import subprocess
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
DEMO = ROOT / "examples/openbot"
COMPOSE = ["docker", "compose", "--env-file", os.devnull, "-f", str(DEMO / "compose.yaml")]


def test_demo_runtime_excludes_build_tools():
    dockerfile = (DEMO / "Dockerfile").read_text()
    runtime = dockerfile.split("\nFROM ")[-1]
    assert runtime.startswith("gcr.io/distroless/cc-debian13:nonroot@sha256:")
    assert "COPY --from=builder /opt/alveo/.venv" in runtime
    assert "USER 65532:65532" in runtime
    assert "uv sync" not in runtime


def test_demo_is_isolated_and_bound_only_to_loopback():
    services = yaml.safe_load((DEMO / "compose.yaml").read_text())["services"]
    assert set(services) == {"sidecar"}
    spec = services["sidecar"]
    assert spec["ports"] == ["127.0.0.1:8065:8065"]
    assert spec["read_only"] and not spec.get("volumes") and not spec.get("privileged")
    assert spec["cap_drop"] == ["ALL"]
    assert spec["user"] == "65532:65532"
    assert not spec.get("env_file") and not spec.get("environment")


@pytest.mark.skipif(not shutil.which("docker"), reason="Docker CLI not installed")
def test_resolved_configuration():
    version = subprocess.run(["docker", "compose", "version"], capture_output=True)
    if version.returncode:
        pytest.skip("Compose plugin unavailable")
    config = json.loads(subprocess.check_output([*COMPOSE, "config", "--format", "json"]))
    sidecar = config["services"]["sidecar"]
    assert Path(sidecar["build"]["context"]).resolve() == ROOT
    assert len(sidecar["ports"]) == 1
    assert sidecar["ports"][0]["host_ip"] == "127.0.0.1"
    assert sidecar["ports"][0]["target"] == 8065


def test_demo_provisions_private_state_and_serves_ag_ui(tmp_path):
    pytest.importorskip("ag_ui")
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from alveo.server.app import create_app
    from alveo.server.auth import load_sidecar_config

    demo = runpy.run_path(str(DEMO / "demo.py"))
    path = demo["provision"](tmp_path.resolve())
    config = load_sidecar_config(path)
    with TestClient(create_app(config, config_path=path), base_url="http://127.0.0.1") as client:
        demo["smoke"](tmp_path.resolve(), client.post)
    assert (tmp_path / "demo.token").stat().st_mode & 0o077 == 0


@pytest.mark.skipif(os.environ.get("ALVEO_COMPOSE_TEST") != "1", reason="Compose startup opt-in")
def test_real_compose_startup_and_ag_ui():
    project = "alveo-sidecar-" + secrets.token_hex(8)
    command = [*COMPOSE, "-p", project]
    try:
        subprocess.run(
            [*command, "up", "--build", "--wait", "--wait-timeout", "60"],
            check=True,
            timeout=600,
        )
        with build_opener(ProxyHandler({})).open("http://127.0.0.1:8065/healthz", timeout=5) as res:
            assert json.load(res) == {"status": "ok"}
        subprocess.run(
            [*command, "exec", "-T", "sidecar", "python", "demo.py", "smoke"],
            check=True,
            timeout=30,
        )
    finally:
        subprocess.run([*command, "down", "--rmi", "local"], check=True, timeout=60)
