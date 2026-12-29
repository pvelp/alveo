"""Start a private, time-limited Office for a project."""

import webbrowser
from pathlib import Path
from typing import Annotated

import typer


def live_office(
    directory: Annotated[
        Path | None, typer.Argument(help="Project folder (default: current directory).")
    ] = None,
    root: Annotated[
        Path | None, typer.Option("--root", help="Alternative to the directory argument.")
    ] = None,
    minutes: Annotated[int, typer.Option(min=1, max=480)] = 60,
    no_open: Annotated[
        bool,
        typer.Option(
            "--no-open", help="Print the private launch link instead of opening a browser."
        ),
    ] = False,
    codex_binary: Path | None = None,
    codex_home: Path | None = None,
    codex_boundary: Path | None = None,
) -> None:
    """Open the interactive Office for this project until Ctrl+C or expiry."""
    from alveo.bootstrap.discovery import _root_path
    from alveo.orchestration.live_office import LiveOffice, UnregisteredOffice
    from alveo.providers.runtimes.codex_client import CodexClient
    from alveo.ui.office_server import OfficeServer

    if directory is not None and root is not None:
        raise typer.BadParameter("Choose either DIRECTORY or --root.")
    try:
        folder = _root_path(directory or root or Path("."))
    except (OSError, ValueError) as exc:
        raise typer.BadParameter("Check the project directory and its registration.") from exc
    client = None
    if any((codex_binary, codex_home, codex_boundary)):
        if not (codex_binary and codex_home and codex_boundary):
            raise typer.BadParameter("Supply the binary, dedicated home and boundary together.")
        client = CodexClient(codex_binary, codex_home, codex_boundary)
        try:
            client.identity()
        except (ValueError, OSError) as exc:
            raise typer.BadParameter("Check the isolated Codex profile.") from exc
    try:
        try:
            controller = LiveOffice(folder, client)
        except UnregisteredOffice as exc:
            from alveo.cli.start import _interactive
            from alveo.cli.start_interactive import local_setup

            if not _interactive():
                raise typer.BadParameter(
                    'Run alveo start "Describe your project" in this folder, then reopen Office.'
                ) from exc
            if not typer.confirm("No team here yet. Preview local project setup?", default=False):
                return
            idea = typer.prompt("What would you like to work on?")
            local_setup(folder, None, idea, None, None, False, False, True)
            try:
                controller = LiveOffice(folder, client)
            except UnregisteredOffice:
                return
    except (ValueError, OSError) as exc:
        raise typer.BadParameter("Check project registration and private journal access.") from exc
    try:
        server = OfficeServer(controller, minutes=minutes)
        try:
            typer.echo(f"Private Office · {minutes} min · Ctrl+C to stop.")
            try:
                opened = not no_open and webbrowser.open(server.url)
            except (webbrowser.Error, OSError):
                opened = False
            if not opened:
                typer.echo("Keep this local link private.")
                typer.echo(server.url)
            server.serve()
        except KeyboardInterrupt:
            pass
        finally:
            server.close()
    except OSError as exc:
        typer.echo("Could not start the local Office listener.", err=True)
        raise typer.Exit(2) from exc
    finally:
        controller.close()
