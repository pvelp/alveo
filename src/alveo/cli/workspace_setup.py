"""Owner wizard for new Workspaces and explicit portable root maps."""

import os
from pathlib import Path
from typing import get_args

import typer

from alveo.bootstrap.wizard import Question
from alveo.bootstrap.workspace import bind_workspace
from alveo.bootstrap.workspace_setup import simple_workspace
from alveo.cli._output import emit
from alveo.cli.workspace import _root_bindings
from alveo.config.loader import decode_document
from alveo.config.models import RuntimeId
from alveo.config.workspace import WorkspaceManifest, load_workspace_manifest


def _environment_roots(value: str) -> dict[str, Path]:
    try:
        roots = decode_document(value.encode(), as_json=True)
        if (
            not isinstance(roots, dict)
            or not roots
            or any(
                not isinstance(path, str) or not path or "\x00" in path for path in roots.values()
            )
        ):
            raise ValueError
        return {key: Path(path) for key, path in roots.items()}
    except (ValueError, RecursionError):
        raise ValueError(
            "Set ALVEO_WORKSPACE_ROOTS to a JSON object of root IDs and paths."
        ) from None


def _wizard(workspace: str) -> tuple[WorkspaceManifest, dict[str, Path]]:
    kind = Question("Folder type", "knowledge", ("knowledge", "vault"))
    source_type = kind.normalize(typer.prompt(kind.prompt, default=kind.default, err=True))
    notes = Path(typer.prompt("Knowledge folder path", err=True))
    repos: list[Path] = []
    while len(repos) < 63:
        answer = typer.prompt(
            "Git checkout path (Enter to finish)", default="", show_default=False, err=True
        )
        if not answer:
            break
        repos.append(Path(answer))
    starter: RuntimeId | None = None
    if repos:
        team = Question("Software starter team runtime", "none", ("none", *get_args(RuntimeId)))
        choice = team.normalize(typer.prompt(team.prompt, default=team.default, err=True))
        if choice != "none":
            from pydantic import TypeAdapter

            starter = TypeAdapter(RuntimeId).validate_python(choice)
    return simple_workspace(
        workspace,
        [notes] if source_type == "vault" else [],
        [notes] if source_type == "knowledge" else [],
        repos,
        starter=starter,
    )


def _show_new_project(preview: dict[str, object]) -> None:
    from alveo.bootstrap.workspace import _Binding

    plan = _Binding.model_validate({k: preview[k] for k in _Binding.model_fields if k in preview})
    manifest = plan.manifest
    project_id, project = next(iter(manifest.projects.items()))
    typer.echo(f"Workspace {manifest.workspace_id} / {project_id} ({project.kind})")
    typer.echo(f"Private store  {plan.store.path!r}")
    for name, binding in plan.bindings.items():
        typer.echo(f"{manifest.roots[name]}  {binding.path!r}")
        if manifest.roots[name] == "repository" and binding.registration is None:
            typer.echo("  Register this checkout separately before planning assigned work.")
    if project.assignments:
        team = project.assignments
        runtime = next(iter(team.values())).runtime
        typer.echo(f"{len(team)} employees for {runtime}  {', '.join(team)}")
    typer.echo("No runtime will start. No permissions will be granted.")
    typer.echo(f"Plan SHA-256  {preview['digest']}")


def setup_workspace(
    workspace: str,
    store: Path | None,
    config: Path | None,
    bindings: list[str] | None,
    *,
    dry_run: bool,
    non_interactive: bool,
    json_output: bool,
    approval: str | None,
) -> None:
    Question("Workspace ID", "workspace").normalize(workspace)
    if store is None:
        directory = os.getenv("ALVEO_WORKSPACE_STORE")
        if not directory:
            raise ValueError("Select --workspace-store or set ALVEO_WORKSPACE_STORE.")
        store = Path(directory)
    mapping = os.getenv("ALVEO_WORKSPACE_ROOTS")
    if dry_run and approval is not None:
        raise ValueError("Choose --dry-run or --approve-plan.")
    if config is None:
        if bindings or mapping is not None or non_interactive or approval is not None:
            raise ValueError("Workspace root maps and automated setup require --config.")
        if json_output and not dry_run:
            raise ValueError(
                "For a JSON wizard preview, use --dry-run. For automation, use --config."
            )
        manifest, roots = _wizard(workspace)
    else:
        manifest = load_workspace_manifest(config)
        if manifest.workspace_id != workspace:
            raise ValueError("The selected Workspace differs from the manifest.")
        if bindings and mapping is not None:
            raise ValueError("Choose --bind or ALVEO_WORKSPACE_ROOTS.")
        roots = (
            _environment_roots(mapping)
            if mapping is not None
            else _root_bindings(bindings or [], "--bind")
        )
    preview = bind_workspace(manifest, store, roots, new_project=config is None)
    if dry_run:
        emit(preview)
        return
    if approval is None:
        if json_output or non_interactive:
            raise ValueError("Use --approve-plan with the digest from --dry-run.")
        if config is None:
            _show_new_project(preview)
        else:
            emit(preview)
        if not typer.confirm("Save this Workspace binding?", default=False, err=True):
            raise typer.Exit(1)
        approval = str(preview["digest"])
    result = bind_workspace(manifest, store, roots, approval=approval, new_project=config is None)
    if json_output:
        emit(result)
    else:
        typer.echo("Workspace binding saved.")
