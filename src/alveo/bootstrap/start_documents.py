"""Plan creation-only project documents from a structured draft supplied in chat."""

import fcntl
import hashlib
import hmac
import os
import re
import stat
from pathlib import Path, PurePosixPath
from typing import Annotated, Self
from unicodedata import normalize

from pydantic import ConfigDict, Field, model_validator

from alveo.bootstrap.discovery import (
    _MAX_ENTRIES,
    _NATIVE_MANIFESTS,
    _PROVIDER_TREES,
    _directory,
    _discovery_root,
    _root_path,
    discover_project,
)
from alveo.bootstrap.project import (
    BootstrapError,
    _decode_registration,
    _identity,
    _json_bytes,
    _publish_registration,
    _read_managed_file,
    _read_registration,
    _require_managed_owner,
)
from alveo.config.models import ConfigModel
from alveo.context.brief import SOURCE_LIMIT
from alveo.context.request import CHAT_REQUEST_LIMIT
from alveo.providers.specs._inspection import LocalInspection
from alveo.security.secrets import validate_task_text

type _Line = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"^[^\n\r\t]+$")]


class Draft(ConfigModel):
    """The first assignment is separate from optional follow-up work."""

    model_config = ConfigDict(revalidate_instances="always")
    goal: _Line
    brief: str = Field(max_length=SOURCE_LIMIT)
    architecture: str = Field(max_length=SOURCE_LIMIT)
    tasks: list[_Line] = Field(max_length=64)
    first: str = Field(max_length=SOURCE_LIMIT)

    @model_validator(mode="after")
    def check_content(self) -> Self:
        for text in (self.goal, self.brief, self.architecture, self.first, *self.tasks):
            validate_task_text(text)
        return self


def _render(draft: Draft, provider: str) -> dict[str, str]:
    title = f"# {draft.goal.strip()}\n\n"
    result = {"brief.md": title + draft.brief.strip() + "\n"}
    if len(result["brief.md"].encode()) > SOURCE_LIMIT:
        raise BootstrapError("Shorten the brief before previewing it again.")
    if provider != "none":
        return result

    ru = re.search("[А-Яа-яЁё]", draft.goal)
    architecture = "Архитектура" if ru else "Architecture"
    first = "Первая задача" if ru else "First assignment"
    later = "Позже, вне этой задачи" if ru else "Later, outside this assignment"
    result["architecture.md"] = f"# {architecture}\n\n{draft.architecture.strip()}\n"
    request = f"# {first}\n\n{draft.first.strip()}\n"
    followups = [task.strip() for task in draft.tasks if task.strip() != draft.first.strip()]
    if followups:
        request += f"\n## {later}\n\n"
        request += "".join(f"- [ ] {task}\n" for task in followups)
    if len(request.encode()) > CHAT_REQUEST_LIMIT:
        raise BootstrapError("Shorten the assignment and follow-up list before previewing again.")
    result["request.md"] = request
    return result


def _names(fd: int, candidates: set[str]) -> set[str]:
    """Accept only the literal spelling of a proposed destination on every filesystem."""
    names: set[str] = set()
    with os.scandir(fd) as entries:
        for index, entry in enumerate(entries):
            if index >= _MAX_ENTRIES:
                raise BootstrapError("Directory too large to check document names. Omit the draft.")
            name = normalize("NFKC", entry.name).casefold().rstrip(" .")
            if name in candidates and name != entry.name:
                raise BootstrapError(f"Resolve the ambiguous name for {name} before previewing.")
            names.add(name)
    return names


def _targets(root: Path, fd: int, provider: str, rendered: dict[str, str]) -> dict[str, str]:
    if not rendered:
        return {}
    names = _names(fd, set(rendered))
    targets = rendered.copy()
    registration, _ = _read_registration(fd)
    if registration is not None:
        manifest, owner, _ = _decode_registration(registration)
        if owner != provider:
            raise BootstrapError("Use the registered provider and preview again.")
        links = manifest.specification.canonical_links or {}
        if "architecture" in links:
            targets.pop("architecture.md", None)
        if "backlog" in links:
            targets.pop("request.md", None)
        for link in links.values():
            targets.pop(link.casefold(), None)
    if provider == "none":
        local = LocalInspection(fd)
        if any(local.exists(PurePosixPath(path)) for path in _NATIVE_MANIFESTS):
            raise BootstrapError("Resolve the existing provider before previewing documents.")
        if names & _PROVIDER_TREES:
            discovery = discover_project(root)
            if discovery.root_providers or not discovery.provider_inventory_complete:
                raise BootstrapError("Review provider ownership before previewing documents.")
        owned: set[str] = set()
        for parts in (("docs",), ("docs", "project")):
            try:
                with _directory(fd, parts) as directory:
                    owned.update(_names(directory, set()))
            except FileNotFoundError:
                break
            except OSError as exc:
                raise BootstrapError("Check the docs directory or omit the draft.") from exc
        if "architecture.md" in owned:
            targets.pop("architecture.md", None)
        if (names | owned) & {"tasks.md", "backlog.md", "todo.md"}:
            targets.pop("request.md", None)
    return targets


def _stamp(fd: int, name: str) -> tuple[int, int, int] | None:
    # Preserve user documents without reading or echoing any of their contents.
    try:
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise BootstrapError(f"Resolve the unsafe path {name} or omit the draft and preview again.")
    return info.st_dev, info.st_ino, info.st_ctime_ns


def documents(
    root: Path, provider: str, draft: Draft | None, approval: str | None = None
) -> dict[str, object]:
    """Bind the preview to the resolved provider, directory, draft and existing file versions."""
    if provider not in {"none", "spec-kit", "native", "openspec", "cc-sdd"}:
        raise BootstrapError("Select the project provider before previewing documents.")
    root = _root_path(root)
    if draft is not None:
        draft = Draft.model_validate(draft)
    rendered = _render(draft, provider) if draft else {}
    created: list[str] = []
    with _discovery_root(root) as fd:
        fcntl.flock(fd, fcntl.LOCK_EX)
        targets = _targets(root, fd, provider, rendered)
        versions = {name: _stamp(fd, name) for name in targets}
        if None in versions.values():
            _require_managed_owner(fd)
        files = [
            {
                "path": name,
                "content": content if versions[name] is None else None,
                "operation": "create" if versions[name] is None else "preserve",
            }
            for name, content in targets.items()
        ]
        snapshot = [
            str(root),
            _identity(fd),
            provider,
            draft.model_dump() if draft else None,
            files,
            versions,
        ]
        digest = hashlib.sha256(_json_bytes(snapshot)).hexdigest()
        if approval is not None:
            if not approval.isascii() or not hmac.compare_digest(digest, approval):
                raise BootstrapError("Document approval is stale. Review a new preview.")
            for name, content in targets.items():
                if versions[name] is not None:
                    continue
                try:
                    _require_managed_owner(fd)
                    with _discovery_root(root) as current:
                        if (
                            _identity(current) != _identity(fd)
                            or _targets(root, fd, provider, rendered) != targets
                            or any(_stamp(fd, key) != ver for key, ver in versions.items())
                        ):
                            raise BootstrapError("Document targets changed.")
                    if not _publish_registration(fd, content.encode(), name=name):
                        raise BootstrapError("A document appeared during publication.")
                    created.append(name)
                    actual, versions[name] = _read_managed_file(fd, name, private=True)
                    if actual != content.encode():
                        raise BootstrapError("Document changed during publication.")
                except (OSError, ValueError) as exc:
                    raise BootstrapError(
                        f"Check {name}. Created {', '.join(created) or 'no confirmed files'}. "
                        "Review the directory and preview again."
                    ) from exc
    return {"digest": digest, "files": files, "changed": bool(created)}
