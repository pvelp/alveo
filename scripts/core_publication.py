"""Normalize a release PR or verify a Core publication. Never handle private keys."""

import argparse
import base64
import hashlib
import json
import os
import re
import tomllib
from pathlib import Path

from verify_distribution import checksums

MANIFEST = ".release-please-manifest.json"
REPO = "pvelp/alveo"
NUMBER = r"(?:0|[1-9][0-9]*)"
SEMVER = re.compile(rf"({NUMBER}\.{NUMBER}\.{NUMBER})(?:-(alpha|beta|rc)\.({NUMBER}))?")


def package_version(semver):
    match = SEMVER.fullmatch(semver)
    if not match:
        raise ValueError("Expected a stable, alpha, beta or rc version.")
    base, phase, number = match.groups()
    return base + ({"alpha": "a", "beta": "b", "rc": "rc"}[phase] + number if phase else "")


def metadata(root):
    semver = json.loads((root / MANIFEST).read_text())["."]
    package = package_version(semver)
    project = tomllib.loads((root / "pyproject.toml").read_text())["project"]
    lock = tomllib.loads((root / "uv.lock").read_text())
    (row,) = [pkg for pkg in lock["package"] if pkg["name"] == "alveo-cli"]
    if project["name"] != "alveo-cli" or row["source"] != {"editable": "."}:
        raise ValueError("Missing ALVEO checkout.")
    return semver, package, project["version"], row["version"]


def version(root):
    semver, package, project, lock = metadata(root)
    if not package == project == lock:
        raise ValueError("Release Please, project and lock versions disagree.")
    return semver, package


def normalize(root):
    semver, package, project, lock = metadata(root)
    if project not in {semver, package}:
        raise ValueError("Unexpected Release Please version.")
    for name, old in (("pyproject.toml", project), ("uv.lock", lock)):
        path = root / name
        source = path.read_text()
        marker = f'name = "alveo-cli"\nversion = "{old}"'
        if source.count(marker) != 1:
            raise ValueError("Ambiguous project version.")
        path.write_text(source.replace(marker, f'name = "alveo-cli"\nversion = "{package}"'))
    version(root)


def inventory(root, directory):
    semver, package = version(root)
    manifest = directory / "SHA256SUMS"
    expected = {
        f"alveo_cli-{package}-py3-none-any.whl",
        f"alveo_cli-{package}.tar.gz",
        "constraints.txt",
        "sbom.cdx.json",
        "SHA256SUMS",
    }
    if directory.is_symlink() or {p.name for p in directory.iterdir()} != expected:
        raise ValueError("Unexpected Core distribution.")
    data = checksums(directory, core=True)
    if manifest.is_symlink() or manifest.read_bytes() != data:
        raise ValueError("Changed Core inventory.")
    return semver, package, hashlib.sha256(data).hexdigest()


def subject(destination, package, revision, digest, run):
    if (
        destination not in ("github", "pypi")
        or not re.fullmatch("[a-f0-9]{40}", revision)
        or not re.fullmatch("[a-f0-9]{64}", digest)
        or not re.fullmatch("[1-9][0-9]*", run)
    ):
        raise ValueError("Invalid publication destination or candidate.")
    fields = ["alveo-core-v1", REPO, "alveo-cli", destination, package, revision, digest, run]
    pin = hashlib.sha256(json.dumps(fields, separators=(",", ":")).encode()).digest()
    return destination + "-" + base64.b32encode(pin).decode().lower().rstrip("=")


def authorize(public, receipt, intent, *fields):
    if not re.fullmatch("[a-f0-9]{64}", receipt):
        raise ValueError("Invalid release record digest.")
    if intent.purpose != "publish" or intent.subject != subject(*fields):
        raise ValueError("Approval belongs to a different publication.")
    intent.verify(public, receipt)


def ticket(root, args, fields):
    from alveo.quality.evidence import Approval
    from alveo.quality.release import ReleaseAssembler, ReleasePlan
    from alveo.storage import LocalEventStore

    raw = args.plan.read_bytes()
    plan = ReleasePlan.model_validate_json(raw)
    intent = Approval.model_validate_json(args.intent.read_bytes())
    result = ReleaseAssembler(root, LocalEventStore(args.store, create=False)).prepare(
        raw, policy_sha256=args.policy_sha256, approvals=(intent,), profile="core"
    )
    _, package, revision, digest, run = fields
    if (
        result["status"] != "prepared"
        or plan.version != package
        or plan.revision != revision
        or plan.destination_sha256 != hashlib.sha256(subject(*fields).encode()).hexdigest()
        or [item.sha256 for item in plan.artifacts if item.kind == "checksums"] != [digest]
    ):
        raise ValueError("Plan does not cover this exact release.")
    receipt = result["record_sha256"]
    authorize(plan.owner_key, receipt, intent, *fields)
    return {
        "destination": fields[0],
        "candidate_run": run,
        "record_sha256": receipt,
        "reason": intent.reason,
        "signature": intent.signature,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "operation", choices=("normalize", "version", "subject", "ticket", "verify")
    )
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--dist", type=Path, default=Path("core"))
    parser.add_argument("--destination", choices=("github", "pypi"))
    parser.add_argument("--revision")
    parser.add_argument("--run")
    parser.add_argument("--store", type=Path)
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--policy-sha256")
    parser.add_argument("--intent", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    if args.operation == "normalize":
        normalize(root)
        return
    if args.operation == "version":
        print(version(root)[0])
        return
    semver, package, digest = inventory(root, args.dist)
    fields = (args.destination, package, args.revision, digest, args.run)
    name = subject(*fields)
    if args.operation == "subject":
        print(
            json.dumps(
                {"subject": name, "destination_sha256": hashlib.sha256(name.encode()).hexdigest()}
            )
        )
    elif args.operation == "ticket":
        print(json.dumps(ticket(root, args, fields)))
    else:
        from alveo.quality.evidence import Approval

        intent = Approval(
            purpose="publish",
            subject=name,
            reason=os.environ["REASON"],
            signature=os.environ["SIGNATURE"],
        )
        authorize(os.environ["OWNER_KEY"], os.environ["RECORD_SHA256"], intent, *fields)
        print(f"tag=v{semver}\ndigest={digest}\npackage={package}")


if __name__ == "__main__":
    main()
