"""Install a reviewed offline wheel and the matching project Skill in one session."""

import hashlib
import io
import os
import shutil
import sys
import termios
import zipfile
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import ProjectRoot, emit, fail


def _install(
    root: Path, slot: Path, wheel: Path, sha256: str, uv: Path, cache: Path, approval: str | None
) -> dict[str, object]:
    from alveo.bootstrap.chat_skill import skill_connection
    from alveo.bootstrap.discovery import _root_path
    from alveo.bootstrap.lifecycle import manage_package
    from alveo.bootstrap.project import _json_bytes
    from alveo.bootstrap.update import (
        _WHEEL,
        _binary,
        _cache,
        _dedicated,
        _directory,
        _file,
        _health,
        _stage,
    )

    root = _root_path(root)
    if uv.is_relative_to(root) or cache.is_relative_to(root) or root.is_relative_to(cache):
        raise ValueError("Keep the trusted uv executable and cache outside the project.")
    if any(slot.is_relative_to(p) or p.is_relative_to(slot) for p in (root, cache)):
        raise ValueError("Keep the dedicated CLI outside the project and uv cache.")
    parent = _directory(slot.parent)
    _directory(wheel.parent)
    name = _WHEEL.fullmatch(wheel.name)
    data = _file(wheel)
    if not name or hashlib.sha256(data).hexdigest() != sha256 or uv.name != "uv":
        raise ValueError("Check the ALVEO wheel, SHA-256 and trusted uv executable.")
    skill = skill_connection(root, None)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        path = "alveo/catalog/skills/alveo/SKILL.md"
        if (
            archive.namelist().count(path) != 1
            or archive.getinfo(path).file_size != len(str(skill["content"]).encode())
            or archive.read(path) != str(skill["content"]).encode()
        ):
            raise ValueError("Run the installer from the matching reviewed wheel.")
    python = Path(sys.executable).resolve(strict=True)
    installer, interpreter, cached = _binary(uv), _binary(python), _cache(cache)
    receipt = slot / ".alveo-install"
    existing = os.path.lexists(slot)
    if existing:
        _directory(slot)
        _dedicated(slot)
        current = manage_package("uninstall", slot, None, None, None)
        if _file(slot / wheel.name) != data or _file(receipt) != str(current["digest"]).encode():
            raise ValueError("Installation changed. Preserve it and select a fresh destination.")
    body = {
        "schema_version": 1,
        "operation": "reuse" if existing else "install",
        "destination": str(slot),
        "parent": parent,
        "launcher": str(slot / "bin/alveo"),
        "wheel": str(wheel),
        "sha256": sha256,
        "uv": installer,
        "python": interpreter,
        "cache": [str(cache), cached],
        "previous": current["digest"] if existing else None,
        "skill": skill,
        "offline": True,
    }
    digest = hashlib.sha256(_json_bytes(body)).hexdigest()
    if approval is not None:
        if digest != approval:
            raise ValueError("Installation changed. Review the current preview.")
        if not existing:
            _stage(
                slot, parent, wheel, data, sha256, uv, installer, python, interpreter, cache, cached
            )
            _dedicated(slot)
            _health(slot, name.group(1))
            checked = manage_package("uninstall", slot, None, None, None)
            with receipt.open("xb") as file:
                file.write(str(checked["digest"]).encode())
        try:
            skill = skill_connection(root, str(skill["digest"]))
        except (OSError, ValueError):
            raise ValueError(
                "CLI installed. Skill not confirmed. Preserve existing files and preview again."
            ) from None
    return {**body, "skill": skill, "digest": digest, "applied": approval is not None}


def install(
    wheel: Annotated[Path, typer.Argument(help="Reviewed local ALVEO wheel.")],
    sha256: Annotated[str, typer.Option(help="Independently reviewed wheel digest.")],
    root: ProjectRoot = Path("."),
    destination: Annotated[Path | None, typer.Option()] = None,
    uv: Annotated[Path | None, typer.Option()] = None,
    cache_dir: Annotated[Path | None, typer.Option()] = None,
    approve_plan: Annotated[str | None, typer.Option()] = None,
    interactive: Annotated[bool, typer.Option("--interactive")] = False,
) -> None:
    """Preview an offline CLI and Codex Skill install. Use --interactive for one confirmation."""
    from alveo.cli.start import _interactive

    try:
        if interactive and not _interactive():
            raise ValueError(
                "Interactive approval requires a terminal. Use --approve-plan instead."
            )
        if interactive and approve_plan is not None:
            raise ValueError("Choose either interactive review or a digest.")
        slot = destination or Path.home() / ".alveo-cli"
        cache = cache_dir or Path(os.environ.get("UV_CACHE_DIR", Path.home() / ".cache/uv"))
        binary = uv or Path(shutil.which("uv") or "").resolve(strict=True)
        args = (root, slot, wheel.absolute(), sha256, binary, cache)
        report = _install(*args, approve_plan)
        if interactive:
            skill = report["skill"]
            assert isinstance(skill, dict)
            typer.echo(f"CLI  {report['operation']} {ascii(report['launcher'])}")
            typer.echo(f"Wheel  {ascii(report['wheel'])}")
            typer.echo(f"SHA-256  {sha256}")
            typer.echo(f"Offline uv  {ascii(binary.as_posix())}")
            typer.echo(f"Project  {ascii(skill['root'])}")
            typer.echo(f"Codex Skill  {skill['operation']} {skill['path']}")
            typer.echo(
                "No chat or shell profile changes. Omit --interactive to see the full Skill."
            )
            if sys.stdin.isatty():
                termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)
            if not typer.confirm("Install the reviewed CLI and project Skill?", default=False):
                return
            report = _install(*args, str(report["digest"]))
            typer.echo(f"CLI ready at {ascii(report['launcher'])}. Add its bin directory to PATH.")
            typer.echo("Reopen the project in Codex and ask ALVEO to start.")
        else:
            emit(report)
    except (OSError, zipfile.BadZipFile, RuntimeError):
        fail(
            ValueError(
                "Check the wheel and dedicated slot. Preserve partial installs and retry "
                "with a fresh destination."
            )
        )
    except ValueError as exc:
        fail(exc)
