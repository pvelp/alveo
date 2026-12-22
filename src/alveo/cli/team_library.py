"""Install a tested packaged team using existing setup and registration ownership checks."""

import hashlib
import json
from pathlib import Path
from typing import Annotated

import typer

from alveo.bootstrap.ownership import apply_detach, compile_detach
from alveo.bootstrap.project import apply_plan, compile_plan, registered_manifest
from alveo.cli._output import ProjectRoot, emit, fail
from alveo.config import BootstrapManifest
from alveo.registry import load_builtin_catalog


def library(query: Annotated[str, typer.Option(help="Find a team, role or mission.")] = "") -> None:
    """Discover locally tested packaged teams and their setup Skill."""
    try:
        emit(load_builtin_catalog().library(query))
    except (OSError, ValueError) as exc:
        fail(exc)


def _rollback(
    root: Path, team: str, project: str, registration: str, approval: str | None
) -> dict[str, object]:
    manifest, _, digest = registered_manifest(root)
    plan = compile_detach(root)
    if (
        digest != registration
        or manifest.project.id != project
        or manifest.team.template != team
        or plan.record is None
        or plan.record.sha256 != digest
    ):
        raise ValueError("Check the installed project, team and exact registration digest.")
    return {
        **plan.to_dict(),
        "changed": apply_detach(plan, approval) if approval is not None else False,
    }


def _install(root: Path, team: str, project: str, approval: str | None) -> dict[str, object]:
    selection = load_builtin_catalog().library_team(team)
    solo = selection["review_policy"] == "human"
    manifest = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {
                "id": project,
                "kind": "standalone" if solo else "software",
                "roots": ["."],
            },
            "team": selection["team"],
            "security": {},
            "quality": None if solo else {},
        }
    )
    plan = compile_plan(manifest, root)
    lock = json.loads(plan.content).get("adoption_lock", {})
    preview = json.loads(plan.team_preview or b"{}")
    members = selection["members"]
    if (
        plan.team_preview is None
        or hashlib.sha256(plan.team_preview).hexdigest() != lock.get("packaged_team_sha256")
        or selection["template_sha256"] != preview["template_sha256"]
        or not isinstance(members, list)
        or preview["members"]
        != [
            {key: value for key, value in member.items() if key != "prerequisites"}
            for member in members
        ]
    ):
        raise ValueError("The installed preset differs from this packaged revision.")
    report = plan.to_dict()
    # Bind approval to the complete tested preset, including workflow and setup Skill.
    pin = f"alveo.team-install.v1:{report['digest']}:{selection['configuration_sha256']}"
    digest = hashlib.sha256(pin.encode()).hexdigest()
    if plan.needs_create and approval is not None and approval != digest:
        raise ValueError("Approval does not match the current team installation plan.")
    return {
        **report,
        "digest": digest,
        "selection": selection,
        "registration_sha256": hashlib.sha256(plan.content).hexdigest(),
        "changed": apply_plan(plan, str(report["digest"])) if approval is not None else False,
    }


def install_team(
    team: str,
    project: str,
    root: ProjectRoot = Path("."),
    approve_plan: Annotated[str | None, typer.Option(help="Digest of the reviewed plan.")] = None,
    rollback: Annotated[
        str | None, typer.Option(help="Archive this exact installed registration SHA-256.")
    ] = None,
) -> None:
    """Preview a new team registration or its rollback. Apply with --approve-plan."""
    try:
        if rollback is not None:
            emit(_rollback(root, team, project, rollback, approve_plan))
        else:
            emit(_install(root, team, project, approve_plan))
    except (OSError, ValueError) as exc:
        fail(exc)
