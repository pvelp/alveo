"""Offline inspection of the local CLI environment."""

import os
import platform
import shutil
import sqlite3
from importlib.metadata import version
from typing import TypedDict

from alveo.providers.runtimes.profiles import (
    discover_executable,
    installation_report,
    runtime_profiles,
)
from alveo.storage import supports_fixed_wal


class EnvironmentReport(TypedDict):
    alveo: str
    platform: dict[str, str]
    python: dict[str, str]
    sqlite: dict[str, str]
    service_required: bool
    tool_discovery: dict[str, dict[str, str]]
    runtime_inventory: dict[str, dict[str, object]]
    capabilities: dict[str, dict[str, str]]


def product_version() -> str:
    return version("alveo-cli")


def _runtime_inventory() -> dict[str, dict[str, object]]:
    result: dict[str, dict[str, object]] = {}
    search_path = os.environ.get("PATH", "")
    for profile in runtime_profiles():
        if profile.mode != "headless":
            continue
        installation = discover_executable(profile.provider, search_path=search_path)
        result[profile.provider] = installation_report(profile, installation)
    return result


def environment_report() -> EnvironmentReport:
    tool_commands = ("git", "uv", "specify", "aidlc", "codex", "claude", "docker")
    wal_fixed = supports_fixed_wal()
    return {
        "alveo": product_version(),
        "platform": {"system": platform.system(), "machine": platform.machine()},
        "python": {"version": platform.python_version()},
        "sqlite": {
            "version": sqlite3.sqlite_version,
            "concurrent_wal_version_check": "pass" if wal_fixed else "unverified",
        },
        "service_required": False,
        "tool_discovery": {
            command: {"status": "found_on_path" if shutil.which(command) else "missing"}
            for command in tool_commands
        },
        "runtime_inventory": _runtime_inventory(),
        "capabilities": {
            "project_bootstrap": {"status": "available"},
            "software_lifecycle_metadata": {"status": "available"},
            "workflow_validation": {"status": "available"},
            "run_planning": {"status": "available"},
            "runtime_profile_inventory": {"status": "available"},
            "registry_inspection": {"status": "available"},
            "standalone_finance": {
                "status": "available" if wal_fixed else "unavailable",
                "requires": "A registered standalone solo project and a private local ledger.",
            },
            "local_run_journal": {
                "status": "available" if wal_fixed else "unavailable",
                "requires": "An owner-private directory and SQLite with the concurrent WAL fix.",
            },
            "runtime_execution": {
                "status": "unavailable",
                "reason": "No verified runtime execution profile is implemented.",
            },
        },
    }
