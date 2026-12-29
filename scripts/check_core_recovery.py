"""Reconcile local copies of the six Core 1.0 installation and upgrade receipts.

This read-only inspection cannot authenticate a runner, grant approval or publish.
"""

import argparse
import hashlib
import json
import math
import os
import re
from pathlib import Path, PurePosixPath

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

from alveo.bootstrap.discovery import _directory, _discovery_root, _read, _root_path
from alveo.config.loader import decode_document
from alveo.quality.profiles import verify_installations
from alveo.storage import _fixed_wal_release

HOSTS = {
    "macos-15": "macos-arm64",
    "ubuntu-24.04-arm": "linux-arm64",
    "ubuntu-24.04": "linux-x86-64",
}
BETA = "c20853199bf4000fc0a2e08ff41745a17cb4ce68824e442264a0d67be295af78"
CONSTRAINTS = "daa6d7f39cc51b2534a1c50a032360fd10292cc794e942283b20ad2bf1a0505c"
WORKFLOW_UV = "0.13.14"
WORKFLOW_PYTHON = "3.13.18"
WHEEL = "alveo_cli-1.0.0-py3-none-any.whl"
SDIST = "alveo_cli-1.0.0.tar.gz"
LIMIT = 1024 * 1024
INVALID = (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def _dependencies(raw):
    pins = {}
    for line in raw.decode().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        req = Requirement(line)
        if req.marker and str(req.marker) == 'sys_platform == "win32"':
            continue
        if req.marker or req.extras or req.url or len(req.specifier) != 1:
            raise ValueError
        pin = next(iter(req.specifier))
        name = canonicalize_name(req.name)
        if pin.operator != "==" or "*" in pin.version or name in pins:
            raise ValueError
        pins[name] = pin.version
    if not pins:
        raise ValueError
    return pins


def _inventory(fd, expected):
    names = {WHEEL, SDIST, "constraints.txt", "sbom.cdx.json"}
    with _directory(fd, ("core",)) as dist:
        if set(os.listdir(dist)) != names | {"SHA256SUMS"}:
            raise ValueError
        manifest = _read(dist, PurePosixPath("SHA256SUMS"), 4096)
        if sha(manifest) != expected:
            raise ValueError
        hashes = {}
        for name in sorted(names):
            data = _read(dist, PurePosixPath(name), LIMIT * 64)
            hashes[name] = sha(data)
            if name == "constraints.txt":
                constraints = data
        if manifest != "".join(f"{h}  {n}\n" for n, h in hashes.items()).encode():
            raise ValueError
    if hashes["constraints.txt"] != CONSTRAINTS:
        raise ValueError
    return {f: hashes[f] for f in (WHEEL, SDIST)}, _dependencies(constraints)


def _installation(raw, host, packages, *, rehearsal):
    verify_installations(raw, "core", HOSTS[host], "1.0.0", packages)
    environments = set()
    for line in raw.splitlines():
        row = decode_document(line, as_json=True)
        if (
            set(row)
            != {
                "artifact",
                "artifact_sha256",
                "definition_authoring",
                "platform",
                "profile",
                "project_references",
                "python",
                "scoped_commands",
                "sqlite",
                "standalone_ledger",
                "uv",
                "version",
                "workspace_portability",
            }
            or set(row["python"]) != {"version"}
            or set(row["sqlite"]) != {"version", "concurrent_wal_version_check"}
        ):
            raise ValueError
        version = row["sqlite"]["version"]
        python = row["python"]["version"]
        uv = row["uv"]
        if not (
            re.fullmatch(r"3\.[0-9]+\.[0-9]+", version)
            and _fixed_wal_release(tuple(map(int, version.split("."))))
            and re.fullmatch(r"3\.[0-9]+\.[0-9]+", python)
            and int(python.split(".")[1]) >= 12
            and re.fullmatch(r"uv \d+\.\d+\.\d+(?: \([^\r\n]*\))?", uv)
        ):
            raise ValueError
        if not rehearsal and (
            python != WORKFLOW_PYTHON or uv.partition(" (")[0] != f"uv {WORKFLOW_UV}"
        ):
            raise ValueError
        environments.add((version, python, uv))
    if len(environments) != 1:
        raise ValueError


def _timings(report):
    # The beta.1 gate runs exactly one pair for each project state.
    samples = report["observations"]
    if not isinstance(samples, list) or len(samples) != 2:
        raise ValueError
    medians = {}
    for i, sample in enumerate(samples):
        if (
            set(sample) != {"pair", "existing", "release", "checkout"}
            or type(sample["pair"]) is not int
            or sample["pair"] != 0
            or sample["existing"] is not bool(i)
        ):
            raise ValueError
        values = {arm: sample[arm] for arm in ("release", "checkout")}
        for timing in values.values():
            if (
                not isinstance(timing, dict)
                or set(timing) != {"preview_ms", "ready_ms"}
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in timing.values())
                or not 0 < timing["preview_ms"] <= timing["ready_ms"]
            ):
                raise ValueError
        medians["existing" if i else "empty"] = values
    if json.dumps(report["medians_ms"], sort_keys=True) != json.dumps(medians, sort_keys=True):
        raise ValueError
    # A name alias, reordered fields or 1 instead of 1.0 cannot create a new measurement.
    return tuple(
        sample[arm][key]
        for sample in samples
        for arm in ("release", "checkout")
        for key in ("preview_ms", "ready_ms")
    )


def _upgrade(raw, packages, pins):
    row = decode_document(raw, as_json=True)
    expected = {
        "release": BETA,
        "baseline": "0.1.0b1",
        "checkout": packages[WHEEL],
        "checkout_version": "1.0.0",
        "modes": {"individual": "resumed", "company": "resumed"},
    }
    if (
        not isinstance(row, dict)
        or set(row)
        != {*expected, "restored", "team_preserved", "observations", "medians_ms", "dependencies"}
        or any(row[k] != v for k, v in expected.items())
        or row["restored"] is not True
        or row["team_preserved"] is not True
    ):
        raise ValueError
    deps = row["dependencies"]
    if (
        not isinstance(deps, dict)
        or len(deps) != len(pins)
        or {canonicalize_name(k, validate=True): v for k, v in deps.items()} != pins
    ):
        raise ValueError
    return _timings(row)


def inspect(directory, manifest_sha256, *, rehearsal=None):
    """Report consistency of one rehearsal or all three hosts, never run provenance."""
    area = "Core inventory"
    checks = {}
    seen = set()
    try:
        if rehearsal is not None and rehearsal not in HOSTS:
            raise ValueError
        with _discovery_root(_root_path(directory)) as fd:
            packages, pins = _inventory(fd, manifest_sha256)
            for host in [rehearsal] if rehearsal else HOSTS:
                area = f"{host} installation"
                install = _read(fd, PurePosixPath(f"installation-{host}/installation.jsonl"), LIMIT)
                _installation(install, host, packages, rehearsal=rehearsal is not None)
                area = f"{host} recovery"
                upgrade = _read(fd, PurePosixPath(f"upgrade-{host}/upgrade.json"), LIMIT)
                fingerprint = _upgrade(upgrade, packages, pins)
                if fingerprint in seen:
                    raise ValueError
                seen.add(fingerprint)
                checks[host] = {"install_sha256": sha(install), "upgrade_sha256": sha(upgrade)}
    except INVALID:
        raise ValueError(
            f"Check the {area} evidence. Missing, inconsistent or repeated data."
        ) from None
    return {
        "scope": "single-host-rehearsal" if rehearsal else "offline-matrix",
        "manifest_sha256": manifest_sha256,
        "checks": checks,
        "provenance": "not-verified",
        "publication_authorized": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--rehearsal-host", choices=HOSTS)
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                inspect(args.directory, args.manifest_sha256, rehearsal=args.rehearsal_host),
                indent=2,
            )
        )
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
