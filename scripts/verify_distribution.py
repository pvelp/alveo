"""Verify checksums or perform clean uv installs of the built release artifacts."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def distributions(directory: Path) -> tuple[Path, Path, Path]:
    wheels = tuple(directory.glob("*.whl"))
    sdists = tuple(directory.glob("*.tar.gz"))
    if len(wheels) != 1 or len(sdists) != 1:
        raise ValueError("Expected exactly one wheel and sdist.")
    sbom = directory / "sbom.cdx.json"
    paths = (*wheels, *sdists, sbom)
    if any(path.is_symlink() or not path.is_file() for path in paths):
        raise ValueError("Expected regular files for the wheel, sdist and CycloneDX SBOM.")
    return paths


def _run(args: list[str], directory: Path, environment: dict[str, str]) -> str:
    return subprocess.check_output(
        args, cwd=directory, env=environment, encoding="utf-8", timeout=180
    )


def _verify_ledger(command: str, directory: Path, environment: dict[str, str]) -> None:
    project = directory / "workspace"
    project.mkdir(mode=0o700)
    state = directory / "ledger"
    state.mkdir(mode=0o700)
    manifest = project / "project.json"
    manifest.write_text(
        '{"schema_version":1,"project":{"id":"fixture","kind":"standalone","roots":["."]}}\n',
        encoding="utf-8",
    )
    setup = [command, "setup", "--config", str(manifest), "--non-interactive", "--json"]
    plan = json.loads(_run([*setup, "--dry-run"], project, environment))
    _run([*setup, "--approve-plan", plan["digest"]], project, environment)
    references = json.loads(_run([command, "project", "references"], project, environment))
    if references["project"] != "fixture" or references["provider"] != "none":
        raise ValueError("The installed distribution failed project reference resolution.")

    expense = project / "expense.json"
    expense.write_text(
        '{"source_ref":"receipt","date":"2026-03-01","account":"cash",'
        '"currency":"USD","amount_minor":123,"direction":"expense"}\n',
        encoding="utf-8",
    )
    args = [
        command,
        "solo",
        "record",
        str(expense),
        "--store",
        str(state),
        "--idempotency-key",
        "receipt",
        "--json",
    ]
    first = json.loads(_run(args, project, environment))
    second = json.loads(_run(args, project, environment))
    report = json.loads(
        _run(
            [command, "solo", "monthly", "2026-03", "USD", "--store", str(state), "--json"],
            project,
            environment,
        )
    )
    if first != second or len(first["agents"]) != 1 or report["actual"]["net_minor"] != -123:
        raise ValueError("The installed distribution failed the standalone ledger verification.")


def _verify_authoring(command: str, directory: Path, environment: dict[str, str]) -> None:
    definitions = {
        "agent": ("role", {"mission": "Review the approved output."}),
        "team": (
            "team",
            {
                "mission": "Coordinate approved work.",
                "mode": "solo",
                "default_workflow": "direct",
                "review_policy": "human",
                "max_parallel_agents": 1,
                "max_total_agents": 1,
                "members": [
                    {
                        "id": "worker",
                        "role": {"namespace": "alveo", "id": "backend", "version": "1.0.0"},
                        "duty": "worker",
                    }
                ],
            },
        ),
    }
    for subcommand, (kind, fields) in definitions.items():
        identity = {"namespace": "local", "id": subcommand, "version": "1.0.0"}
        path = directory / f"{subcommand}-proposal.json"
        path.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "definitions": [{"kind": kind, "identity": identity, "fields": fields}],
                }
            )
        )
        args = [command, subcommand, "create", "--config", path.name, "--non-interactive"]
        report = json.loads(_run(args, directory, environment))
        if (
            report["definitions"][0]["definition"]["identity"] != identity
            or report["granted_permissions"]
            or (directory / ".alveo").exists()
        ):
            raise ValueError("The installed distribution failed the inert creation preview.")


def smoke(artifact: Path, constraints: Path, *, require_wal: bool) -> None:
    """Run the actual installed console script outside both source and tool stores."""
    with TemporaryDirectory(prefix="alveo-verify-") as workdir:
        directory = Path(workdir)
        bin_path = directory / "bin"
        environment = os.environ.copy()
        for key in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "CONDA_PREFIX"):
            environment.pop(key, None)
        environment["UV_TOOL_DIR"] = str(directory / "tools")
        environment["UV_TOOL_BIN_DIR"] = str(bin_path)
        environment["UV_PYTHON_DOWNLOADS"] = "never"
        _run(
            [
                "uv",
                "tool",
                "install",
                "--no-config",
                "--python",
                sys.executable,
                "--default-index",
                "https://pypi.org/simple",
                "--constraints",
                str(constraints),
                str(artifact),
            ],
            directory,
            environment,
        )
        command = str(bin_path / "alveo")
        version = _run([command, "--version"], directory, environment).strip()
        help_text = _run([command, "--help"], directory, environment)
        completion = _run([command, "completion", "zsh"], directory, environment)
        doctor = json.loads(_run([command, "doctor", "--json"], directory, environment))
        profile = json.loads(
            _run([command, "workflow", "profile", "--json"], directory, environment)
        )
        catalog = json.loads(
            _run([command, "registry", "catalog", "--json"], directory, environment)
        )
        scoped_commands = {
            ("agent", "create"): "--resume",
            ("audit", "read"): "--limit",
            ("hooks", "replay"): "--limit",
            ("knowledge", "drift"): "--store",
            ("knowledge", "generate"): "--output-dir",
            ("knowledge", "search"): "--store",
            ("learning", "candidate", "prepare"): "--authority-sha256",
            ("learning", "evolution", "capture"): "--authority-sha256",
            ("learning", "records"): "--store",
            ("project", "migrate-legacy"): "--approve-plan",
            ("recovery", "restore"): "--reviewed-digest",
            ("registry", "author", "preview"): "--catalog",
            ("registry", "locks", "install"): "--approve",
            ("registry", "portable", "import"): "--grant-sha256",
            ("registry", "powers", "sign"): "--signature",
            ("setup",): "--resume",
            ("skills", "preview"): "--promotion-sha256",
            ("team", "create"): "--non-interactive",
        }
        for subcommand, expected_option in scoped_commands.items():
            command_help = _run([command, *subcommand, "--help"], directory, environment)
            if expected_option not in command_help:
                raise ValueError(
                    f"The installed distribution has incomplete help for {subcommand}."
                )
        if (
            version != f"alveo {doctor['alveo']}"
            or "capabilities" not in help_text
            or "_ALVEO_COMPLETE=complete_zsh" not in completion
            or doctor["service_required"] is not False
            or profile["id"] != "ai-dlc"
            or not catalog["teams"]
        ):
            raise ValueError("The installed distribution failed command and resource validation.")
        if require_wal and doctor["sqlite"]["concurrent_wal_version_check"] != "pass":
            raise ValueError("The verification interpreter does not have the required SQLite fix.")
        _verify_authoring(command, directory, environment)
        if require_wal:
            _verify_ledger(command, directory, environment)
        _run(["uv", "tool", "uninstall", "--no-config", "alveo-cli"], directory, environment)
        if Path(command).exists() or Path(command).is_symlink():
            raise ValueError("uv left the ALVEO entry point after uninstall.")
        print(
            json.dumps(
                {
                    "artifact": artifact.name,
                    "version": version,
                    "platform": doctor["platform"],
                    "python": doctor["python"],
                    "sqlite": doctor["sqlite"],
                    "scoped_commands": "pass",
                    "definition_authoring": "pass",
                    "standalone_ledger": "pass" if require_wal else "not-run",
                    "project_references": "pass" if require_wal else "not-run",
                },
                sort_keys=True,
            )
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("checksums", "smoke"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--constraints", type=Path)
    parser.add_argument("--require-wal", action="store_true")
    args = parser.parse_args()
    try:
        paths = distributions(args.directory.resolve())
        if args.operation == "checksums":
            for path in sorted(paths, key=lambda item: item.name):
                with path.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                print(f"{digest}  {path.name}")
        else:
            if args.constraints is None or not args.constraints.is_file():
                parser.error("smoke requires --constraints exported from the project lockfile")
            for artifact in paths[:2]:
                smoke(artifact, args.constraints.resolve(), require_wal=args.require_wal)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
