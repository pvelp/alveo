"""Launch the optional ALVEO loopback service."""

from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import fail

app = typer.Typer(no_args_is_help=True, help="Operate the optional local API.")


@app.command()
def serve(
    config: Annotated[Path, typer.Option("--config", help="Owner-private sidecar JSON file.")],
    port: Annotated[int, typer.Option("--port", min=1, max=65535)] = 8065,
) -> None:
    """Run the authenticated API listener on 127.0.0.1."""
    try:
        import uvicorn

        from alveo.server.app import create_app
        from alveo.server.auth import load_sidecar_config
    except ModuleNotFoundError:
        fail(ValueError("Install ALVEO with the sidecar extra to serve the local API."))

    try:
        service = create_app(load_sidecar_config(config), config_path=config.absolute())
    except (OSError, ValueError) as exc:
        fail(exc)
    uvicorn.run(
        service,
        host="127.0.0.1",
        port=port,
        proxy_headers=False,
        access_log=False,
        server_header=False,
        ws="none",
        http="h11",
        h11_max_incomplete_event_size=16_384,
        limit_concurrency=32,
        timeout_keep_alive=5,
    )


@app.command("mcp")
def serve_mcp(
    config: Annotated[Path, typer.Option("--config", help="Owner-private sidecar JSON file.")],
    token_file: Annotated[
        Path, typer.Option("--token-file", help="Owner-private MCP bearer file.")
    ],
    workforce: Annotated[
        bool,
        typer.Option("--workforce", help="Expose only task counts, blockers and team templates."),
    ] = False,
) -> None:
    """Run the scoped MCP server on standard input and output."""
    try:
        from alveo.server.mcp import run_stdio
    except ModuleNotFoundError:
        fail(ValueError("Install ALVEO with the mcp extra to run the local MCP server."))
    try:
        run_stdio(config, token_file, workforce=workforce)
    except (OSError, ValueError) as exc:
        fail(exc)


@app.command()
def console(
    tenant: str,
    project: str,
    feature: Annotated[str, typer.Option("--feature")],
    config: Annotated[Path, typer.Option("--config")],
    token_file: Annotated[Path, typer.Option("--token-file")],
) -> None:
    """Inspect one registered project and review plans from the keyboard."""
    import sqlite3

    try:
        from alveo.ui.terminal import Terminal
    except ModuleNotFoundError:
        fail(ValueError("Install ALVEO with the sidecar extra to use the terminal."))
    try:
        Terminal(config, token_file, tenant, project, feature).interact()
    except (ValueError, OSError, sqlite3.Error):
        fail(ValueError("Check the Sidecar grant, project, feature and private files."))
