"""ALVEO public command-line interface."""

from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal

import typer
from typer._completion_classes import completion_init
from typer._completion_shared import get_completion_script

from alveo.cli._output import JsonOutput, ProjectRoot, emit, fail
from alveo.cli.accept import accept as accept_command
from alveo.cli.astro import astro as astro_command
from alveo.cli.audit import app as audit_app
from alveo.cli.bootstrap import app as bootstrap_app
from alveo.cli.brief import brief as brief_command
from alveo.cli.chat_conflicts import resolve as resolve_command
from alveo.cli.connect import connect as connect_command
from alveo.cli.controls import controls as controls_command
from alveo.cli.coordinator import resume as resume_command
from alveo.cli.daily_learning import improve, transfer
from alveo.cli.desktop_opinion import second_opinion
from alveo.cli.diagnostics import environment_report, product_version
from alveo.cli.foreground import coordinate as coordinate_command
from alveo.cli.github import github as github_command
from alveo.cli.hooks import app as hooks_app
from alveo.cli.install import install as install_command
from alveo.cli.knowledge import app as knowledge_app
from alveo.cli.learning import app as learning_app
from alveo.cli.memory import memory as memory_command
from alveo.cli.office import office as office_command
from alveo.cli.openbot import app as openbot_app
from alveo.cli.project_chats import chat as chat_command
from alveo.cli.project_chats import web as web_command
from alveo.cli.recovery import app as recovery_app
from alveo.cli.registry import app as registry_app
from alveo.cli.runs import app as run_app
from alveo.cli.runtimes import app as runtime_app
from alveo.cli.sidecar import app as sidecar_app
from alveo.cli.skills import app as skills_app
from alveo.cli.solo import app as solo_app
from alveo.cli.start import start_command
from alveo.cli.task_updates import app as task_updates_app
from alveo.cli.transfer_check import check_transfer
from alveo.cli.update import update as update_command
from alveo.cli.visual_checks import checks as checks_command
from alveo.cli.wizard import agent_app, team_app
from alveo.cli.workflows import app as workflow_app
from alveo.cli.workspace import app as workspace_app
from alveo.config.schemas import ManifestType

_PROJECT_CONFIGURATION = "Project configuration"
_AGENT_TOOLS = "Agent and workflow tools"
_ADMIN_TOOLS = "Administration and integrations"

app = typer.Typer(
    no_args_is_help=True,
    pretty_exceptions_show_locals=False,
    help="Local AI-DLC and agent workforce tooling.",
    add_completion=False,
)
config_app = typer.Typer(no_args_is_help=True, help="Validate project manifests.")
project_app = typer.Typer(no_args_is_help=True, help="Inspect canonical project context.")
project_app.command(name="github")(github_command)
app.add_typer(project_app, name="project")
app.add_typer(run_app, name="run")
app.add_typer(workspace_app, name="workspace", rich_help_panel=_PROJECT_CONFIGURATION)
app.add_typer(config_app, name="config", rich_help_panel=_PROJECT_CONFIGURATION)
app.add_typer(bootstrap_app, name="bootstrap", rich_help_panel=_PROJECT_CONFIGURATION)
app.command(name="connect")(connect_command)
app.command(name="start")(start_command)
app.command(name="brief", rich_help_panel=_PROJECT_CONFIGURATION)(brief_command)
app.add_typer(agent_app, name="agent", rich_help_panel=_AGENT_TOOLS)
team_app.command(name="astro")(astro_command)
team_app.command(name="office")(office_command)
team_app.command(name="controls")(controls_command)
team_app.command(name="resume")(resume_command)
team_app.command(name="coordinate")(coordinate_command)
team_app.command(name="memory")(memory_command)
team_app.command(name="second-opinion")(second_opinion)
team_app.command(name="resolve")(resolve_command)
team_app.command(name="checks")(checks_command)
team_app.command(name="accept")(accept_command)
team_app.command(name="chat")(chat_command)
team_app.command(name="web")(web_command)
app.add_typer(team_app, name="team", rich_help_panel=_AGENT_TOOLS)
app.add_typer(workflow_app, name="workflow", rich_help_panel=_AGENT_TOOLS)
app.add_typer(registry_app, name="registry", rich_help_panel=_AGENT_TOOLS)
app.add_typer(knowledge_app, name="knowledge", rich_help_panel=_AGENT_TOOLS)
learning_app.command(name="improve")(improve)
learning_app.command(name="transfer")(transfer)
learning_app.command(name="check-transfer")(check_transfer)
app.add_typer(learning_app, name="learning", rich_help_panel=_AGENT_TOOLS)
app.add_typer(skills_app, name="skills", rich_help_panel=_AGENT_TOOLS)
app.add_typer(task_updates_app, name="tasks", rich_help_panel=_AGENT_TOOLS)
app.add_typer(solo_app, name="solo", rich_help_panel=_AGENT_TOOLS)
app.add_typer(recovery_app, name="recovery", rich_help_panel=_ADMIN_TOOLS)
app.add_typer(runtime_app, name="runtime", rich_help_panel=_ADMIN_TOOLS)
app.add_typer(sidecar_app, name="sidecar", rich_help_panel=_ADMIN_TOOLS)
app.add_typer(openbot_app, name="openbot", rich_help_panel=_ADMIN_TOOLS)
app.add_typer(hooks_app, name="hooks", rich_help_panel=_ADMIN_TOOLS)
app.add_typer(audit_app, name="audit", rich_help_panel=_ADMIN_TOOLS)
app.command(name="update", rich_help_panel=_ADMIN_TOOLS)(update_command)
app.command(name="install", rich_help_panel=_ADMIN_TOOLS)(install_command)


def _version_option(value: bool) -> None:
    if value:
        typer.echo(f"alveo {product_version()}")
        raise typer.Exit()


@app.callback()
def cli(
    version_option: Annotated[
        bool,
        typer.Option(
            "--version", callback=_version_option, is_eager=True, help="Show the installed version."
        ),
    ] = False,
) -> None:
    """Discover, validate and manage ALVEO projects."""


class CompletionShell(StrEnum):
    BASH = "bash"
    ZSH = "zsh"
    FISH = "fish"


@app.command(rich_help_panel=_PROJECT_CONFIGURATION)
def completion(shell: CompletionShell) -> None:
    """Print the completion script for an explicit shell."""
    # Use the pinned Typer generator without probing the process tree for a shell.
    typer.echo(
        get_completion_script(
            prog_name="alveo",
            complete_var="_ALVEO_COMPLETE",
            shell=shell.value,
        )
    )


@app.command()
def doctor(
    json_output: JsonOutput = False,
    require_runtime: Annotated[
        Literal["codex", "claude-code"] | None,
        typer.Option(
            "--require-runtime", help="Fail when the selected execution profile is unavailable."
        ),
    ] = None,
) -> None:
    """Check the local environment without launching runtimes."""
    report = environment_report()
    if json_output:
        emit(report)
    else:
        typer.echo(f"ALVEO {report['alveo']}")
        typer.echo("Local CLI available. Runtime inventory was discovered without launching tools.")
        emit({"tools": report["tool_discovery"], "runtimes": report["runtime_inventory"]})
    if (
        require_runtime is not None
        and not report["runtime_inventory"][require_runtime]["execution_available"]
    ):
        raise typer.Exit(2)


@app.command(rich_help_panel=_ADMIN_TOOLS)
def capabilities(json_output: JsonOutput = False) -> None:
    """Report which ALVEO operations are currently available."""
    report = environment_report()
    if not json_output:
        typer.echo("ALVEO capabilities")
    emit(report["capabilities"])


@app.command(rich_help_panel=_PROJECT_CONFIGURATION)
def inspect(
    root: Annotated[
        list[Path] | None,
        typer.Option("--root", help="Project root. Repeat for explicitly scoped workspaces."),
    ] = None,
    json_output: JsonOutput = False,
    vaults_only: Annotated[
        bool,
        typer.Option("--vaults-only", help="Find Obsidian Vault markers under explicit roots."),
    ] = False,
) -> None:
    """Discover project artifacts without executing project code."""
    from alveo.bootstrap.discovery import discover_roots, discover_vaults

    try:
        report = discover_vaults(root or []) if vaults_only else discover_roots(root or [Path(".")])
    except (OSError, ValueError) as exc:
        fail(exc)
    if not json_output:
        typer.echo(
            f"Project discovery for {report['root']}" if "root" in report else "Workspace discovery"
        )
    emit(report)


ManifestKind = Annotated[
    ManifestType,
    typer.Option("--kind", help="Select the manifest format."),
]


@config_app.command()
@app.command(rich_help_panel=_PROJECT_CONFIGURATION)
def validate(
    path: Annotated[Path, typer.Argument(help="Manifest file in JSON or YAML.")],
    json_output: JsonOutput = False,
    kind: ManifestKind = "bootstrap",
) -> None:
    """Check a manifest offline without selecting roots, installing or activating definitions."""
    from alveo.config import BootstrapManifest, ManifestError
    from alveo.config.schemas import load_typed_manifest
    from alveo.config.workspace import WorkspaceManifest

    try:
        document = load_typed_manifest(path, kind)
    except ManifestError as exc:
        fail(exc)
    if isinstance(document, WorkspaceManifest):
        key, identifier = "workspace_id", document.workspace_id
    elif isinstance(document, BootstrapManifest):
        key, identifier = "project_id", document.project.id
    else:
        key, identifier = "kind", kind
    if json_output:
        emit({"valid": True, key: identifier})
    else:
        typer.echo(f"Valid manifest for {identifier}.")


@config_app.command()
def schema(kind: ManifestKind = "bootstrap") -> None:
    """Print a generated JSON Schema with a typed example."""
    from alveo.config.schemas import manifest_schema

    emit(manifest_schema(kind))


@app.command()
def status(root: ProjectRoot = Path("."), json_output: JsonOutput = False) -> None:
    """Report registration state for the requested project root."""
    from alveo.bootstrap.project import registration_status

    try:
        report = registration_status(root)
    except (OSError, ValueError) as exc:
        fail(exc)
    if json_output:
        emit(report)
    else:
        typer.echo(f"{report['root']}: {report['status']}")


@project_app.command("context")
def project_context(
    root: ProjectRoot = Path("."),
    feature: Annotated[
        str | None,
        typer.Option("--feature", help="Feature ID or project-relative provider feature path."),
    ] = None,
    json_output: JsonOutput = False,
    provider: Annotated[
        Literal["spec-kit", "openspec", "cc-sdd", "native", "none"] | None,
        typer.Option("--provider", help="Select the canonical provider for an unregistered root."),
    ] = None,
    provider_root: Annotated[
        str | None, typer.Option("--provider-root", help="Project-relative cc-sdd directory.")
    ] = None,
    native_manifest: Annotated[
        str | None, typer.Option("--native-manifest", help="Project-relative native manifest.")
    ] = None,
) -> None:
    """Return canonical references and content digests from the selected provider."""
    from alveo.bootstrap.discovery import discover_project
    from alveo.bootstrap.project import BootstrapError, registration_status
    from alveo.orchestration.lifecycle import resolve_lifecycle
    from alveo.providers.specs import read_alternate_context
    from alveo.providers.specs.speckit import read_speckit_context

    try:
        registration = registration_status(root)
        selected: str
        if registration["status"] == "registered":
            selected = str(registration["provider"])
            if provider is not None and provider != selected:
                raise BootstrapError("The requested provider conflicts with the registered owner.")
            lifecycle = {"id": registration["lifecycle"], "source": "registration"}
        else:
            if provider is None:
                observed = discover_project(root)
                if not observed.provider_inventory_complete or len(observed.root_providers) != 1:
                    raise BootstrapError(
                        "Canonical context requires an unambiguous specification provider."
                    )
                selected = observed.root_providers[0]
            else:
                selected = provider
            kind: Literal["standalone", "software"] = (
                "standalone" if selected == "none" else "software"
            )
            default = resolve_lifecycle(kind, canonical_provider="none")
            lifecycle = {"id": default.id, "source": default.source}

        if selected == "spec-kit":
            if provider_root is not None or native_manifest is not None:
                raise BootstrapError(
                    "Use the selected Spec Kit feature directory for the override."
                )
            result = read_speckit_context(root, feature).to_dict()
        else:
            result = read_alternate_context(
                root,
                selected,
                feature,
                provider_root=provider_root,
                native_manifest=native_manifest,
            ).to_dict()
    except (OSError, ValueError) as exc:
        fail(exc)
    if not json_output:
        typer.echo("Canonical project context")
    emit({**result, "lifecycle": lifecycle})


@project_app.command("references")
def project_refs(
    root: ProjectRoot = Path("."),
    feature: Annotated[str | None, typer.Option("--feature")] = None,
) -> None:
    """Resolve the registered manifest's canonical project and feature links."""
    from alveo.context.project import project_references

    try:
        report = project_references(root, feature)
    except (OSError, ValueError) as exc:
        fail(exc)
    emit(report)


@project_app.command("speckit-capabilities")
def project_speckit_capabilities(
    root: ProjectRoot = Path("."),
    integration: Annotated[str | None, typer.Option("--integration")] = None,
) -> None:
    """Inspect installed Spec Kit stages and optional tooling without running them."""
    from alveo.providers.specs.speckit_tooling import inspect_speckit_tooling

    try:
        report = inspect_speckit_tooling(root, integration=integration)
    except (OSError, ValueError) as exc:
        fail(exc)
    emit(report)


@app.command(rich_help_panel=_PROJECT_CONFIGURATION)
def diff(
    config: Annotated[Path, typer.Option("--config", help="Manifest file in JSON or YAML.")],
    root: ProjectRoot = Path("."),
    json_output: JsonOutput = False,
) -> None:
    """Show the same read-only proposed changes as the setup preview."""
    from alveo.bootstrap.project import compile_plan
    from alveo.config import load_manifest

    try:
        report = compile_plan(load_manifest(config), root).to_dict()
    except (OSError, ValueError) as exc:
        fail(exc)
    if not json_output:
        typer.echo("ALVEO setup diff")
    emit(report)


@app.command("init", rich_help_panel=_PROJECT_CONFIGURATION)
@app.command("attach", rich_help_panel=_PROJECT_CONFIGURATION)
@app.command()
def setup(
    config: Annotated[
        Path | None, typer.Option("--config", help="Manifest file in JSON or YAML.")
    ] = None,
    root: Annotated[Path | None, typer.Option(help="Project registration root.")] = None,
    workspace: Annotated[str | None, typer.Option(help="Set up a Workspace by ID.")] = None,
    workspace_store: Annotated[
        Path | None, typer.Option(help="Private Workspace directory.")
    ] = None,
    bind: Annotated[
        list[str] | None,
        typer.Option(metavar="ID=PATH", help="Map a Workspace manifest root. Repeat per root."),
    ] = None,
    advanced: Annotated[
        bool, typer.Option("--advanced", help="Ask about runtime automation and dispatch budgets.")
    ] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Preview without writing.")] = False,
    non_interactive: Annotated[
        bool,
        typer.Option("--non-interactive", help="Do not prompt."),
    ] = False,
    approve_plan: Annotated[
        str | None,
        typer.Option("--approve-plan", help="Digest of the reviewed setup plan."),
    ] = None,
    json_output: JsonOutput = False,
    session: Annotated[
        Path | None, typer.Option("--session", help="New owner-private setup journal directory.")
    ] = None,
    resume: Annotated[
        Path | None, typer.Option("--resume", help="Continue from an existing setup journal.")
    ] = None,
    revise: Annotated[
        bool, typer.Option("--revise", help="Reopen the answers in a saved setup journal.")
    ] = False,
) -> None:
    """Preview or apply a registration from a wizard or validated manifest."""
    from alveo.bootstrap.project import BootstrapError, apply_plan, compile_plan
    from alveo.bootstrap.wizard import WizardSession
    from alveo.cli.wizard import collect_manifest
    from alveo.config import load_manifest

    try:
        if workspace is not None:
            from alveo.cli.workspace_setup import setup_workspace

            if root is not None or advanced or session or resume or revise:
                raise BootstrapError("Use Workspace setup separately from project registration.")
            setup_workspace(
                workspace,
                workspace_store,
                config,
                bind,
                dry_run=dry_run,
                non_interactive=non_interactive,
                json_output=json_output,
                approval=approve_plan,
            )
            return
        if workspace_store is not None or bind:
            raise BootstrapError("Select --workspace to use Workspace options.")
        root = root or Path(".")
        if sum(option is not None for option in (config, session, resume)) > 1:
            raise BootstrapError("Select exactly one of --config, --session or --resume.")
        if advanced and (config is not None or resume is not None):
            raise BootstrapError("Use --advanced when starting a new setup wizard.")
        if revise and (resume is None or non_interactive):
            raise BootstrapError("Revising a setup journal requires interactive --resume.")
        wizard = None
        if config is not None:
            manifest = load_manifest(config)
        else:
            if non_interactive and resume is None:
                raise BootstrapError("Non-interactive setup requires --config or --resume.")
            wizard = (
                WizardSession.resume(root, resume)
                if resume
                else WizardSession.start(root, session, advanced=advanced)
            )
            if revise:
                wizard.answer("back")
            manifest = collect_manifest(wizard, non_interactive=non_interactive)
            wizard.require_current()
        binding = wizard.project_binding if wizard is not None else None
        plan = compile_plan(manifest, binding[0] if binding is not None else root)
        if wizard is not None:
            wizard.require_current()
            if (plan.root, plan.root_identity) != binding:
                raise BootstrapError("The compiled plan does not match the setup project root.")
        report = plan.to_dict()
        if dry_run:
            emit(report)
            return
        if plan.needs_create and approve_plan is None:
            if non_interactive or json_output:
                raise BootstrapError("Use --approve-plan with the digest from --dry-run.")
            emit(report)
            if not typer.confirm("Apply this setup plan?", default=False):
                raise typer.Exit(1)
            approve_plan = str(report["digest"])
        if wizard is not None:
            wizard.require_current()
        changed = apply_plan(plan, approve_plan or "")
    except (OSError, ValueError) as exc:
        fail(exc)
    if json_output:
        emit({**report, "status": "created" if changed else "unchanged"})
    else:
        typer.echo("Project registered." if changed else "Project is already registered.")


@app.command(rich_help_panel=_PROJECT_CONFIGURATION)
def export(root: ProjectRoot = Path(".")) -> None:
    """Export portable configuration from a registered project as versioned JSON."""
    from alveo.bootstrap.lifecycle import export_bundle

    try:
        bundle = export_bundle(root)
    except (OSError, ValueError) as exc:
        fail(exc)
    emit(bundle.model_dump(mode="json", exclude_none=True))


@app.command("import", rich_help_panel=_PROJECT_CONFIGURATION)
def import_bundle(
    bundle: Path,
    root: ProjectRoot = Path("."),
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Preview without writing.")] = False,
    approve_plan: Annotated[
        str | None, typer.Option("--approve-plan", help="Digest of the reviewed import plan.")
    ] = None,
) -> None:
    """Validate portable configuration and use the registered workspace setup flow."""
    from alveo.bootstrap.lifecycle import load_bundle
    from alveo.bootstrap.project import BootstrapError, apply_plan, compile_plan

    try:
        plan = compile_plan(load_bundle(bundle), root)
        report = plan.to_dict()
        if dry_run:
            emit(report)
            return
        if plan.needs_create and approve_plan is None:
            raise BootstrapError("Use --approve-plan with the digest from --dry-run.")
        changed = apply_plan(plan, approve_plan or "")
    except (OSError, ValueError) as exc:
        fail(exc)
    emit({**report, "status": "created" if changed else "unchanged"})


@app.command(rich_help_panel=_PROJECT_CONFIGURATION)
def detach(
    root: ProjectRoot = Path("."),
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Preview without writing.")] = False,
    approve_plan: Annotated[
        str | None, typer.Option("--approve-plan", help="Digest of the reviewed detach plan.")
    ] = None,
) -> None:
    """Archive the product-owned registration in its current project directory."""
    from alveo.bootstrap.ownership import apply_detach, compile_detach
    from alveo.bootstrap.project import BootstrapError

    try:
        plan = compile_detach(root)
        report = plan.to_dict()
        if dry_run:
            emit(report)
            return
        if plan.record is not None and approve_plan is None:
            raise BootstrapError("Use --approve-plan with the digest from --dry-run.")
        changed = apply_detach(plan, approve_plan or "")
    except (OSError, ValueError) as exc:
        fail(exc)
    emit({**report, "status": "detached" if changed else "unregistered"})


@project_app.command()
def migrate_legacy(
    root: ProjectRoot = Path("."),
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Preview without writing.")] = False,
    approve_plan: Annotated[
        str | None, typer.Option("--approve-plan", help="Digest of the reviewed migration plan.")
    ] = None,
) -> None:
    """Create an ALVEO registration from portable settings in a legacy checkout."""
    from alveo.bootstrap.lifecycle import compile_legacy_migration
    from alveo.bootstrap.project import BootstrapError, apply_plan

    try:
        plan = compile_legacy_migration(root)
        report = plan.to_dict()
        if dry_run:
            emit(report)
            return
        if plan.needs_create and approve_plan is None:
            raise BootstrapError("Use --approve-plan with the digest from --dry-run.")
        changed = apply_plan(plan, approve_plan or "")
    except (OSError, ValueError) as exc:
        fail(exc)
    emit({**report, "status": "migrated" if changed else "unchanged"})


@project_app.command()
def restore(
    archive: str,
    sha256: Annotated[str, typer.Option("--sha256", help="Archive digest from the detach report.")],
    root: ProjectRoot = Path("."),
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Preview without writing.")] = False,
    approve_plan: Annotated[
        str | None, typer.Option("--approve-plan", help="Digest of the reviewed restore plan.")
    ] = None,
) -> None:
    """Restore an exact detached registration after validating its archive and scope."""
    import hmac

    from alveo.bootstrap.lifecycle import compile_restore
    from alveo.bootstrap.project import BootstrapError, apply_plan

    try:
        plan, report = compile_restore(root, archive, sha256)
        if dry_run:
            emit(report)
            return
        if plan.needs_create and (
            approve_plan is None
            or not approve_plan.isascii()
            or not hmac.compare_digest(str(report["digest"]), approve_plan)
        ):
            raise BootstrapError("Use --approve-plan with the digest from --dry-run.")
        changed = apply_plan(plan, str(plan.to_dict()["digest"]))
    except (OSError, ValueError) as exc:
        fail(exc)
    emit({**report, "status": "restored" if changed else "unchanged"})


def main() -> None:
    completion_init()
    app()
