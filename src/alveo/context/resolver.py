"""Resolve a pinned local task for an exact, currently authorized Workspace assignment."""

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter_ns
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, field_validator, model_validator

from alveo.bootstrap.discovery import _safe_relative
from alveo.bootstrap.workspace import (
    _Binding,
    _employee_role,
    _packaged_roles,
    _selected,
    show_workspace,
)
from alveo.bootstrap.workspace_list import list_workspaces
from alveo.config.models import ConfigModel, LocalRoot, RuntimeId, StableId
from alveo.domain.canonical import ArtifactRef
from alveo.domain.roles import SchemaV1
from alveo.domain.runtime import SessionRef
from alveo.knowledge.access import _SENSITIVE_PATH, index_terms
from alveo.knowledge.claims import ReleaseReceipt, released_facts
from alveo.knowledge.provenance import ArtifactReader, ScopedRef
from alveo.storage import ProjectScope

type Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
type FactStatus = Literal["unknown", "planned", "implemented", "verified", "released"]
type Preset = Literal[
    "marketing-research",
    "copywriting",
    "pm-status",
    "feature-development",
    "security-review",
    "technical-writing",
]
PRESETS: dict[str, tuple[str, ...]] = {
    "marketing-research": ("audience", "constraints", "research"),
    "copywriting": ("brand", "positioning", "claims", "channel"),
    "pm-status": ("roadmap", "tasks", "blockers", "decisions"),
    "feature-development": ("constitution", "spec", "plan", "tasks", "code"),
    "security-review": ("scope", "architecture", "diff"),
    "technical-writing": ("behavior", "interfaces", "docs"),
}
ESTIMATOR = "utf8-bytes-div-four-ceil-v1"
_CORE = ("policy", "role", "brief", "task")
_MAX_BYTES = 4 * 1024 * 1024
_FUNCTION_WORDS = frozenset(
    """the for from with into through across between about within over under
    before after this that these those which who where when while how what
    are was were been has have had can will would should could its our your
    their they you also all any each
    для что это как при про между после перед когда над под или этот эта
    эти где было есть быть чтобы все всех его она они наш ваш""".split()
)


def estimate(text: str) -> int:
    return (len(text.encode("utf-8")) + 3) // 4


def _digest(obj: object) -> str:
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


class Source(ConfigModel):
    id: StableId
    root: StableId
    path: LocalRoot
    kind: StableId
    sha256: Digest
    version: Annotated[
        str, StringConstraints(min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9._+-]+$")
    ] = "1"
    classification: Literal["internal", "private"] = "internal"
    required: bool = False
    obligations: dict[StableId, StableId] = Field(default_factory=dict, max_length=32)

    @field_validator("path")
    @classmethod
    def validate_path(cls, value: str) -> str:
        path = _safe_relative(value)
        if (
            path.as_posix() != value
            or len(path.parts) > 32
            or len(value) > 1024
            or not value.isprintable()
            or _SENSITIVE_PATH.search(value)
            or (
                value != ".specify/memory/constitution.md"
                and any(part.startswith(".") for part in path.parts)
            )
            or path.suffix.casefold() in {".pem", ".key", ".db", ".sqlite", ".sqlite3", ".p12"}
            or value.casefold().endswith("-authority.json")
        ):
            raise ValueError("Select a safe explicit Workspace document.")
        return value

    @property
    def mandatory(self) -> bool:
        return self.required or self.kind in _CORE


class ContextRequest(ConfigModel):
    schema_version: SchemaV1 = 1
    workspace: StableId | None = None
    project: StableId | None = None
    employee: StableId | None = None
    runtime: RuntimeId | None = None
    task: StableId
    preset: Preset
    budget: Literal[4000, 8000, 20000] = 8000
    sources: Annotated[tuple[Source, ...], Field(max_length=128)]

    @model_validator(mode="after")
    def check_sources(self) -> Self:
        if len({s.id for s in self.sources}) != len(self.sources) or any(
            s.id == "role" or s.kind == "role" for s in self.sources
        ):
            raise ValueError("Select unique sources. The assignment supplies its own role.")
        return self


class ContextScope(ConfigModel):
    workspace: StableId
    project: StableId
    employee: StableId
    slot: StableId
    role_id: StableId
    runtime: RuntimeId
    task: StableId
    binding_sha256: Digest
    policy_revision: StableId
    audience: Literal["internal"] = "internal"


class Passage(ConfigModel):
    source_ids: tuple[StableId, ...]
    text: str
    start_line: int
    end_line: int


class ContextBundle(ConfigModel):
    schema_version: SchemaV1 = 1
    scope: ContextScope
    preset: Preset
    budget: int
    status: Literal["ready", "held"]
    reason: str | None = None
    sources: tuple[Source, ...]
    selected: tuple[Passage, ...]
    omitted: dict[str, str]
    facts: dict[str, FactStatus]
    duplicates: int
    estimated_tokens: int
    estimator: str = ESTIMATOR
    assembly_ns: int
    cache_hits: int = 0
    search: Literal["fts5", "text", "none"] = "none"
    digest: Digest


@dataclass(frozen=True)
class _Selection:
    scope: ContextScope
    binding: _Binding
    role: Source
    raw: bytes


def _select(store: Path, request: ContextRequest) -> _Selection:
    if request.workspace:
        names = [request.workspace]
    else:
        inventory = list_workspaces(store)
        if not inventory["complete"]:
            raise ValueError("Select an explicit Workspace when registration is ambiguous.")
        names = [row["workspace_id"] for row in inventory["workspaces"]]
    matches = []
    for name in names:
        _, current = _selected(store, name)
        for project_id, project in current.manifest.projects.items():
            if request.project is not None and request.project != project_id:
                continue
            for slot, assignment in project.assignments.items():
                if request.employee and assignment.employee != request.employee:
                    continue
                if request.runtime and assignment.runtime != request.runtime:
                    continue
                matches.append((current, project_id, slot, assignment))
                if len(matches) > 1:
                    raise ValueError(
                        "Multiple assignments match. Select a Workspace, project and employee."
                    )
    if not matches:
        raise ValueError("No current assignment matches this selection.")
    binding, project_id, slot, assignment = matches[0]
    manifest = binding.manifest
    profile = manifest.employees[assignment.employee]
    role = _employee_role(profile, _packaged_roles())
    raw = role.model_dump_json().encode()
    stamp = hashlib.sha256(binding.bytes()).hexdigest()
    if show_workspace(store, manifest.workspace_id)["digest"] != stamp:
        raise ValueError("Review the current Workspace binding.")
    scope = ContextScope(
        workspace=manifest.workspace_id,
        project=project_id,
        employee=assignment.employee,
        slot=slot,
        role_id=role.identity.id,
        runtime=assignment.runtime,
        task=request.task,
        binding_sha256=stamp,
        policy_revision=manifest.policy_revision,
    )
    origin = Source(
        id="role",
        kind="role",
        root=profile.professional.source if profile.professional else "packaged",
        path=f"employees/{assignment.employee}.json"
        if profile.professional
        else f"roles/{role.identity.id}.json",
        sha256=hashlib.sha256(raw).hexdigest(),
        version=profile.revision if profile.professional else role.identity.version,
    )
    return _Selection(scope, binding, origin, raw)


type Permission = Callable[[ContextScope, Source], bool]
type Classifier = Callable[
    [ContextScope, Source],
    Literal["planned", "implemented", "verified"] | tuple[ArtifactReader, ReleaseReceipt] | None,
]


def _status(scope: ContextScope, source: Source, text: str, classify: Classifier) -> FactStatus:
    """Only the trusted host can attest current internal evidence for an exact reference."""
    evidence = classify(scope, source)
    if isinstance(evidence, tuple):
        reader, receipt = evidence
        if receipt.scope == ProjectScope(tenant_id=scope.workspace, project_id=scope.project):
            for fact in released_facts(reader, receipt):
                if fact.id == source.id and fact.statement == text:
                    return "released"
    elif evidence in ("planned", "implemented", "verified"):
        return evidence
    return "unknown"


def _read(selection: _Selection, source: Source, authorize: Permission) -> tuple[bytes | None, str]:
    scope = selection.scope
    project = selection.binding.manifest.projects[scope.project]
    if (
        source.root not in (*project.repositories, *project.sources)
        or authorize(scope, source) is not True
    ):
        return None, "denied"
    bound = selection.binding.bindings[source.root]
    if bound.registration and bound.registration.project_id != scope.project:
        return None, "denied"
    identity = ProjectScope(tenant_id=scope.workspace, project_id=scope.project)
    ref = ScopedRef(identity, "internal", ArtifactRef(source.kind, source.path, source.sha256))
    reader = ArtifactReader(
        Path(bound.path),
        identity,
        "internal",
        authorize=lambda current: current == ref and authorize(scope, source) is True,
    )
    data = reader.read_current(ref)
    if data is None:
        return None, "unavailable"
    if index_terms(data) is None:
        return None, "unsupported"
    if not data.decode("utf-8-sig").strip():
        return None, "unavailable"
    return data, "current"


def _ordered(source: Source) -> tuple[int, str]:
    return (_CORE.index(source.kind) if source.kind in _CORE else len(_CORE), source.id)


def _words(text: str) -> frozenset[str]:
    return index_terms(text.encode()) or frozenset()


def _query(task: str) -> tuple[str, ...]:
    # Keep explicit literals, including short names and quoted language keywords.
    literals: set[str] = set()
    for match in re.finditer(r"""(?:["'`“«])([^"'\n`”»]{1,160})["'`”»]""", task):
        literals.update(_words(match[1]))
    words = {
        word
        for word in _words(task)
        if word in literals or (len(word) >= 3 and word not in _FUNCTION_WORDS)
    }
    return tuple(sorted(words, key=lambda w: (w not in literals, -len(w), w))[:12])


def _segments(text: str) -> tuple[tuple[int, int, int], ...]:
    """Retain inclusive source lines and the enclosing heading, never synthesized prose."""
    lines = text.splitlines(keepends=True)
    sections = []
    start = 0
    heading = 0
    size = 0
    for index, line in enumerate(lines, 1):
        header = re.match(r"^ {0,3}#{1,6}\s+(.+)", line)
        amount = len(line.encode())
        if start and (not line.strip() or header or amount + size > 4096):
            sections.append((start, index - 1, heading))
            if len(sections) >= 256:
                return tuple(sections)
            start = size = 0
        if not line.strip() or amount > 4096:
            continue
        if header:
            heading = index
        if not start:
            start = index
        size += amount
    if start:
        sections.append((start, len(lines), heading))
    return tuple(sections)


def _matches(
    terms: dict[str, frozenset[str]], wanted: tuple[str, ...], backend: str, stamp: str
) -> tuple[set[str], Literal["fts5", "text", "none"]]:
    from alveo.knowledge.index import KnowledgeIndex, _serialize
    from alveo.knowledge.provenance import ProvenanceError

    if not terms or not wanted:
        return set(), "none"
    if backend == "auto" and sum(map(len, terms.values())) <= 32768:
        try:
            data = _serialize(stamp, bytes.fromhex(stamp), tuple(sorted(terms.items())))
            return set(KnowledgeIndex._matches(data, stamp, wanted, tuple(terms))), "fts5"
        except ProvenanceError:
            pass
    return {key for key, words in terms.items() if words.issuperset(wanted)}, "text"


@dataclass(frozen=True)
class _Cached:
    terms: frozenset[str]
    sections: tuple[tuple[int, int, int], ...]


class ContextResolver:
    """Trusted local caller supplies live authorization. A request never grants itself access."""

    def __init__(
        self,
        store: Path,
        *,
        authorize: Permission,
        search: Literal["auto", "text"] = "auto",
        classify: Classifier | None = None,
    ) -> None:
        self.store = store
        self._authorize = authorize
        self._search = search
        self._classify = classify
        self._cache: dict[str, _Cached] = {}

    def fetch(self, request: ContextRequest, source_id: str) -> bytes:
        request = ContextRequest.model_validate_json(request.model_dump_json())
        selection = _select(self.store, request)
        if source_id == "role":
            return selection.raw
        source = next((s for s in request.sources if s.id == source_id), None)
        if source is not None:
            data, _ = _read(selection, source, self._authorize)
            if (
                data is not None
                and _select(self.store, request) == selection
                and self._authorize(selection.scope, source) is True
            ):
                return data
        raise ValueError("The exact authorized source is unavailable.")

    def resolve(self, request: ContextRequest) -> ContextBundle:
        started = perf_counter_ns()
        request = ContextRequest.model_validate_json(request.model_dump_json())
        selection = _select(self.store, request)
        scope = selection.scope
        sources: list[Source] = []
        skipped: dict[str, str] = {}
        facts: dict[str, FactStatus] = {s.id: "unknown" for s in request.sources}
        grouped: dict[str, list[Source]] = {}
        texts: dict[str, str] = {}
        passages: list[Passage] = []
        duplicates = hits = 0
        backend: Literal["fts5", "text", "none"] = "none"
        tokens = 0

        def recheck() -> None:
            if _select(self.store, request) != selection or any(
                s.id != "role" and self._authorize(scope, s) is not True for s in sources
            ):
                raise ValueError("The context assignment or access changed during resolution.")

        def finish(reason: str | None = None) -> ContextBundle:
            if self._classify and reason is None:
                for source in sources:
                    if source.id != "role":
                        facts[source.id] = _status(
                            scope, source, texts[source.sha256], self._classify
                        )
            recheck()
            ready = reason is None
            body = {
                "schema_version": 1,
                "scope": scope.model_dump(mode="json"),
                "preset": request.preset,
                "budget": request.budget,
                "estimator": ESTIMATOR,
                "sources": [s.model_dump(mode="json") for s in sources],
                "selected": [p.model_dump(mode="json") for p in passages] if ready else [],
                "omitted": skipped,
                "facts": facts,
                "reason": reason,
            }
            return ContextBundle(
                scope=scope,
                preset=request.preset,
                budget=request.budget,
                status="ready" if ready else "held",
                reason=reason,
                sources=tuple(sources),
                selected=tuple(passages) if ready else (),
                omitted=skipped,
                facts=facts,
                duplicates=duplicates,
                estimated_tokens=tokens if ready else 0,
                assembly_ns=perf_counter_ns() - started,
                cache_hits=hits,
                search=backend,
                digest=_digest(body),
            )

        kinds = [s.kind for s in request.sources]
        if kinds.count("task") != 1 or kinds.count("brief") != 1 or "policy" not in kinds:
            return finish("mandatory-inventory")
        obligations: dict[str, str] = {}
        size = 0
        for source in sorted((*request.sources, selection.role), key=_ordered):
            data: bytes | None
            if source.id == "role":
                data = selection.raw
            else:
                data, status = _read(selection, source, self._authorize)
                if data is None:
                    skipped[source.id] = status
                    if source.mandatory:
                        return finish("mandatory-source")
                    continue
            if any(
                obligations.setdefault(key, value) != value
                for key, value in source.obligations.items()
            ):
                return finish("conflicting-obligations")
            sources.append(source)
            if source.sha256 in grouped:
                duplicates += 1
                grouped[source.sha256].append(source)
                continue
            grouped[source.sha256] = [source]
            size += len(data)
            if size > _MAX_BYTES:
                return finish("source-limit")
            texts[source.sha256] = data.decode("utf-8-sig")
        optional = {}
        for digest, origins in grouped.items():
            text = texts[digest]
            ids = tuple(s.id for s in origins)
            if any(s.mandatory for s in origins):
                tokens += estimate(text)
                if tokens > request.budget:
                    return finish("mandatory-budget")
                passages.append(
                    Passage(
                        source_ids=ids, text=text, start_line=1, end_line=len(text.splitlines())
                    )
                )
            else:
                optional[digest] = origins
        task = next(s for s in sources if s.kind == "task")
        task_text = texts[task.sha256]
        query = _query(task_text)
        stamp = _digest(
            [
                scope.model_dump(mode="json"),
                request.schema_version,
                request.preset,
                request.budget,
                ESTIMATOR,
                task.sha256,
                selection.role.sha256,
                [
                    s.model_dump(mode="json", exclude={"sha256", "version"})
                    if not s.mandatory
                    else s.model_dump(mode="json")
                    for s in sources
                ],
            ]
        )
        recheck()
        derived = {}
        refreshed = {}
        for digest in optional:
            key = _digest([stamp, [s.model_dump(mode="json") for s in optional[digest]]])
            entry = self._cache.get(key)
            if entry is None:
                entry = _Cached(_words(texts[digest]), _segments(texts[digest]))
            else:
                hits += 1
            refreshed[key] = derived[digest] = entry
        matches, backend = _matches(
            {key: item.terms for key, item in derived.items()}, query, self._search, stamp
        )
        ranked = []
        for digest, origins in optional.items():
            ids = tuple(s.id for s in origins)
            preferred = any(s.kind in (*PRESETS[request.preset], "requirements") for s in origins)
            linked = any(
                f"]({s.path})" in task_text or f"[[{s.path}]]" in task_text for s in origins
            )
            lines = texts[digest].splitlines(keepends=True)
            for start, end, title in derived[digest].sections:
                heading = re.sub(r"^ {0,3}#{1,6}\s+", "", lines[title - 1]).strip() if title else ""
                fragment = "".join(lines[start - 1 : end])
                summary = (
                    start == title
                    or (title and not any(line.strip() for line in lines[title : start - 1]))
                ) and heading.casefold().strip() in {
                    "summary",
                    "overview",
                    "abstract",
                    "résumé",
                    "резюме",
                }
                words = len(_words(fragment).intersection(query))
                headings = len(_words(heading).intersection(query))
                if not (words or headings or (preferred or linked) and (summary or start == 1)):
                    continue
                score = (
                    words * 2
                    + headings * 3
                    + summary * 10
                    + linked * 3
                    + preferred * 3
                    + (digest in matches)
                )
                ranked.append((-score, ids, start, end, digest, fragment))
        chosen: dict[str, int] = {}
        for _, ids, start, end, digest, fragment in sorted(ranked):
            extra = estimate(fragment)
            if chosen.get(digest, 0) >= 3 or tokens + extra > request.budget:
                continue
            chosen[digest] = chosen.get(digest, 0) + 1
            passages.append(Passage(source_ids=ids, text=fragment, start_line=start, end_line=end))
            tokens += extra
        relevant = {row[4] for row in ranked}
        for digest, origins in optional.items():
            if digest not in chosen:
                for s in origins:
                    skipped[s.id] = "budget" if digest in relevant else "not-relevant"
        result = finish()
        self._cache = refreshed
        return result


class Delivery(ConfigModel):
    mode: Literal["full", "delta", "held"]
    digest: Digest
    base_sha256: Digest | None
    selected: tuple[Passage, ...]
    reason: str | None


@dataclass(frozen=True)
class _Base:
    digest: str
    core: str
    sources: frozenset[str]
    passages: frozenset[str]

    @classmethod
    def from_bundle(cls, bundle: ContextBundle) -> Self:
        def fingerprint(source: Source) -> str:
            return _digest([source.model_dump(mode="json"), bundle.facts.get(source.id)])

        return cls(
            digest=bundle.digest,
            core=_digest(
                [
                    bundle.schema_version,
                    bundle.scope.model_dump(mode="json"),
                    bundle.preset,
                    bundle.budget,
                    bundle.estimator,
                    [fingerprint(s) for s in bundle.sources if s.mandatory],
                ]
            ),
            sources=frozenset(map(fingerprint, bundle.sources)),
            passages=frozenset(_digest(p.model_dump(mode="json")) for p in bundle.selected),
        )


class SessionDelivery:
    """One local stream. The host must authenticate the session, grant and approved base."""

    def __init__(
        self,
        resolver: ContextResolver,
        *,
        confirm: Callable[[SessionRef, ContextScope], bool],
        tenant_id: str = "local",
    ) -> None:
        self._resolver = resolver
        self._confirm = confirm
        self._tenant = tenant_id
        self._base: _Base | None = None

    def _confirmed(self, session: SessionRef, scope: ContextScope, base: _Base) -> bool:
        runtime = session.scope
        if not (
            session.provider_id
            and session.provider == scope.runtime
            and runtime.tenant_id
            and runtime.tenant_id == self._tenant
            and runtime.project_id == scope.project
            and runtime.workspace_id == scope.workspace
            and runtime.worker_id == scope.employee
            and runtime.role_id == scope.role_id
            and runtime.grant_id
            and runtime.context_revision == base.digest
        ):
            return False
        try:
            return self._confirm(session, scope) is True
        except (ValueError, OSError):
            return False

    def prepare(self, request: ContextRequest, session: SessionRef | None = None) -> Delivery:
        previous, self._base = self._base, None
        bundle = self._resolver.resolve(request)
        if bundle.status == "held":
            return Delivery(
                mode="held",
                digest=bundle.digest,
                base_sha256=None,
                selected=(),
                reason=bundle.reason,
            )
        current = _Base.from_bundle(bundle)
        selected = bundle.selected
        base = None
        if (
            previous
            and session
            and current.core == previous.core
            and current.sources >= previous.sources
            and current.passages >= previous.passages
            and self._confirmed(session, bundle.scope, previous)
        ):
            if self._resolver.resolve(request).digest != bundle.digest:
                raise ValueError("Context changed while checking session continuity.")
            base = previous.digest
            selected = tuple(
                p for p in selected if _digest(p.model_dump(mode="json")) not in previous.passages
            )
        self._base = current
        return Delivery(
            mode="delta" if base else "full",
            digest=bundle.digest,
            base_sha256=base,
            selected=selected,
            reason=None,
        )
