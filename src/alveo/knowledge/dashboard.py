"""Publish a reviewed, immutable set of ordinary Markdown pages to a bound vault."""

import hashlib
import os
import re
import secrets
from pathlib import Path, PurePosixPath
from typing import Literal
from urllib.parse import quote

from alveo.bootstrap._workspace_store import _store_dir
from alveo.bootstrap.discovery import _directory, _read
from alveo.bootstrap.workspace import (
    _Binding,
    _employee_role,
    _observe_source,
    _packaged_roles,
    _selected,
    _verify_repository,
    _verify_selection,
)
from alveo.config.workspace import WorkspaceSource
from alveo.knowledge.access import _SENSITIVE_PATH
from alveo.knowledge.generate import _markdown
from alveo.knowledge.journal import _digest
from alveo.providers.specs.speckit import list_speckit_tasks
from alveo.storage._atomic import rename_no_replace


def _render(
    binding: _Binding,
    project: str,
    vault: str,
    fd: int,
    audience: str,
    repository: str | None,
    feature: str | None,
    blockers: str | None,
    decisions: str | None,
) -> tuple[dict[str, str], dict[str, str]]:
    settings = binding.manifest.projects[project]
    refs = {}
    progress = "unknown"
    pages = {key: "Unknown" for key in ("Tasks", "Agents", "Roles", "Blockers", "Decisions")}
    title = "Project"
    if audience == "shared":
        if repository or feature or blockers or decisions:
            raise ValueError("Shared pages cannot reference internal project sources.")
    else:
        title = _markdown(project)
        if bool(repository) != bool(feature):
            raise ValueError("Select a repository and feature together.")
        if repository and feature:
            if repository not in settings.repositories:
                raise ValueError("Repository outside this project.")
            source = binding.bindings[repository]
            registration = source.registration
            if (
                not registration
                or registration.project_id != project
                or registration.provider != "spec-kit"
            ):
                raise ValueError("Choose this project's registered Spec Kit repository.")
            root = Path(source.path)
            _verify_repository(root, source)
            tasks = list_speckit_tasks(root, feature)
            _verify_repository(root, source)
            refs["tasks"] = tasks.sha256
            if tasks.tasks:
                progress = f"{sum(t.completed for t in tasks.tasks)}/{len(tasks.tasks)} completed"
                pages["Tasks"] = "\n".join(
                    f"- {t.id} · {'completed' if t.completed else 'open'}" for t in tasks.tasks
                )
        roles = _packaged_roles()
        agents = []
        assigned = {}
        for slot, assignment in sorted(settings.assignments.items()):
            profile = binding.manifest.employees[assignment.employee]
            _employee_role(profile, roles)
            assigned[profile.role.id] = f"- {profile.role.id} · {profile.role.version}"
            agents.append(
                f"- {assignment.employee} · {slot} · [{profile.role.id}](Roles.md) "
                f"· {assignment.runtime}"
            )
        if agents:
            pages["Agents"] = "\n".join(agents)
            pages["Roles"] = "\n".join(sorted(assigned.values()))
        for label, name in (("Blockers", blockers), ("Decisions", decisions)):
            if name is None:
                continue
            path = WorkspaceSource(root=vault, path=name).path
            if _SENSITIVE_PATH.search(path) or any(
                re.fullmatch(r"ALVEO-[0-9a-f]{64}", part, re.IGNORECASE)
                for part in PurePosixPath(path).parts
            ):
                raise ValueError("Choose an original non-sensitive source note.")
            data = _read(fd, PurePosixPath(path), 1024 * 1024)
            refs[label] = hashlib.sha256(data).hexdigest()
            pages[label] = f"[Open the source note](../{quote(path, safe='/')})"
    links = "\n".join(f"- [{name}]({name}.md)" for name in pages)
    pages["Project"] = f"{title}\n\nProgress · {progress}\n\n{links}"
    pages["Dashboard"] = f"[{title}](Project.md)\n\nProgress · {progress}\n\n{links}"
    rendered = {}
    for name, body in pages.items():
        back = "" if name == "Dashboard" else "\n[Dashboard](Dashboard.md)\n"
        rendered[name + ".md"] = (
            f"---\ngenerator: ALVEO\nschema: 1\naudience: {audience}\n---\n"
            f"\n# {name}\n\n{body}\n{back}"
        )
    return rendered, refs


def _verify_pages(fd: int, names: set[str], identity: str, expected: str) -> None:
    with os.scandir(fd) as entries:
        if any(entry.name not in names for entry in entries):
            raise ValueError("The dashboard contains additional files.")
    pages = {name: _read(fd, PurePosixPath(name), 1024 * 1024).decode() for name in names}
    if _digest([identity, pages]) != expected:
        raise ValueError("The dashboard changed. Preserve the local edits.")


def dashboard(
    store: Path,
    workspace: str,
    project: str,
    vault: str,
    *,
    audience: Literal["internal", "shared"] = "internal",
    repository: str | None = None,
    feature: str | None = None,
    blockers: str | None = None,
    decisions: str | None = None,
    previous: str | None = None,
    approve: str | None = None,
) -> dict[str, object]:
    location, binding = _selected(store, workspace)
    item = binding.manifest.projects.get(project)
    if (
        audience not in ("internal", "shared")
        or not item
        or vault not in item.sources
        or binding.manifest.roots.get(vault) != "vault"
    ):
        raise ValueError("Select an assigned project vault and a supported audience.")
    bound = binding.bindings[vault]
    path = Path(bound.path)
    identity = _digest([workspace, project, vault, bound.device, bound.inode, audience])
    with _store_dir(store, location), _directory(None, path.parts[1:]) as fd:

        def preview() -> tuple[dict[str, str], str, str]:
            with _directory(None, path.parts[1:]) as live:
                _observe_source(live, path, "vault", bound)
            _observe_source(fd, path, "vault", bound)
            pages, refs = _render(
                binding, project, vault, fd, audience, repository, feature, blockers, decisions
            )
            if previous is not None:
                if not re.fullmatch("ALVEO-[0-9a-f]{64}", previous):
                    raise ValueError("Use the previous reviewed dashboard directory.")
                with _directory(fd, (previous,)) as old:
                    _verify_pages(old, set(pages), identity, previous[6:])
            revision = _digest([identity, pages])
            pinned = hashlib.sha256(_verify_selection(store, location, binding)).hexdigest()
            approval = _digest(
                [pinned, revision, refs, previous, feature, repository, blockers, decisions]
            )
            return pages, revision, approval

        pages, revision, approval = preview()
        destination = "ALVEO-" + revision
        receipt: dict[str, object] = {
            "status": "published",
            "directory": destination,
            "digest": approval,
        }
        if approve is None:
            return {**receipt, "status": "preview", "pages": pages}
        if approval != approve:
            raise ValueError("The dashboard preview changed. Review it again.")
        try:
            os.stat(destination, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            pending = ".alveo-" + secrets.token_hex(16)
            os.mkdir(pending, 0o700, dir_fd=fd)
            with _directory(fd, (pending,)) as stage:
                for name, body in pages.items():
                    with os.fdopen(
                        os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=stage),
                        "wb",
                    ) as stream:
                        stream.write(body.encode())
                        stream.flush()
                        os.fsync(stream.fileno())
                os.fsync(stage)
                if preview() != (pages, revision, approval) or not os.path.samestat(
                    os.fstat(stage), os.stat(pending, dir_fd=fd, follow_symlinks=False)
                ):
                    raise ValueError("The selected source or stage changed.")
                _verify_pages(stage, set(pages), identity, revision)
                rename_no_replace(fd, pending, fd, destination)
                os.fsync(fd)
        with _directory(fd, (destination,)) as generation:
            _verify_pages(generation, set(pages), identity, revision)
        if preview() != (pages, revision, approval):
            raise ValueError("The dashboard inputs changed during publication. Review them again.")
        return receipt
