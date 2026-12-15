"""Inspect runtime compatibility and opt-in client availability."""

import os
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import JsonOutput, emit, fail
from alveo.providers.runtimes.profiles import local_preflight, qualification_matrix

app = typer.Typer(no_args_is_help=True, help="Inspect runtime compatibility.")


@app.command()
def profiles(
    json_output: JsonOutput = False,
    profile: Annotated[str | None, typer.Option(help="Inspect one profile on this host.")] = None,
    require: Annotated[
        list[str] | None,
        typer.Option("--require", help="Require a verified capability. Repeat for more."),
    ] = None,
    help_file: Annotated[
        Path | None,
        typer.Option(help="Read a plain-text help capture for the selected headless client."),
    ] = None,
) -> None:
    """List supported runtime modes or inspect a local installation."""
    if profile is None:
        if require or help_file is not None:
            fail(ValueError("Select --profile before checking requirements or flags."))
        report = qualification_matrix()
    else:
        try:
            report = local_preflight(
                profile,
                search_path=os.environ.get("PATH", ""),
                required=frozenset(require or ()),
                help_file=help_file,
            )
        except ValueError as exc:
            fail(exc)
    if not json_output:
        typer.echo("Runtime qualification")
    emit(report)
    if require and not report["execution_available"]:
        raise typer.Exit(2)


def _probe_clients(binary: Path | None) -> tuple[dict[str, object], dict[str, object]]:
    from shutil import which

    from alveo.providers.runtimes import codex_client, desktop

    path = str(binary) if binary else which("codex")
    codex: dict[str, object] = {
        "installed": False,
        "supported": False,
        "required_version": "0.175.0",
    }
    if path:
        try:
            executable = Path(path).resolve(strict=True)
            codex["installed"] = executable.is_file() and os.access(executable, os.X_OK)
            codex.update(codex_client.probe(executable), supported=True)
        except (ValueError, RuntimeError, OSError):
            codex["notice"] = "Select a verified macOS ARM64 Codex 0.175.0 executable."
    return codex, desktop.probe()


def connection_diagnostics(binary: Path | None = None) -> dict[str, object]:
    """Report local readiness without disclosing OpenBot recipients or sending work."""
    from alveo.cli.diagnostics import environment_report
    from alveo.providers.runtimes import desktop

    environment = environment_report()
    codex, bot = _probe_clients(binary)
    codex["authentication_checked"] = False
    bot.update(session="unsupported", agent_count=None)
    if bot["supported"]:
        try:
            count = len(desktop.Desktop().agents())
        except (OSError, ValueError, RecursionError):
            bot["session"] = "unavailable"
        else:
            bot.update(session="available" if count else "empty", agent_count=count)
    return {
        "codex": codex,
        "codex_ui": "not-checked",
        "runtime_execution": environment["capabilities"]["runtime_execution"],
        "openbot-desktop": bot,
        "task_sent": False,
        "sqlite": environment["sqlite"],
        "tool_discovery": environment["tool_discovery"],
    }


@app.command()
def clients(
    binary: Annotated[
        Path | None,
        typer.Option(
            "--codex-binary", envvar="ALVEO_CODEX_BINARY", help="Check a specific Codex executable."
        ),
    ] = None,
    agents: Annotated[
        bool,
        typer.Option(
            "--agents", help="Query local OpenBot Desktop for agents with Local scripts enabled."
        ),
    ] = False,
    json_output: JsonOutput = False,
) -> None:
    """Check installed delivery clients without sending any task."""
    from alveo.providers.runtimes import desktop

    codex, bot = _probe_clients(binary)
    if agents:
        try:
            bot["agents"] = desktop.Desktop().agents()
        except (OSError, ValueError, RecursionError):
            fail(
                ValueError(
                    "OpenBot Desktop unavailable. Check version, private session and Local scripts."
                )
            )
    if not json_output:
        typer.echo("Operator delivery clients. Managed execution requires separate verification.")
    emit({"codex": codex, "openbot-desktop": bot, "task_sent": False})
