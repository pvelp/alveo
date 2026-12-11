"""Read canonical project references and public release facts with explicit scope."""

import hashlib
import os
import re
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from itertools import islice
from pathlib import Path, PurePosixPath

from alveo.bootstrap.discovery import _directory, _read, _safe_relative
from alveo.context.project import project_references
from alveo.providers.specs._inspection import CanonicalArtifactRef
from alveo.providers.specs.speckit import (
    ArtifactRef,
    _parsed_tasks,
    _task_lines,
)
from alveo.storage import ProjectScope

from .claims import ReleaseReceipt, released_facts
from .journal import registered_owner_scope
from .provenance import ArtifactReader, ProvenanceError, ScopedRef

_MAX_ARTIFACT_BYTES = 1024 * 1024
_MAX_DIRECTORY_ENTRIES = 128
_DOCUMENT_SUFFIXES = {".md", ".json", ".yaml", ".yml", ".txt"}
_REQUIREMENT = re.compile(
    r"^ {0,3}[-*][ \t]+(?:\*\*)?(FR-[0-9]{3}-[0-9]{3})(?:\*\*)?(?=[ \t]|$)[ \t]*(.*)$"
)


class View(StrEnum):
    CONTEXT = "context"
    REQUIREMENTS = "requirements"
    FEATURE = "feature"
    BACKLOG = "backlog"
    ARCHITECTURE = "architecture"
    CONTRACTS = "contracts"
    RELEASED = "released"
    EVIDENCE = "evidence"
    PROVENANCE = "provenance"


_KINDS = {
    View.FEATURE: {
        "spec",
        "plan",
        "tasks",
        "proposal",
        "design",
        "delta-spec",
        "requirements",
        "brief",
        "research",
        "feature-metadata",
        "change-metadata",
    },
    View.ARCHITECTURE: {"plan", "architecture", "adr", "design", "steering"},
    View.CONTRACTS: {"contract"},
    View.EVIDENCE: {"evidence"},
}
_LINK_KINDS = {
    "constitution": "constitution",
    "overview": "overview",
    "architecture": "architecture",
    "adrs": "adr",
    "backlog": "backlog",
    "release_records": "release-record",
    "evidence": "evidence",
    "instructions": "instructions",
}
_LINK_VIEWS = {
    View.ARCHITECTURE: "architecture",
    View.BACKLOG: "backlog",
    View.EVIDENCE: "evidence",
}


@dataclass(frozen=True, slots=True)
class SourceRecord:
    id: str
    ref: ScopedRef
    view: View
    status: str
    provider_version: str | None
    summary: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            **self.ref.to_dict(),
            "id": self.id,
            "version": self.ref.artifact.sha256,
            "provider_version": self.provider_version,
            "view": self.view.value,
            "status": self.status,
            "summary": self.summary,
        }


@dataclass(frozen=True, slots=True)
class CanonicalSnapshot:
    scope: ProjectScope
    provider: str
    feature: str | None
    version: str | None
    artifacts: tuple[ArtifactRef, ...]
    supplemental: tuple[ArtifactRef, ...] = ()
    authoritative_views: frozenset[View] = frozenset()


@dataclass(frozen=True, slots=True)
class CanonicalContextReader:
    """Apply a live access policy to an already selected canonical provider snapshot."""

    reader: ArtifactReader
    snapshot: CanonicalSnapshot | None
    release: ReleaseReceipt | None = None
    provider: str | None = None

    def query(self, view: View, *, match: str | None = None, limit: int = 50) -> dict[str, object]:
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ProvenanceError("Knowledge queries require a limit between 1 and 100.")
        if match is not None and (len(match) > 160 or not match.strip()):
            raise ProvenanceError("Supply a nonblank search term of up to 160 characters.")
        term = match.casefold() if match is not None else None
        visible_snapshot = (
            self.snapshot
            if self.reader.audience == "internal"
            and self.snapshot is not None
            and self.snapshot.scope == self.reader.scope
            else None
        )
        if view == View.RELEASED:
            items = [
                {**fact.sources[0].to_dict(), **fact.to_dict()}
                for fact in released_facts(self.reader, self.release)
                if term is None or term in f"{fact.id} {fact.statement}".casefold()
            ]
        elif visible_snapshot is None:
            items = []
        else:
            content_term = (
                term
                if view == View.REQUIREMENTS and visible_snapshot.provider != "spec-kit"
                else None
            )
            items = [
                row.to_dict()
                for row in self._records(visible_snapshot, view, content_term)
                if term is None
                or content_term is not None
                or term in f"{row.id} {row.ref.artifact.path} {row.summary or ''}".casefold()
            ]
        provider = visible_snapshot.provider if visible_snapshot is not None else self.provider
        return {
            "schema_version": 1,
            "view": view.value,
            "provider": provider,
            "sdd": provider != "none" if provider is not None else None,
            "feature": visible_snapshot.feature if visible_snapshot is not None else None,
            "status": "found" if items else "unknown",
            "scope": {
                "tenant_id": self.reader.scope.tenant_id,
                "project_id": self.reader.scope.project_id,
            },
            "items": items[:limit],
            "truncated": len(items) > limit,
        }

    def _records(
        self, context: CanonicalSnapshot, view: View, content_term: str | None
    ) -> tuple[SourceRecord, ...]:
        source = context.artifacts
        if view in context.authoritative_views:
            owner_kind = _LINK_VIEWS[view]
            source = tuple(ref for ref in context.supplemental if ref.kind == owner_kind)
        else:
            source = (*source, *context.supplemental)
        selected = _KINDS.get(view)
        rows: list[SourceRecord] = []
        seen: set[tuple[str, str, str]] = set()
        for artifact in source:
            identity = (artifact.kind, artifact.path, artifact.sha256)
            if identity in seen:
                continue
            seen.add(identity)
            if selected is not None and artifact.kind not in selected:
                continue
            if view == View.REQUIREMENTS and artifact.kind not in {
                "spec",
                "delta-spec",
                "requirements",
            }:
                continue
            if view == View.BACKLOG and artifact.kind not in {"tasks", "backlog"}:
                continue
            if (
                view == View.FEATURE
                and context.provider != "spec-kit"
                and (
                    not isinstance(artifact, CanonicalArtifactRef)
                    or artifact.authority not in {"change", "historical"}
                )
            ):
                continue
            ref = ScopedRef(self.reader.scope, "internal", artifact)
            data = self.reader.read_current(ref)
            if data is None:
                continue
            if content_term is not None and content_term not in artifact.path.casefold():
                try:
                    if content_term not in data.decode("utf-8-sig").casefold():
                        continue
                except UnicodeDecodeError:
                    continue
            if context.provider == "spec-kit" and view in (View.REQUIREMENTS, View.BACKLOG):
                try:
                    text = data.decode("utf-8-sig")
                except UnicodeDecodeError:
                    raise ProvenanceError("Canonical knowledge records require UTF-8.") from None
                if view == View.REQUIREMENTS:
                    rows.extend(_requirements(text, ref, context.version))
                else:
                    backlog = _backlog(text, ref, context.version)
                    rows.extend(backlog)
                    if not backlog and artifact.kind == "backlog":
                        rows.append(
                            SourceRecord(artifact.path, ref, view, "current", context.version)
                        )
            else:
                reference_only = view in (View.REQUIREMENTS, View.BACKLOG) or (
                    context.provider != "spec-kit" and artifact.kind == "tasks"
                )
                status = "reference-only" if reference_only else "current"
                rows.append(SourceRecord(artifact.path, ref, view, status, context.version))
        return tuple(row for row in rows if self.reader.allows(row.ref))


def _requirements(text: str, ref: ScopedRef, version: str | None) -> tuple[SourceRecord, ...]:
    matches = [
        match.groups()
        for line in _task_lines(text)
        if (match := _REQUIREMENT.fullmatch(line)) is not None
    ]
    if any(count != 1 for count in Counter(item[0] for item in matches).values()):
        raise ProvenanceError("Canonical requirement identifiers must be unambiguous.")
    return tuple(
        SourceRecord(id_, ref, View.REQUIREMENTS, "specified", version, summary.strip())
        for id_, summary in matches
        if summary.strip()
    )


def _backlog(text: str, ref: ScopedRef, version: str | None) -> tuple[SourceRecord, ...]:
    rows: list[SourceRecord] = []
    for task in _parsed_tasks(text):
        if len(rows) == 4096 or not task.summary:
            raise ProvenanceError("Canonical tasks need visible summaries within the query limit.")
        rows.append(
            SourceRecord(
                task.id,
                ref,
                View.BACKLOG,
                "completed" if task.completed else "planned",
                version,
                task.summary,
            )
        )
    return tuple(rows)


def _observe(root_fd: int, path: PurePosixPath, kind: str) -> ArtifactRef | None:
    try:
        relative = _safe_relative(path.as_posix())
        data = _read(root_fd, relative, _MAX_ARTIFACT_BYTES)
    except (OSError, ValueError):
        return None
    return ArtifactRef(kind, relative.as_posix(), hashlib.sha256(data).hexdigest())


def _supplemental(
    root: Path, feature_path: str, view: View, excluded: frozenset[View]
) -> tuple[ArtifactRef, ...]:
    refs: list[ArtifactRef] = []
    with _directory(None, root.parts[1:]) as root_fd:
        feature = _safe_relative(feature_path)
        for directory, kind in (("contracts", "contract"), ("evidence", "evidence")):
            if kind == "evidence" and View.EVIDENCE in excluded:
                continue
            if view != View.PROVENANCE and kind not in _KINDS.get(view, set()):
                continue
            folder = feature / directory
            try:
                with _directory(root_fd, folder.parts) as fd, os.scandir(fd) as entries:
                    names = tuple(
                        entry.name for entry in islice(entries, _MAX_DIRECTORY_ENTRIES + 1)
                    )
            except OSError:
                continue
            if len(names) > _MAX_DIRECTORY_ENTRIES:
                raise ProvenanceError("A canonical knowledge directory exceeds the query limit.")
            for name in sorted(names):
                path = folder / name
                if not name.startswith(".") and path.suffix in _DOCUMENT_SUFFIXES:
                    ref = _observe(root_fd, path, kind)
                    if ref is not None:
                        refs.append(ref)
    return tuple(refs)


def _project_links(
    project: dict[str, object],
) -> tuple[tuple[ArtifactRef, ...], frozenset[View]]:
    links = project.get("links")
    if not isinstance(links, dict):
        raise ProvenanceError("Canonical project references are unavailable.")
    references = []
    authoritative: set[View] = set()
    for role, kind in _LINK_KINDS.items():
        item = links.get(role)
        if not isinstance(item, dict):
            continue
        current = item.get("state") == "current"
        for view, view_kind in _LINK_VIEWS.items():
            if kind == view_kind and (current or item.get("source") in {"manifest", "provider"}):
                authoritative.add(view)
        if current:
            path, digest = item.get("path"), item.get("sha256")
            if not isinstance(path, str) or not isinstance(digest, str):
                raise ProvenanceError("A canonical project reference is malformed.")
            references.append(CanonicalArtifactRef(kind, path, digest, "project"))
    return tuple(references), frozenset(authoritative)


def _provider_artifacts(context: dict[str, object]) -> tuple[ArtifactRef, ...]:
    artifacts = context.get("artifacts")
    if not isinstance(artifacts, list):
        raise ProvenanceError("Canonical provider artifact references are unavailable.")
    result: list[ArtifactRef] = []
    for entry in artifacts:
        if not isinstance(entry, dict):
            raise ProvenanceError("A canonical provider artifact is malformed.")
        kind, path, digest = entry.get("kind"), entry.get("path"), entry.get("sha256")
        if not isinstance(kind, str) or not isinstance(path, str) or not isinstance(digest, str):
            raise ProvenanceError("A canonical provider artifact is malformed.")
        match entry.get("authority"):
            case "current" | "change" | "historical" | "project" | "tooling" as authority:
                result.append(CanonicalArtifactRef(kind, path, digest, authority))
            case None:
                result.append(ArtifactRef(kind, path, digest))
            case _:
                raise ProvenanceError("A canonical provider artifact has unsupported authority.")
    return tuple(result)


def open_owner_context(
    root: Path, feature: str | None = None, *, view: View = View.CONTEXT
) -> CanonicalContextReader:
    """Select the registered owner's resolved provider sources without opening a journal."""
    resolved, scope, registration = registered_owner_scope(root)
    reader = ArtifactReader(resolved, scope, "internal", authorize=lambda _: True)
    provider = registration.get("provider")
    if not isinstance(provider, str):
        raise ProvenanceError("The registered project lacks a canonical provider binding.")
    if view == View.RELEASED:
        return CanonicalContextReader(reader, None, provider=provider)
    project = project_references(resolved, feature)
    if (
        project.get("registration_sha256") != registration["registration_sha256"]
        or project.get("provider") != provider
    ):
        raise ProvenanceError("The project registration changed during knowledge resolution.")
    context = project.get("provider_context")
    if context is not None and (
        not isinstance(context, dict) or context.get("provider") != provider
    ):
        raise ProvenanceError("The resolved provider context is malformed.")
    selected, version = project.get("feature"), context.get("version") if context else None
    if (selected is not None and not isinstance(selected, str)) or (
        version is not None and not isinstance(version, str)
    ):
        raise ProvenanceError("The resolved provider context is malformed.")
    artifacts = _provider_artifacts(context) if context is not None else ()
    links, authoritative = _project_links(project)
    supplemental = (
        _supplemental(resolved, selected, view, authoritative)
        if provider == "spec-kit"
        and selected is not None
        and view in (View.CONTRACTS, View.EVIDENCE, View.PROVENANCE)
        else ()
    )
    return CanonicalContextReader(
        reader,
        CanonicalSnapshot(
            scope, provider, selected, version, artifacts, (*links, *supplemental), authoritative
        ),
    )
