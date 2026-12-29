"""Public ALVEO entry point and shared Typer configuration."""

import os
import sys
from typing import TYPE_CHECKING, Annotated

import typer
from typer._completion_classes import completion_init


def _version_option(value: bool) -> None:
    if value:
        from alveo.cli.diagnostics import product_version

        typer.echo(f"alveo {product_version()}")
        raise typer.Exit()


def cli(
    version_option: Annotated[
        bool,
        typer.Option(
            "--version", callback=_version_option, is_eager=True, help="Show the installed version."
        ),
    ] = False,
) -> None:
    """Discover, validate and manage ALVEO projects."""


def _root() -> typer.Typer:
    group = typer.Typer(
        no_args_is_help=True,
        pretty_exceptions_show_locals=False,
        help="Local AI-DLC and agent workforce tooling.",
        add_completion=False,
    )
    group.callback()(cli)
    return group


def _add_start(group: typer.Typer) -> None:
    from alveo.cli.start import start_command

    group.command(name="start")(start_command)


if TYPE_CHECKING:
    from alveo.cli._commands import app as app
else:

    def __getattr__(name: str) -> typer.Typer:
        """Expose the complete application without loading it on every startup."""
        if name == "app":
            from alveo.cli._commands import app

            return app
        raise AttributeError(name)


def main() -> None:
    completion_init()
    # Typer still handles all arguments. Respect an embedder's preloaded
    # callbacks and keep the full command catalog for shell completion.
    if (
        sys.argv[1:2] == ["start"]
        and "alveo.cli._commands" not in sys.modules
        and not any(k.endswith("_COMPLETE") for k in os.environ)
    ):
        group = _root()
        _add_start(group)
    else:
        from alveo.cli._commands import app as group

    group()
