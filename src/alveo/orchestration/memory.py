"""A bounded, on-demand projection of explicit owner records. Never reads chat history."""

import re
from pathlib import Path, PurePosixPath
from typing import TypedDict

from alveo.bootstrap.discovery import _directory
from alveo.context.feature import _digest
from alveo.knowledge.access import KnowledgeAccess, index_terms
from alveo.knowledge.provenance import ArtifactReader, ScopedRef
from alveo.knowledge.queries import (
    _REQUIREMENT,
    CanonicalSnapshot,
    View,
    _observe,
    open_owner_context,
)
from alveo.providers.specs.speckit import _parsed_tasks, _task_line_offsets

_RECORD = re.compile(
    r"^ {0,3}[-*][ \t]+(Decision|Constraint|Evidence|Correction) "
    r"\[([a-z][a-z0-9-]{0,63})\]:[ \t]*(.*)$"
)
_KINDS = {
    "adr": {"decision", "constraint", "correction"},
    "architecture": {"decision", "constraint", "correction"},
    "constitution": {"constraint"},
    "brief": {"constraint"},
    "plan": {"decision", "constraint", "correction"},
    "spec": {"constraint", "requirement"},
    "backlog": {"constraint", "requirement"},
    "evidence": {"correction", "evidence"},
}


class Citation(TypedDict):
    path: str
    line: int
    sha256: str


class Fact(TypedDict):
    kind: str
    value: str
    sources: list[Citation]


class Memory(TypedDict):
    revision: str
    state: str
    conflicts: list[str]
    conflict_sources: dict[str, list[Citation]]
    facts: dict[str, Fact]
    accepted: bool
    next_action: str


def _snapshot(access: KnowledgeAccess, feature: str | None) -> CanonicalSnapshot:
    # Do not request PROVENANCE. It enumerates and opens every supplemental document,
    # including files outside the explicit memory inputs.
    if not access.internal:
        raise ValueError("An internal project reader is required.")
    access.assert_current()
    snapshot = open_owner_context(access.root, feature, view=View.ARCHITECTURE).snapshot
    access.assert_current()
    if (
        snapshot is None
        or snapshot.scope != access.scope
        or snapshot.provider not in {"none", "spec-kit"}
    ):
        raise ValueError("Use a registered Spec Kit or ordinary Markdown project.")
    return snapshot


def _sources(access: KnowledgeAccess, snapshot: CanonicalSnapshot) -> tuple[ScopedRef, ...]:
    refs = [
        ref
        for ref in access.refs(snapshot)
        if (ref.artifact.kind in _KINDS or ref.artifact.kind == "tasks")
        and not (snapshot.provider == "spec-kit" and ref.artifact.kind == "backlog")
    ]
    if snapshot.provider == "none":
        # Ordinary projects can use the default start documents without a manifest.
        kinds = {item.kind for item in snapshot.supplemental}
        with _directory(None, access.root.parts[1:]) as fd:
            for name, kind, view in (
                ("architecture.md", "architecture", View.ARCHITECTURE),
                ("request.md", "backlog", View.BACKLOG),
                ("brief.md", "brief", View.REQUIREMENTS),
            ):
                if kind not in kinds and view not in snapshot.authoritative_views:
                    artifact = _observe(fd, PurePosixPath(name), kind)
                    if artifact is not None:
                        refs.append(ScopedRef(access.scope, "internal", artifact))
    elif snapshot.feature and View.EVIDENCE not in snapshot.authoritative_views:
        with _directory(None, access.root.parts[1:]) as fd:
            for name in ("tests.md", "review.md"):
                path = PurePosixPath(snapshot.feature) / "evidence" / name
                artifact = _observe(fd, path, "evidence")
                if artifact is not None:
                    refs.append(ScopedRef(access.scope, "internal", artifact))
    return tuple(dict.fromkeys(refs))


def _read_sources(
    access: KnowledgeAccess, refs: tuple[ScopedRef, ...]
) -> tuple[dict[ScopedRef, str], bool]:
    docs = {}
    incomplete = False
    if len(refs) > 48:
        return {}, True
    for ref in refs:
        data = access.reader.read_current(ref)
        if data is None or len(ref.artifact.path) > 240 or index_terms(data) is None:
            incomplete = True
            continue
        docs[ref] = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    return docs, incomplete


def _requirements(docs: dict[ScopedRef, str], task: str) -> set[str]:
    rows = [
        row
        for ref, text in docs.items()
        if ref.artifact.kind == "tasks"
        for row in _parsed_tasks(text)
        if row.id == task
    ]
    if len(rows) != 1:
        raise ValueError("Select exactly one canonical task.")
    return set(re.findall(r"\bFR-[0-9]{3}-[0-9]{3}\b", rows[0].summary))


def project_memory(
    root: Path,
    feature: str | None = None,
    *,
    task: str | None = None,
    reader: ArtifactReader | None = None,
) -> Memory:
    """Read current records only. The revision is scoped to the project, feature and task."""
    access = KnowledgeAccess(root, reader)
    snapshot = _snapshot(access, feature)
    refs = _sources(access, snapshot)
    docs, incomplete = _read_sources(access, refs)
    if snapshot.provider == "spec-kit" and not {"spec", "plan", "tasks"}.issubset(
        ref.artifact.kind for ref, text in docs.items() if text.strip()
    ):
        incomplete = True
    required = _requirements(docs, task) if task is not None else None
    facts: dict[str, Fact] = {}
    conflicts: dict[str, list[Citation]] = {}
    records = 0
    for ref, text in docs.items():
        artifact = ref.artifact
        if artifact.kind == "tasks":
            continue
        for offset, line in _task_line_offsets(text):
            if match := _REQUIREMENT.fullmatch(line):
                key, value = match.groups()
                if required is not None and key not in required:
                    continue
                kind = "requirement"
            elif match := _RECORD.fullmatch(line):
                kind, key, value = match.groups()
                kind = kind.lower()
            else:
                continue
            if kind not in _KINDS[artifact.kind]:
                continue
            value = value.strip()
            if not 1 <= len(value) <= 384 or not value.isprintable():
                incomplete = True
                continue
            records += 1
            if records > 64:
                incomplete = True
                facts.clear()
                conflicts.clear()
                break
            source = Citation(
                path=artifact.path, line=1 + text.count("\n", 0, offset), sha256=artifact.sha256
            )
            if key in conflicts:
                conflicts[key].append(source)
                continue
            fact = facts.setdefault(key, Fact(kind=kind, value=value, sources=[]))
            fact["sources"].append(source)
            if fact["kind"] != kind or fact["value"] != value:
                conflicts[key] = facts.pop(key)["sources"]
        if records > 64:
            break
    if required is not None and (not required or not required.issubset(facts)):
        incomplete = True
    if (
        _snapshot(access, feature) != snapshot
        or _sources(access, snapshot) != refs
        or any(access.reader.status(ref) != "current" for ref in docs)
    ):
        raise ValueError("Memory source or access changed.")
    if conflicts:
        state, action = "conflict", "Reconcile the cited sources before relying on these records."
    elif incomplete:
        state, action = "incomplete", "Check task links, source access and record limits."
    elif not facts:
        state, action = "unknown", "No explicit records found. Check the project documents."
    else:
        state, action = "current", "Check the cited records against the task before use."
    revision = _digest(
        [
            access.scope.project_id,
            access.registration_sha256,
            snapshot.feature,
            task,
            [r.artifact.to_dict() for r in docs],
            state,
        ]
    )
    return Memory(
        revision=revision,
        state=state,
        conflicts=sorted(conflicts),
        conflict_sources=conflicts,
        facts=facts,
        accepted=False,
        next_action=action,
    )
