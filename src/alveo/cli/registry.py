"""Inspect roles, teams, Skill metadata and Power manifests."""

from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import JsonOutput, ProjectRoot, emit, fail
from alveo.cli.power_authoring import app as power_authoring_app
from alveo.cli.registry_authoring import app as registry_authoring_app
from alveo.cli.registry_locks import app as registry_locks_app
from alveo.cli.registry_portable import app as registry_portable_app
from alveo.registry import (
    load_builtin_catalog,
    load_builtin_power_catalog,
    load_power_manifest,
    read_skill_metadata,
)

app = typer.Typer(no_args_is_help=True, help="Inspect reusable definitions.")
app.add_typer(registry_authoring_app, name="author")
app.add_typer(registry_locks_app, name="locks")
app.add_typer(power_authoring_app, name="powers")
app.add_typer(registry_portable_app, name="portable")


@app.command()
def catalog(json_output: JsonOutput = False) -> None:
    """List packaged roles, teams and declared Power profiles."""
    try:
        inventory = load_builtin_catalog()
        power_catalog = load_builtin_power_catalog()
    except (OSError, ValueError) as exc:
        fail(exc)
    if not json_output:
        typer.echo("Built-in role, team and Power presets")
    emit(
        {
            "roles": [role.model_dump(mode="json", by_alias=True) for role in inventory.roles],
            "teams": [team.model_dump(mode="json", by_alias=True) for team in inventory.teams],
            **power_catalog.to_dict(),
        }
    )


@app.command()
def skill(directory: Path, json_output: JsonOutput = False) -> None:
    """Read Skill metadata from an explicitly selected local directory."""
    try:
        metadata = read_skill_metadata(directory)
    except (OSError, ValueError) as exc:
        fail(exc)
    if not json_output:
        typer.echo("Skill metadata")
    emit(metadata.model_dump(mode="json", by_alias=True))


@app.command()
def power(
    root: ProjectRoot = Path("."),
    file: Annotated[str, typer.Option("--file", help="Power file relative to the root.")] = (
        "power.yaml"
    ),
    json_output: JsonOutput = False,
) -> None:
    """Read a Power manifest and its declared requirements."""
    try:
        manifest = load_power_manifest(root, file)
    except (OSError, ValueError) as exc:
        fail(exc)
    if not json_output:
        typer.echo("Power manifest")
    emit(manifest.model_dump(mode="json", by_alias=True))


@app.command()
def bundle(
    archive: Path,
    lock: Annotated[Path, typer.Option("--lock", help="Pinned bundle lock document.")],
    trust: Annotated[Path, typer.Option("--trust", help="Owner-provisioned bundle trust policy.")],
    signature: Annotated[Path | None, typer.Option("--signature")] = None,
    stage: Annotated[
        Path | None, typer.Option("--stage", help="New directory inside an owner-private parent.")
    ] = None,
    approve_plan: Annotated[str | None, typer.Option("--approve-plan")] = None,
) -> None:
    """Inspect trusted archive contents and, with approval, stage inert files."""
    from alveo.security.intake import inspect_bundle

    try:
        result = inspect_bundle(
            archive, lock, trust, signature=signature, stage=stage, approve_plan=approve_plan
        )
    except (OSError, ValueError) as exc:
        fail(exc)
    emit(result)


@app.command()
def superpowers(
    profile: Annotated[str, typer.Option("--profile", help="Runtime profile ID.")],
    root: ProjectRoot = Path("."),
    feature: Annotated[str | None, typer.Option("--feature")] = None,
    task: Annotated[str | None, typer.Option("--task")] = None,
) -> None:
    """Inspect pinned Superpowers Skills and optionally bind to an existing Spec Kit task."""
    from alveo.providers.runtimes.profiles import runtime_profiles
    from alveo.providers.specs.aidlc_bridge import bind_speckit_lifecycle
    from alveo.registry.superpowers import superpowers_profile

    try:
        candidate = next((p for p in runtime_profiles() if p.profile_id == profile), None)
        if candidate is None:
            raise ValueError("Select a profile ID from alveo runtime profiles.")
        if (feature is None) != (task is None):
            raise ValueError("Specify --feature and --task together.")
        binding = (
            bind_speckit_lifecycle(root, feature, task)
            if feature is not None and task is not None
            else None
        )
        emit(superpowers_profile(candidate, binding))
    except (OSError, ValueError) as exc:
        fail(exc)
