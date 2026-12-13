"""Compile a single-project owner declaration through the Workspace binding service."""

from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from alveo.bootstrap.workspace_team import with_starter
from alveo.config.models import RuntimeId
from alveo.config.workspace import RootKind, WorkspaceManifest, WorkspaceProject


def simple_workspace(
    workspace_id: str,
    vaults: list[Path],
    sources: list[Path],
    repos: list[Path],
    *,
    starter: RuntimeId | None,
) -> tuple[WorkspaceManifest, dict[str, Path]]:
    if len(vaults) + len(sources) != 1:
        raise ValueError("Select exactly one Workspace knowledge folder with --vault or --source.")
    if len(repos) > 63:
        raise ValueError("A Workspace supports up to 64 roots including its knowledge folder.")
    paths = {"notes": (vaults or sources)[0]}
    root_kinds: dict[str, RootKind] = {"notes": "vault" if vaults else "knowledge"}
    repositories = []
    for index, repo in enumerate(repos, start=1):
        name = f"repo-{index}"
        paths[name] = repo
        root_kinds[name] = "repository"
        repositories.append(name)
    kind: Literal["business", "hybrid", "software"] = "business"
    if repositories:
        kind = "hybrid" if vaults else "software"
    project = WorkspaceProject(kind=kind, sources=("notes",), repositories=tuple(repositories))
    try:
        manifest = WorkspaceManifest(
            schema_version=1,
            workspace_id=workspace_id,
            policy_revision="local-v1",
            roots=root_kinds,
            projects={workspace_id: project},
        )
    except ValidationError:
        raise ValueError(
            "Enter a Workspace ID using lowercase letters, digits and hyphens."
        ) from None
    if starter is not None:
        manifest = with_starter(manifest, starter)
    return manifest, paths
