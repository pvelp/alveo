"""Produce reviewable draft documents from authorized, digest-bound canonical claims."""

import hashlib
import json
import os
import re
import secrets
import stat
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from html import escape
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal, Self

import yaml
from pydantic import Field, StringConstraints, model_validator

from alveo.bootstrap.discovery import _directory, _safe_relative
from alveo.bootstrap.project import _lock_project, registered_manifest
from alveo.config.loader import decode_document
from alveo.config.models import ConfigModel, StableId
from alveo.domain.roles import SchemaV1
from alveo.storage import EventInput
from alveo.storage._atomic import rename_no_replace

from .access import KnowledgeAccess, index_terms
from .claims import ReleaseReceipt, released_facts
from .journal import ClaimInput, DraftInput, KnowledgeJournal, ReferenceInput, _digest
from .provenance import ArtifactReader, Audience, Claim, ProvenanceError, ScopedRef
from .queries import SourceRecord, View, open_owner_context

type Family = Literal[
    "guide",
    "readme",
    "faq",
    "release-notes",
    "diagram",
    "sales-answer",
    "support-answer",
    "changelog",
    "onboarding",
    "landing-page",
    "api-docs",
]
type Format = Literal["markdown", "html", "openapi"]
type Requirement = Annotated[str, StringConstraints(pattern=r"^FR-[0-9]{3}-[0-9]{3}$")]
type Relative = Annotated[str, StringConstraints(min_length=1, max_length=4096)]
_TRACK = "knowledge-generation-v1"
_INTENT = "knowledge.draft-generation-prepared"
_OWNER = "local-knowledge-owner"
_LIMIT = 1024 * 1024
_DIGEST = re.compile(r"[a-f0-9]{64}")
_HEADING: dict[Family, tuple[str, str]] = {
    "guide": ("User guide", "Before you start"),
    "readme": ("README", "Project requirements"),
    "faq": ("Frequently asked questions", "Questions and answers"),
    "release-notes": ("Release notes", "Release review"),
    "diagram": ("Architecture and requirements diagram", "Source relationships"),
    "sales-answer": ("Sales answer", "Response"),
    "support-answer": ("Support answer", "Response"),
    "changelog": ("Changelog", "Change review"),
    "onboarding": ("Onboarding", "First steps"),
    "landing-page": ("Product overview", "Capabilities"),
    "api-docs": ("API documentation", "Contract statements"),
}


class DraftRequest(ConfigModel):
    schema_version: SchemaV1
    id: StableId
    family: Family
    audience: Audience
    output: Relative
    feature: Relative | None = None
    format: Format | None = None
    requirements: Annotated[tuple[Requirement, ...], Field(max_length=32, strict=False)] = ()
    fact_ids: Annotated[tuple[StableId, ...], Field(max_length=32, strict=False)] = ()
    contract: ReferenceInput | None = None

    @property
    def output_format(self) -> Format:
        return self.format or ("html" if self.family == "landing-page" else "markdown")

    @model_validator(mode="after")
    def check_request(self) -> Self:
        if self.audience == "internal":
            selected = self.requirements
            if self.fact_ids:
                raise ValueError("An internal draft uses exact canonical requirement IDs.")
        else:
            selected = self.fact_ids
            if self.requirements or self.feature is not None:
                raise ValueError("A public draft uses only exact published fact IDs.")
        if not selected or len(set(selected)) != len(selected):
            raise ValueError("Choose one or more distinct sources by ID.")
        if self.output_format == "openapi" and (self.family != "api-docs" or self.contract is None):
            raise ValueError("An OpenAPI draft requires an exact API contract.")
        if self.contract is not None and (
            self.family != "api-docs" or self.contract.kind != "contract"
        ):
            raise ValueError("An API documentation draft requires a canonical contract reference.")
        if self.family == "diagram" and self.output_format != "markdown":
            raise ValueError("Diagram drafts use Mermaid in Markdown.")
        return self


@dataclass(frozen=True, slots=True)
class DraftPreview:
    state: Literal["preview", "blocked"]
    content: str | None
    provenance: DraftInput | None
    digest: str | None
    reason: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": 1,
            "state": self.state,
            "digest": self.digest,
            "content": self.content,
            "provenance": self.provenance.model_dump(mode="json") if self.provenance else None,
            **({"reason": self.reason} if self.reason is not None else {}),
        }


class _Intent(ConfigModel):
    digest: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
    path: Relative
    stage: Annotated[str, StringConstraints(pattern=r"^\.knowledge-draft-[a-f0-9]{32}$")]
    device: int
    inode: int


def _reference(ref: ScopedRef) -> ReferenceInput:
    artifact = ref.artifact
    return ReferenceInput(kind=artifact.kind, path=artifact.path, sha256=artifact.sha256)


def _claim_payload(claim: Claim) -> ClaimInput:
    return ClaimInput(
        id=claim.id,
        statement=claim.statement,
        requirements=claim.requirements,
        sources=tuple(_reference(ref) for ref in claim.sources),
        release_fact_id=claim.release_fact_id,
    )


def _relative(path: str) -> PurePosixPath:
    relative = _safe_relative(path)
    if (
        relative.as_posix() != path
        or not path.isprintable()
        or any(part.startswith(".") for part in relative.parts)
    ):
        raise ProvenanceError(
            "Use a visible project-relative path in the assigned draft directory."
        )
    return relative


def _markdown(text: str) -> str:
    return re.sub(r"([\\`*_{}\[\]#|])", r"\\\1", escape(" ".join(text.split()), quote=False))


def _render_text(request: DraftRequest, claims: tuple[Claim, ...]) -> str:
    title, heading = _HEADING[request.family]
    status = (
        "Draft · Verified release facts"
        if request.audience == "public"
        else "Draft · Specified requirements"
    )
    if request.output_format == "html":
        rows = []
        for claim in claims:
            ids = ", ".join(claim.requirements)
            sources = "; ".join(
                f"{ref.artifact.path} ({ref.artifact.sha256})" for ref in claim.sources
            )
            rows.append(
                f"<li><p>{escape(claim.statement)}</p>"
                f"<p>Sources · {escape(ids)} · <code>{escape(sources)}</code></p></li>"
            )
        return (
            '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>{title}</title>\n</head>\n<body>\n<main>\n<h1>{title}</h1>\n<p>{status}</p>\n"
            f"<h2>{heading}</h2>\n<ul>\n" + "\n".join(rows) + "\n</ul>\n</main>\n</body>\n</html>\n"
        )
    lines = [f"# {title}", "", status, "", f"## {heading}", ""]
    if request.family == "diagram":
        lines.extend(["```mermaid", "flowchart LR"])
        for i, claim in enumerate(claims, 1):
            labels = ", ".join(claim.requirements)
            for n, _ in enumerate(claim.sources, 1):
                lines.append(f'  R{i}["{labels}"] --> S{i}_{n}["Source {i}.{n}"]')
        lines.extend(["```", ""])
    for i, claim in enumerate(claims, 1):
        ids = ", ".join(claim.requirements)
        if request.family == "faq":
            lines.extend([f"### What is documented for {ids}?", ""])
        else:
            lines.extend([f"### {ids}", ""])
        lines.extend([_markdown(claim.statement), ""])
        for n, ref in enumerate(claim.sources, 1):
            label = f"Source {i}.{n}" if request.family == "diagram" else "Source"
            lines.append(f"- {label} · {_markdown(ref.artifact.path)} · `{ref.artifact.sha256}`")
        lines.append("")
    return "\n".join(lines)


def _validate_openapi_refs(value: object) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if key == "$ref" and (not isinstance(child, str) or not child.startswith("#/")):
                raise ProvenanceError("OpenAPI drafts require self-contained canonical contracts.")
            _validate_openapi_refs(child)
    elif isinstance(value, list):
        for item in value:
            _validate_openapi_refs(item)


def _render_openapi(
    raw: bytes, source: ReferenceInput, request: DraftRequest, claims: tuple[ClaimInput, ...]
) -> str:
    try:
        document = decode_document(raw, as_json=source.path.endswith(".json"))
        if not isinstance(document, dict):
            raise ValueError
        info = document.get("info")
        version = document.get("openapi")
        paths = document.get("paths")
        if (
            not isinstance(version, str)
            or not re.fullmatch(r"3\.[01]\.[0-9]+", version)
            or not isinstance(info, dict)
            or not all(
                isinstance(info.get(key), str) and info[key].strip() for key in ("title", "version")
            )
            or not isinstance(paths, dict)
            or any(not item.startswith("/") for item in paths)
            or {"x-alveo-draft", "x-agentfactory-draft"}.intersection(document)
        ):
            raise ValueError
        _validate_openapi_refs(document)
        document["x-alveo-draft"] = {
            "state": "draft",
            "audience": request.audience,
            "contract": source.model_dump(mode="json"),
            "claims": [claim.model_dump(mode="json") for claim in claims],
        }
        return (
            json.dumps(document, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False)
            + "\n"
        )
    except (ValueError, RecursionError, yaml.YAMLError):
        raise ProvenanceError(
            "The exact canonical contract is not a supported self-contained OpenAPI document."
        ) from None


class DraftGenerator:
    """Use explicit owner assignment and a live release resolver supplied by trusted callers."""

    def __init__(
        self,
        root: Path,
        assignment: str,
        *,
        reader: ArtifactReader | None = None,
        release: Callable[[], ReleaseReceipt | None] | None = None,
    ):
        self._access = KnowledgeAccess(root, reader)
        self.root, self.scope = self._access.root, self._access.scope
        self._reader = self._access.reader
        self._release = release
        self._assigned = _relative(assignment)
        if self._assigned.parts[0] in {
            "specs",
            "openspec",
        } or self._assigned.is_relative_to("docs/project"):
            raise ProvenanceError(
                "The assigned draft directory cannot be a canonical source directory."
            )
        with _directory(None, (*self.root.parts[1:], *self._assigned.parts)) as fd:
            info = os.fstat(fd)
            self._assignment_identity = (info.st_dev, info.st_ino)

    @contextmanager
    def _output_dir(self, path: PurePosixPath) -> Iterator[int]:
        with _directory(None, (*self.root.parts[1:], *self._assigned.parts)) as fd:
            info = os.fstat(fd)
            if (info.st_dev, info.st_ino) != self._assignment_identity:
                raise ProvenanceError("The assigned draft directory changed.")
            with _directory(fd, path.parent.relative_to(self._assigned).parts) as parent:
                yield parent

    def _destination(self, request: DraftRequest) -> PurePosixPath:
        path = _relative(request.output)
        if index_terms(path.as_posix().encode()) is None:
            raise ProvenanceError("The assigned draft path contains a sensitive value.")
        valid = {"markdown": {".md"}, "html": {".html"}, "openapi": {".json"}}
        if (
            not path.parent.is_relative_to(self._assigned)
            or path.suffix not in valid[request.output_format]
        ):
            raise ProvenanceError(
                "Choose a draft file in the assigned directory with a supported format."
            )
        if request.feature and path.is_relative_to(_safe_relative(request.feature)):
            raise ProvenanceError(
                "The assigned output overlaps the feature's canonical source directory."
            )
        manifest, _, _ = registered_manifest(self.root)
        if path.as_posix() in (manifest.specification.canonical_links or {}).values():
            raise ProvenanceError("A draft cannot use a registered canonical source path.")
        return path

    def _internal_claims(self, request: DraftRequest) -> tuple[Claim, ...]:
        if not self._access.internal:
            raise ProvenanceError("An internal audience is required for internal drafts.")
        context = open_owner_context(self.root, request.feature, view=View.REQUIREMENTS)
        snapshot = context.snapshot
        if snapshot is None or snapshot.scope != self.scope:
            raise ProvenanceError("The canonical requirement context is unavailable.")
        if snapshot.feature and _safe_relative(request.output).is_relative_to(snapshot.feature):
            raise ProvenanceError(
                "The assigned output overlaps the feature's canonical source directory."
            )
        context = replace(context, reader=self._reader)
        rows: dict[str, list[SourceRecord]] = {}
        for row in context._records(snapshot, View.REQUIREMENTS, None):
            if row.summary is not None:
                rows.setdefault(row.id, []).append(row)
        claims = []
        for id_ in sorted(request.requirements):
            matches = rows.get(id_, [])
            if len(matches) != 1 or not self._reader.allows(matches[0].ref):
                raise ProvenanceError(
                    "Each selected ID must resolve to one authorized canonical requirement."
                )
            row = matches[0]
            assert row.summary is not None
            if index_terms(row.summary.encode()) is None:
                raise ProvenanceError("The selected requirement contains sensitive draft material.")
            claims.append(Claim(id_.lower(), row.summary, (id_,), (row.ref,)))
        return tuple(claims)

    def _public_claims(self, request: DraftRequest) -> tuple[Claim, ...]:
        facts = {
            fact.id: fact
            for fact in released_facts(self._reader, self._release() if self._release else None)
        }
        if any(
            id_ not in facts or index_terms(facts[id_].statement.encode()) is None
            for id_ in request.fact_ids
        ):
            return ()
        return tuple(
            Claim(fact.id, fact.statement, fact.requirements, fact.sources, release_fact_id=fact.id)
            for fact in (facts[id_] for id_ in sorted(request.fact_ids))
        )

    def _contract(self, request: DraftRequest, claims: tuple[Claim, ...]) -> bytes | None:
        if request.contract is None:
            return None
        selected = request.contract.ref(self.scope, request.audience)
        if request.audience == "public":
            known = {ref for claim in claims for ref in claim.sources}
        else:
            context = open_owner_context(self.root, request.feature, view=View.CONTRACTS)
            snapshot = context.snapshot
            known = {
                ScopedRef(self.scope, "internal", artifact)
                for artifact in ((*snapshot.artifacts, *snapshot.supplemental) if snapshot else ())
                if artifact.kind == "contract"
            }
        raw = self._reader.read_current(selected) if selected in known else None
        if raw is None or index_terms(raw) is None:
            raise ProvenanceError(
                "Select one authorized exact canonical contract eligible for a draft."
            )
        return raw

    def preview(self, request: DraftRequest) -> DraftPreview:
        self._access.assert_current()
        path = self._destination(request)
        if request.audience == "public" and request.output_format == "openapi":
            return DraftPreview(
                "blocked",
                None,
                None,
                None,
                "A public OpenAPI draft requires whole-contract disclosure authority.",
            )
        with self._output_dir(path) as output_dir:
            info = os.fstat(output_dir)
            destination = (info.st_dev, info.st_ino)
        claims = (
            self._internal_claims(request)
            if request.audience == "internal"
            else self._public_claims(request)
        )
        if not claims:
            return DraftPreview(
                "blocked", None, None, None, "A current authorized release fact is unavailable."
            )
        paths = {ref.artifact.path for claim in claims for ref in claim.sources}
        if request.contract is not None:
            paths.add(request.contract.path)
        if any(index_terms(source.encode()) is None for source in paths):
            raise ProvenanceError("A source path contains a sensitive value.")
        inputs = tuple(_claim_payload(claim) for claim in claims)
        contract = self._contract(request, claims)
        if request.output_format == "openapi":
            assert request.contract is not None and contract is not None
            content = _render_openapi(contract, request.contract, request, inputs)
        else:
            content = _render_text(request, claims)
            if request.contract is not None:
                label = f"Canonical contract · {request.contract.path} · {request.contract.sha256}"
                if request.output_format == "html":
                    content = content.replace("</main>", f"<p>{escape(label)}</p>\n</main>")
                else:
                    content += "\n" + _markdown(label) + "\n"
        raw = content.encode()
        if len(raw) > _LIMIT:
            raise ProvenanceError("The generated draft exceeds the supported size.")
        provenance = DraftInput(
            schema_version=1,
            id=request.id,
            audience=request.audience,
            output=ReferenceInput(
                kind="derived", path=path.as_posix(), sha256=hashlib.sha256(raw).hexdigest()
            ),
            sources=(request.contract,) if request.contract else (),
            claims=inputs,
        )
        artifact = provenance.artifact(self.scope, "1970-01-01T00:00:00+00:00")
        if any(self._reader.status(ref) != "current" for ref in artifact.dependencies):
            raise ProvenanceError("The exact draft sources or authorization changed.")
        if request.audience == "public" and self._public_claims(request) != claims:
            return DraftPreview(
                "blocked", None, None, None, "A current authorized release fact is unavailable."
            )
        self._access.assert_current()
        digest = _digest(
            [
                self._access.instance,
                self._access.registration_sha256,
                self._assignment_identity,
                destination,
                request.model_dump(mode="json"),
                provenance.model_dump(mode="json"),
            ]
        )
        return DraftPreview("preview", content, provenance, digest)

    @staticmethod
    def _verify_file(fd: int, name: str, intent: _Intent, expected: str) -> None:
        child = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=fd)
        with os.fdopen(child, "rb") as stream:
            before = os.fstat(stream.fileno())
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != os.geteuid()
                or (before.st_dev, before.st_ino) != (intent.device, intent.inode)
                or before.st_nlink != 1
                or before.st_mode & 0o077
                or before.st_size > _LIMIT
            ):
                raise ProvenanceError("A conflicting owner file occupies the reviewed draft path.")
            data = stream.read(_LIMIT + 1)
            if (
                hashlib.sha256(data).hexdigest() != expected
                or os.fstat(stream.fileno()).st_ctime_ns != before.st_ctime_ns
            ):
                raise ProvenanceError("The prepared draft changed. Inspect the retained files.")

    def apply(
        self, request: DraftRequest, directory: Path, reviewed_digest: str
    ) -> dict[str, object]:
        plan = self.preview(request)
        if (
            not _DIGEST.fullmatch(reviewed_digest)
            or plan.digest != reviewed_digest
            or plan.provenance is None
            or plan.content is None
        ):
            raise ProvenanceError(
                "The exact reviewed draft, source authority or assignment changed."
            )
        path = self._destination(request)
        journal = KnowledgeJournal(self.root, directory, create=True)
        provenance = plan.provenance
        output_sha256 = provenance.output.sha256
        id_ = "knowledge-generation-" + _digest([self._access.instance, request.id])
        with _lock_project(self.root), self._output_dir(path) as fd:
            if self.preview(request) != plan:
                raise ProvenanceError("The exact reviewed draft or sources changed.")
            existing = journal._store.get_event(self.scope, id_)
            if existing is None:
                try:
                    os.stat(path.name, follow_symlinks=False, dir_fd=fd)
                except FileNotFoundError:
                    pass
                else:
                    raise ProvenanceError(
                        "A conflicting owner file occupies the reviewed draft path."
                    )
                if request.id in journal._snapshot().drafts:
                    raise ProvenanceError("This draft ID already has distinct recorded provenance.")
                stage = ".knowledge-draft-" + secrets.token_hex(16)
                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                with os.fdopen(os.open(stage, flags, 0o600, dir_fd=fd), "wb") as stream:
                    stream.write(plan.content.encode())
                    stream.flush()
                    os.fsync(stream.fileno())
                    info = os.fstat(stream.fileno())
                os.fsync(fd)
                intent = _Intent(
                    digest=reviewed_digest,
                    path=path.as_posix(),
                    stage=stage,
                    device=info.st_dev,
                    inode=info.st_ino,
                )
                journal._store.append(
                    self.scope,
                    EventInput(
                        event_id=id_,
                        actor_id=_OWNER,
                        kind=_INTENT,
                        correlation_id=_TRACK,
                        payload=intent.model_dump(mode="json"),
                    ),
                )
            else:
                intent = _Intent.model_validate_json(existing.payload_json)
                if (
                    existing.kind != _INTENT
                    or existing.actor_id != _OWNER
                    or existing.correlation_id != _TRACK
                    or existing.causation_id is not None
                    or intent.path != path.as_posix()
                    or intent.digest != reviewed_digest
                ):
                    raise ProvenanceError(
                        "The retained draft ID already belongs to a different reviewed output."
                    )
            try:
                self._verify_file(fd, path.name, intent, output_sha256)
            except FileNotFoundError:
                self._verify_file(fd, intent.stage, intent, output_sha256)
                if self.preview(request) != plan:
                    raise ProvenanceError("The staged draft inputs changed before application.")
                try:
                    rename_no_replace(fd, intent.stage, fd, path.name)
                except FileExistsError:
                    raise ProvenanceError(
                        "A conflicting owner file occupies the reviewed draft path."
                    ) from None
                os.fsync(fd)
                self._verify_file(fd, path.name, intent, output_sha256)
        if self.preview(request) != plan:
            raise ProvenanceError(
                "The staged draft requires reconciliation against current sources."
            )
        return {
            **journal.record(provenance),
            "output": provenance.output.model_dump(mode="json"),
            "digest": reviewed_digest,
        }
