"""Run a local qualification profile. The report never authorizes release."""

import argparse
import json
import os
import platform
import sqlite3
import sys
from pathlib import Path
from time import monotonic

import pytest

from alveo.quality.live import campaign_receipts, inspect_local, load_campaign, read_observation
from alveo.quality.profiles import NATIVE, exclusion_reason, live_profiles
from alveo.quality.scenarios import (
    JOURNEYS,
    Collection,
    candidate_digest,
    complete_run,
    summarize,
    upstream_assets,
)


class Reports:
    def __init__(self, profile="full", *, native=False):
        self.results = Collection()
        self.partial = False
        self.offline = profile != "full"
        self.native = native
        self.excluded = {}
        self.expected = set()

    @pytest.hookimpl(tryfirst=True)
    def pytest_collection_modifyitems(self, items):
        if not self.offline:
            return
        for item in items:
            node = item.nodeid
            if reason := exclusion_reason(node, native=self.native):
                self.excluded[node] = reason
        items[:] = [item for item in items if item.nodeid not in self.excluded]
        self.expected = {item.nodeid for item in items}

    def pytest_collectreport(self, report):
        if self.offline and report.skipped:
            self.partial = True

    def pytest_collection_finish(self, session):
        nodes = [item.nodeid for item in session.items]
        self.results.collect(nodes)
        if self.offline and (
            self.expected != set(nodes) or (self.native and not NATIVE.issubset(nodes))
        ):
            self.partial = True

    def pytest_deselected(self, items):
        self.partial = True

    def pytest_runtest_logreport(self, report):
        outcome = "skipped" if getattr(report, "wasxfail", None) is not None else report.outcome
        self.results.record(report.nodeid, report.when, outcome)


def write_report(output, report):
    with output.open("x", encoding="utf-8") as file:
        json.dump(report, file, sort_keys=True, indent=2)
        file.write("\n")


def report_incomplete(output, directory, plan, candidate, profile):
    """Diagnose an incomplete campaign without disclosing any private inputs."""
    live = inspect_local(search_path=os.environ.get("PATH", ""))
    required = live_profiles(profile)
    for name in required:
        row = live[name]
        if directory is None:
            row["evidence"] = "absent"
            continue
        if plan is None:
            row["evidence"] = "untrusted-campaign"
            continue
        try:
            (directory / (name + ".json")).lstat()
        except FileNotFoundError:
            row["evidence"] = "absent"
            continue
        except OSError:
            row.update(status="fail", evidence="unreadable")
            continue
        try:
            read_observation(directory, plan, name)
        except (ValueError, OSError, RecursionError):
            row.update(status="fail", evidence="invalid")
        else:
            row["evidence"] = "verified"
    write_report(
        output,
        {
            "schema_version": 1,
            "profile": profile,
            "required_observations": sorted(required),
            "excluded_tests": {},
            "candidate": candidate,
            "campaign_status": (
                "not-run" if directory is None else "incomplete" if plan else "invalid"
            ),
            "pytest_exit": None,
            "local_journeys_complete": False,
            "observations": live,
            "files": {},
            "journeys": [],
        },
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="A new report outside the source tree.")
    parser.add_argument("--upstream", type=Path, help="Reviewed extracted AI-DLC 2.12.0 tree.")
    parser.add_argument("--profile", choices=("core", "core-codex", "full"), default="full")
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    if Path.cwd() != root or args.output.exists() or args.output.resolve().is_relative_to(root):
        parser.error("Run from the checkout root and select a new external file.")
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    for variable in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS"):
        os.environ.pop(variable, None)
    before = candidate_digest(root)
    upstream = upstream_assets(args.upstream) if args.upstream else None
    campaign = os.environ.get("ALVEO_LIVE_EVIDENCE")
    pin = os.environ.get("ALVEO_LIVE_CAMPAIGN_SHA256")
    if args.profile == "core" and (campaign or pin):
        parser.error("Core is offline. Unset the live campaign or select a managed profile.")
    if bool(campaign) != bool(pin) or (campaign and not Path(campaign).is_absolute()):
        parser.error("Provide an absolute live evidence directory and a separate campaign pin.")
    if args.profile == "core-codex" and not campaign:
        report_incomplete(args.output, None, None, before, args.profile)
        return 1
    if campaign:
        directory = Path(campaign)
        plan = None
        try:
            plan = load_campaign(directory, pin, before)
            initial = campaign_receipts(directory, plan, profile=args.profile)
        except (OSError, ValueError, RecursionError):
            report_incomplete(args.output, directory, plan, before, args.profile)
            return 1
    binary = os.environ.get("ALVEO_TEST_AIDLC_BINARY")
    archive = os.environ.get("ALVEO_TEST_AIDLC_RUNTIME")
    if args.profile != "full":
        if bool(binary) != bool(archive):
            parser.error("Select both the approved native AI-DLC binary and runtime archive.")
        os.environ["UV_OFFLINE"] = "1"
        for key in list(os.environ):
            if key == "ALVEO_COMPOSE_TEST" or key.startswith(
                ("ALVEO_TEST_CODEX_", "ALVEO_OPENBOT_LIVE_", "ALVEO_LIVE_")
            ):
                del os.environ[key]
    plugin = Reports(args.profile, native=bool(binary))
    start = monotonic()
    status = pytest.main(["tests", "-q", "-rs", "--tb=short", "-o", "addopts="], plugins=[plugin])
    outcomes = plugin.results.outcomes()
    live = inspect_local(search_path=os.environ.get("PATH", ""))
    stable = False
    if campaign:
        try:
            checked = campaign_receipts(directory, plan, profile=args.profile)
            stable = checked == initial and load_campaign(directory, pin, before) == plan
        except (ValueError, OSError, RecursionError):
            stable = False
    after = candidate_digest(root)
    if args.upstream and upstream_assets(args.upstream) != upstream:
        raise ValueError("Upstream changed.")
    journeys = [summarize(index, outcomes, before=before, after=after) for index in JOURNEYS]
    clean = complete_run(
        outcomes, exit_status=int(status), partial=plugin.partial, before=before, after=after
    )
    if plugin.offline and any("skip" in states for states in outcomes.values()):
        clean = False
    complete = clean and all(item.local == "pass" and item.passed for item in journeys)
    verified = stable and (complete if plugin.offline else clean)
    if campaign and verified:
        for key, digest in checked.items():
            live[key]["status"] = "pass"
            live[key]["receipt"] = digest
    report = {
        "schema_version": 1,
        "profile": args.profile,
        "required_observations": sorted(live_profiles(args.profile)),
        "excluded_tests": plugin.excluded,
        "partial_collection": plugin.partial,
        "candidate": before,
        "after": after,
        "pytest_exit": int(status),
        "campaign_status": "not-run" if not campaign else "verified" if verified else "fail",
        "local_journeys_complete": complete,
        "collection_sha256": plugin.results.digest(),
        "observations": live,
        "upstream": upstream,
        "elapsed_seconds": round(monotonic() - start, 2),
        "environment": {
            "python": platform.python_version(),
            "system": platform.system(),
            "architecture": platform.machine(),
            "sqlite": sqlite3.sqlite_version,
            "pytest": pytest.__version__,
        },
        "journeys": [item.model_dump(mode="json") for item in journeys],
        "files": {
            path: {state: cases.count(state) for state in sorted(set(cases))}
            for path, cases in sorted(outcomes.items())
        },
    }
    write_report(args.output, report)
    return 0 if complete and (not campaign or stable) else 1


if __name__ == "__main__":
    sys.exit(main())
