"""Bind the protected WSL2 runner's offline tests to its installed artifacts."""

import hashlib
import json
import os
import platform
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from verify_distribution import checksums, distributions
from verify_scenarios import Reports

from alveo.quality.profiles import ARTIFACTS, INSTALLS, WSL_CASES
from alveo.quality.scenarios import candidate_digest, complete_run


def required_cases(results: dict[str, str]) -> list[str]:
    passed = set()
    for node, status in results.items():
        if node.split("::", 1)[0] in (INSTALLS, ARTIFACTS):
            if status != "pass":
                raise ValueError(f"Required platform check did not pass: {node}")
            passed.add(node)
    if missing := WSL_CASES - passed:
        raise ValueError(f"Missing mandatory platform checks: {sorted(missing)}")
    return sorted(passed)


class PlatformReports(Reports):
    def __init__(self):
        super().__init__()
        self.cases = {}

    def pytest_runtest_logreport(self, report):
        super().pytest_runtest_logreport(report)
        if report.skipped or report.failed or hasattr(report, "wasxfail"):
            self.cases[report.nodeid] = "fail" if report.failed else "skip"
        elif report.when == "call":
            self.cases[report.nodeid] = "pass"

    def summary(self):
        return {
            "passed": required_cases(self.cases),
            "skipped": sorted(node for node, status in self.cases.items() if status == "skip"),
            "excluded": ["tests/live"],
        }


def run_tests(output: Path) -> None:
    plugin = PlatformReports()
    before = candidate_digest(Path.cwd())
    code = pytest.main(["tests", "--ignore=tests/live", "-q", "-o", "addopts="], plugins=[plugin])
    if not complete_run(
        plugin.results.outcomes(),
        exit_status=int(code),
        partial=plugin.partial,
        before=before,
        after=candidate_digest(Path.cwd()),
    ):
        raise ValueError("Incomplete, failed or changed test run.")
    with output.open("x") as stream:
        json.dump(
            {
                "candidate": before,
                "collection_sha256": plugin.results.digest(),
                "pytest": pytest.__version__,
                **plugin.summary(),
            },
            stream,
        )


def check_installations(directory: Path) -> dict[str, str]:
    manifest = checksums(directory)
    receipts = directory / "installation.jsonl"
    for name in ("SHA256SUMS", "installation.jsonl", "constraints.txt", "sidecar-requirements.txt"):
        path = directory / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Missing regular file: {name}")
    if (directory / "SHA256SUMS").read_bytes() != manifest:
        raise ValueError("Distribution changed during installation.")
    raw = receipts.read_bytes()
    lines = raw.splitlines()
    for artifact, line in zip(distributions(directory)[:2], lines, strict=True):
        row = json.loads(line)
        if (
            row.get("artifact") != artifact.name
            or row.get("artifact_sha256") != hashlib.sha256(artifact.read_bytes()).hexdigest()
            or row.get("platform") != {"machine": platform.machine(), "system": platform.system()}
            or row.get("python", {}).get("version") != platform.python_version()
            or row.get("sqlite", {}).get("concurrent_wal_version_check") != "pass"
            or any(
                row.get(key) != "pass"
                for key in (
                    "definition_authoring",
                    "scoped_commands",
                    "workspace_portability",
                    "standalone_ledger",
                    "project_references",
                )
            )
        ):
            raise ValueError("Missing or mismatched installation evidence.")
    return {
        "SHA256SUMS": hashlib.sha256(manifest).hexdigest(),
        "installation.jsonl": hashlib.sha256(raw).hexdigest(),
    }


def run_host() -> None:
    kernel = platform.release()
    if (
        platform.system() != "Linux"
        or "microsoft-standard-wsl2" not in kernel.lower()
        or Path("/.dockerenv").exists()
        or Path("/run/.containerenv").exists()
    ):
        raise ValueError("Run on a protected WSL2 host.")
    root = Path.cwd()
    before = candidate_digest(root)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    with TemporaryDirectory() as work:
        tests = Path(work) / "tests.json"
        subprocess.run(
            ["sh", "scripts/check_distribution.sh", "dist", "--wsl2-tests", tests], check=True
        )
        report = json.loads(tests.read_bytes())
    directory = root / "dist"
    report["packages"] = {
        file.name: hashlib.sha256(file.read_bytes()).hexdigest()
        for file in distributions(directory)[:2]
    }
    report["artifacts"] = check_installations(directory)
    if (
        report["candidate"] != before
        or candidate_digest(root) != before
        or subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip() != revision
    ):
        raise ValueError("Candidate changed during platform verification.")
    report.update(
        schema_version=1,
        created_at=datetime.now(UTC).isoformat(),
        base_revision=revision,
        kernel=kernel,
        machine=platform.machine(),
    )
    with (directory / "wsl2.json").open("x") as stream:
        json.dump(report, stream, indent=2, sort_keys=True)
        stream.write("\n")


if __name__ == "__main__":
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    for variable in list(os.environ):
        if variable.startswith("ALVEO_") or variable in {"PYTEST_ADDOPTS", "PYTEST_PLUGINS"}:
            del os.environ[variable]
    if len(sys.argv) == 1:
        run_host()
    elif len(sys.argv) == 3 and sys.argv[1] == "--tests":
        run_tests(Path(sys.argv[2]))
    else:
        sys.exit("Use sh scripts/verify_release_host.sh wsl2")
