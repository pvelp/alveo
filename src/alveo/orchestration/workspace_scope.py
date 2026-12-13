"""Reviewed file sets, revisions and resource conflicts within one project journal."""

import hashlib
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal, Self
from unicodedata import normalize

from pydantic import Field, model_validator

from alveo.bootstrap.discovery import _directory
from alveo.config.models import ConfigModel, LocalRoot, StableId
from alveo.context.feature import _observe_checkout
from alveo.learning.sanitize import credential_shaped_text
from alveo.orchestration.scoped_sdd import ImplementationScope
from alveo.providers.specs._inspection import LocalInspection, local_path

MAX_BYTES = 4 * 1024 * 1024
type Files = Annotated[tuple[LocalRoot, ...], Field(max_length=64)]


def _key(value: str) -> str:
    return normalize("NFC", value.casefold())


def _inside(path: str, parent: str) -> bool:
    return path == parent or path.startswith(parent + "/")


def _path(name: str) -> PurePosixPath:
    path = local_path(name, "workspace")
    if len(path.parts) > 16 or any(
        p.startswith(".")
        or p.endswith((" ", "."))
        or p.casefold()
        in {"credentials", "id_rsa", "id_ed25519", "specs", "openspec", "aidlc-docs"}
        or p.casefold().endswith(
            (".key", ".pem", ".p12", ".sqlite", ".sqlite3", ".db", "-authority.json")
        )
        for p in path.parts
    ):
        raise ValueError("Select visible project files outside private and provider paths.")
    return path


class RepositorySelection(ConfigModel):
    id: StableId
    root: LocalRoot
    reads: Files = ()
    writes: Files = ()

    def relative(self, name: str) -> str:
        return (PurePosixPath(self.root) / name).as_posix()

    @model_validator(mode="after")
    def check_paths(self) -> Self:
        if self.root != ".":
            _path(self.root)
        if not self.reads and not self.writes:
            raise ValueError("Select at least one file per repository.")
        paths: list[str] = []
        for name in (*self.reads, *self.writes):
            value = _key(_path(name).as_posix())
            if any(_inside(value, p) or _inside(p, value) for p in paths):
                raise ValueError("Workspace files must be distinct and nonoverlapping.")
            paths.append(value)
        return self


class WorkspaceSpec(ConfigModel):
    implementation: ImplementationScope | None = Field(default=None, exclude_if=lambda v: v is None)
    repositories: Annotated[tuple[RepositorySelection, ...], Field(min_length=1, max_length=8)]

    @model_validator(mode="after")
    def disjoint(self) -> Self:
        roots: list[str] = []
        if len({r.id for r in self.repositories}) != len(self.repositories):
            raise ValueError("Choose distinct repository IDs.")
        for repo in self.repositories:
            root = _key(repo.root)
            if (root == "." and len(self.repositories) > 1) or any(
                _inside(root, p) or _inside(p, root) for p in roots
            ):
                raise ValueError("Select disjoint repository roots.")
            roots.append(root)
        if sum(len(r.reads) + len(r.writes) for r in self.repositories) > 128:
            raise ValueError("A workspace can select at most 128 files.")
        return self

    def files(self) -> dict[str, bool]:
        return {
            _key(r.relative(name)): name in r.writes
            for r in self.repositories
            for name in (*r.reads, *r.writes)
        }


class RepositoryPin(ConfigModel):
    id: StableId
    identity: tuple[int, int]
    state: Literal["git", "unborn", "unversioned"]
    revision: str | None
    files: dict[str, str | None]


def digest(data: bytes | None) -> str | None:
    return hashlib.sha256(data).hexdigest() if data is not None else None


def screen(data: bytes) -> None:
    if b"\0" in data or credential_shaped_text(data.decode("utf-8")):
        raise ValueError("Workspace files must be UTF-8 text without credential markers.")


def observe(
    root: Path, selection: WorkspaceSpec, store: Path, protected: tuple[str, ...]
) -> tuple[tuple[RepositoryPin, ...], dict[tuple[str, str], bytes]]:
    """Read only explicitly named files. Never enumerate the project or load Git config."""
    pins: list[RepositoryPin] = []
    sources = {}
    remaining = MAX_BYTES
    blocked = tuple(_key(x) for x in protected)
    canonical_store = PurePosixPath(_key(store.as_posix()))
    canonical_root = PurePosixPath(_key(root.as_posix()))
    if canonical_store == canonical_root:
        raise ValueError("The project root cannot double as the private journal.")
    if canonical_store.is_relative_to(canonical_root):
        blocked += (canonical_store.relative_to(canonical_root).as_posix(),)
    with _directory(None, root.parts[1:]) as project:
        for repo in selection.repositories:
            files = {}
            with _directory(project, PurePosixPath(repo.root).parts) as fd:
                checkout = _observe_checkout(fd, include_provider_metadata=False)
                if repo.root != "." and checkout.revision_state == "unversioned":
                    raise ValueError("A nested repository must be a Git checkout.")
                if any(pin.identity == checkout.identity for pin in pins):
                    raise ValueError("Repository identities must be unique.")
                reader = LocalInspection(fd)
                for name in (*repo.reads, *repo.writes):
                    if any(_inside(_key(repo.relative(name)), p) for p in blocked):
                        raise ValueError("Workspace paths overlap protected project inputs.")
                    path = _path(name)
                    for parent in path.parents:
                        if parent.parts and reader.exists(parent / ".git"):
                            raise ValueError(
                                "Select nested Git checkouts as separate repositories."
                            )
                    data = reader.data(path, limit=min(1024 * 1024, remaining))
                    if data is None and name in repo.reads:
                        raise ValueError("A required workspace input is missing.")
                    if data is not None:
                        screen(data)
                        sources[repo.id, name] = data
                        remaining -= len(data)
                    files[name] = digest(data)
                if _observe_checkout(fd, include_provider_metadata=False) != checkout:
                    raise ValueError("The base checkout changed during selection.")
            pins.append(
                RepositoryPin(
                    id=repo.id,
                    identity=checkout.identity,
                    state=checkout.revision_state,
                    revision=checkout.base_revision,
                    files=files,
                )
            )
    return tuple(pins), sources
