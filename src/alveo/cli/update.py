"""Short form of the approved dedicated uv package switch."""

import os
import sys
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import emit, fail


def update(
    replacement: Annotated[
        Path, typer.Argument(help="Prepared uv base or fresh wheel destination.")
    ],
    installation: Annotated[Path | None, typer.Option(help="Original installation base.")] = None,
    rollback: Annotated[str | None, typer.Option(help="Undo the original switch digest.")] = None,
    approve_plan: Annotated[str | None, typer.Option(help="Exact preview digest.")] = None,
    wheel: Annotated[Path | None, typer.Option(help="Reviewed local ALVEO wheel.")] = None,
    sha256: Annotated[str | None, typer.Option(help="Independent wheel SHA-256.")] = None,
    uv: Annotated[Path | None, typer.Option(help="Absolute trusted uv executable.")] = None,
    cache_dir: Annotated[Path | None, typer.Option(help="Prepared offline uv cache.")] = None,
) -> None:
    """Preview or switch to a staged uv installation or a reviewed offline wheel."""
    from alveo.bootstrap.lifecycle import manage_package

    if installation is None:
        # The launcher link stays in the original slot, even after an upgrade.
        # Resolving it would select the replacement and lose the rollback path.
        command = Path(sys.argv[0])
        if not command.is_absolute() or command.parts[-2:] != ("bin", "alveo"):
            fail(ValueError("Specify --installation with the original dedicated uv directory."))
        installation = command.parent.parent
    try:
        if any(value is not None for value in (wheel, sha256, uv, cache_dir)):
            from alveo.bootstrap.update import update_wheel

            if wheel is None or sha256 is None or uv is None or rollback is not None:
                raise ValueError("Use --wheel, --sha256 and --uv together without --rollback.")
            if cache_dir is None:
                cache_dir = Path(os.environ.get("UV_CACHE_DIR", Path.home() / ".cache/uv"))
            report = update_wheel(
                installation, replacement, wheel, sha256, uv, cache_dir, approve_plan
            )
            if approve_plan is None:
                emit(report)
                return
            switch = report["switch"]
            assert isinstance(switch, dict)
        else:
            report = manage_package("upgrade", installation, replacement, rollback, approve_plan)
            switch = report
    except (OSError, ValueError) as exc:
        fail(exc)
    if rollback is None:
        report["rollback_preview"] = [
            "alveo",
            "update",
            str(replacement),
            "--installation",
            str(installation),
            "--rollback",
            switch["digest"],
        ]
    emit(report)
