"""Require complete Trivy inventories and block fixable high/critical findings."""

import json
import sys
from pathlib import Path


def check(target, rows):
    inventories = [row for row in rows if row.get("Packages")]
    if target == "dependencies":
        found = {row["Target"] for row in inventories if row["Type"] == "uv"}
        complete = found == {"uv.lock", ".specify/tooling/uv.lock"}
    elif target == "image":
        complete = any(row["Class"] == "os-pkgs" for row in inventories) and any(
            package["Name"] == "alveo-cli"
            for row in inventories
            if row["Class"] == "lang-pkgs"
            for package in row["Packages"]
        )
    else:
        raise ValueError("Unknown scan target")
    if not complete:
        raise SystemExit("Missing required Trivy inventory")
    print(f"Inspected {sum(len(row['Packages']) for row in inventories)} packages")
    blocked = False
    for row in rows:
        for issue in row.get("Vulnerabilities", []):
            severity = issue["Severity"]
            fixed = issue.get("FixedVersion")
            print(severity, issue["VulnerabilityID"], issue["PkgName"], fixed or "no fix")
            if fixed and severity in {"HIGH", "CRITICAL"}:
                blocked = True
    if blocked:
        raise SystemExit("High or critical vulnerabilities have available fixes")


if __name__ == "__main__":
    check(sys.argv[1], json.loads(Path(sys.argv[2]).read_bytes())["Results"])
