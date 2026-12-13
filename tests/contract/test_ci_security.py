"""Hosted checks must analyze the intended targets and reject incomplete reports."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_security_jobs_have_scoped_permissions_and_pinned_tools():
    jobs = yaml.safe_load((ROOT / ".github/workflows/verify.yml").read_text())["jobs"]
    assert jobs["codeql"]["permissions"] == {"contents": "read", "security-events": "write"}
    assert jobs["codeql"]["strategy"]["matrix"]["language"] == ["python", "actions"]
    assert jobs["trivy"]["strategy"]["matrix"]["target"] == ["dependencies", "image"]
    for name in ("codeql", "trivy"):
        job = jobs[name]
        assert "if" not in job and job["needs"] == ["secrets"]
        assert job["steps"][0]["with"]["persist-credentials"] is False
        for step in job["steps"]:
            if "uses" in step:
                digest = step["uses"].split("@")[1]
                assert len(digest) == 40 and int(digest, 16)
    assert "permissions" not in jobs["trivy"]
    assert jobs["codeql"]["steps"][-1]["with"]["upload-database"] is False


@pytest.mark.parametrize("target", ["dependencies", "image"])
def test_trivy_requires_both_inventories_and_reports_unfixed_issues(tmp_path, target):
    report = tmp_path / "report.json"
    if target == "dependencies":
        rows = [
            {"Type": "uv", "Target": name, "Packages": [{"Name": "pyyaml"}]}
            for name in ("uv.lock", ".specify/tooling/uv.lock")
        ]
    else:
        rows = [
            {"Class": "os-pkgs", "Packages": [{"Name": "libc6"}]},
            {"Class": "lang-pkgs", "Packages": [{"Name": "alveo-cli"}]},
        ]

    def check(code):
        report.write_text(json.dumps({"Results": rows}))
        result = subprocess.run(
            [sys.executable, ROOT / "scripts/check_trivy.py", target, report],
            capture_output=True,
            text=True,
        )
        assert result.returncode == code, result.stderr
        return result.stdout

    check(0)
    issue = {"Severity": "HIGH", "VulnerabilityID": "TEST-001", "PkgName": "sample"}
    rows[0]["Vulnerabilities"] = [issue]
    assert "TEST-001" in check(0)
    issue["FixedVersion"] = "2"
    assert "TEST-001" in check(1)
    issue["Severity"] = "CRITICAL"
    check(1)
    issue["Severity"] = "MEDIUM"
    check(0)
    rows.pop()
    check(1)
    rows.clear()
    check(1)
