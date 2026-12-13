"""Collect owner-local answers and preview project, role and team definitions."""

from collections.abc import Callable
from pathlib import Path
from typing import Annotated

import typer

from alveo.bootstrap.project import BootstrapError, _resolve_root
from alveo.bootstrap.wizard import WizardForm, WizardSession
from alveo.config import BootstrapManifest
from alveo.config.registry_authoring import (
    RegistryAuthoringPreview,
    compile_registry_authoring,
    load_authoring_catalog,
    preview_registry_authoring,
)

from ._output import JsonOutput, ProjectRoot, emit, fail

agent_app = typer.Typer(no_args_is_help=True, help="Prepare reusable agent role definitions.")
team_app = typer.Typer(no_args_is_help=True, help="Prepare reusable team definitions.")


def collect_manifest(session: WizardSession, *, non_interactive: bool) -> BootstrapManifest:
    if not non_interactive and not session.complete:
        typer.echo(
            "For a software project, type starter after naming it to use the packaged team "
            "and keep any existing specification provider. To choose a provider yourself, "
            "select it or choose none, then type defaults to fill unanswered options.",
            err=True,
        )
    return _collect(session, session.manifest, non_interactive=non_interactive)


def _collect[T](session: WizardSession, finish: Callable[[], T], *, non_interactive: bool) -> T:
    if non_interactive:
        return finish()
    if not session.complete:
        typer.echo(
            "Enter accepts the suggestion, back revisits a question, and skip uses its default.",
            err=True,
        )
    while True:
        if session.complete:
            try:
                return finish()
            except BootstrapError as exc:
                typer.echo(str(exc), err=True)
                session.answer("back")
        value: str = typer.prompt(
            session.question.prompt,
            default=session.suggested,
            type=str,
            hide_input=True,
            err=True,
        )
        try:
            session.answer(value)
        except BootstrapError as exc:
            session.require_current()
            typer.echo(str(exc), err=True)


@agent_app.command("create")
@team_app.command("create")
def create_definition(
    ctx: typer.Context,
    root: ProjectRoot = Path("."),
    config: Annotated[
        str | None, typer.Option(help="JSON or YAML proposal relative to root.")
    ] = None,
    session: Annotated[
        Path | None, typer.Option(help="New owner-private wizard directory.")
    ] = None,
    resume: Annotated[
        Path | None, typer.Option(help="Resume an existing wizard directory.")
    ] = None,
    revise: Annotated[bool, typer.Option(help="Reopen the answers in a saved wizard.")] = False,
    non_interactive: Annotated[bool, typer.Option(help="Do not prompt.")] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Explicit CI preview. Creation always previews.")
    ] = False,
    json_output: JsonOutput = False,
    catalog: Annotated[str | None, typer.Option(help="Separate owner-reviewed pin file.")] = None,
    capability: Annotated[
        list[str] | None, typer.Option(help="Declare an available capability for this preview.")
    ] = None,
) -> None:
    """Produce a validated, inert definition for review and separate registration."""
    form: WizardForm = "team" if ctx.parent and ctx.parent.info_name == "team" else "agent"
    kind = "team" if form == "team" else "role"
    capabilities = tuple(capability or ())
    try:
        if sum(option is not None for option in (config, session, resume)) > 1:
            raise BootstrapError("Select exactly one of --config, --session or --resume.")
        if revise and (resume is None or non_interactive):
            raise BootstrapError("Revising a wizard requires interactive --resume.")
        if config is not None:
            result = preview_registry_authoring(
                _resolve_root(root), config, catalog=catalog, capabilities=capabilities
            )
        else:
            if non_interactive and resume is None:
                raise BootstrapError("Non-interactive creation requires --config or --resume.")
            wizard = (
                WizardSession.resume(root, resume, form=form)
                if resume is not None
                else WizardSession.start(root, session, form=form)
            )
            if revise:
                wizard.answer("back")
            project, _ = wizard.project_binding

            def preview() -> RegistryAuthoringPreview:
                wizard.require_current()
                proposal = wizard.definition()
                origin = load_authoring_catalog(project, catalog) if catalog else None
                try:
                    result = compile_registry_authoring(
                        project, proposal, catalog=origin, capabilities=capabilities
                    )
                except ValueError as exc:
                    raise BootstrapError(str(exc)) from exc
                wizard.require_current()
                return result

            result = _collect(wizard, preview, non_interactive=non_interactive)
        if len(result.definitions) != 1 or result.definitions[0].kind != kind:
            raise BootstrapError(f"This command requires exactly one {kind} definition.")
    except (OSError, ValueError) as exc:
        fail(exc)
    emit(result.to_dict())
    if result.status == "blocked":
        raise typer.Exit(1)
