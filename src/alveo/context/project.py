"""Resolve one project-level reference per role through the approved manifest."""

import hashlib
import stat
from pathlib import Path, PurePosixPath
from typing import Final, cast

from alveo.bootstrap.discovery import (
    _SPEC_FEATURE,
    DEFAULT_NATIVE_MANIFEST,
    _directory,
    _root_path,
)
from alveo.bootstrap.project import BootstrapError, registered_manifest, registration_status
from alveo.config.models import (
    NATIVE_PROJECT_LINKS,
    SPEC_KIT_CONSTITUTION,
    CanonicalLinkKind,
)
from alveo.domain.canonical import (
    BacklogOwnership,
    CanonicalManifest,
    CanonicalScope,
    ProviderCapabilities,
    ProviderId,
)
from alveo.domain.roles import ProjectScope
from alveo.providers.specs import AlternateProviderContext, read_alternate_context
from alveo.providers.specs._inspection import LocalInspection, local_path
from alveo.providers.specs.speckit import SpecKitContext, read_speckit_context

_DEFAULT_LINKS: Final[dict[CanonicalLinkKind, str]] = {
    "constitution": "docs/project/constitution.md",
    "overview": "docs/project/index.md",
    "architecture": "docs/project/architecture.md",
    "adrs": "docs/project/adr.md",
    "backlog": "docs/project/backlog.md",
    "release_records": "docs/project/release-records.md",
    "evidence": "docs/project/evidence.md",
    "instructions": "AGENTS.md",
}
_PROVIDER_MARKERS = {
    "spec-kit": SPEC_KIT_CONSTITUTION,
    "openspec": "openspec",
    "cc-sdd": ".kiro",
    "native": DEFAULT_NATIVE_MANIFEST,
}


def _features(
    local: LocalInspection, provider: str, context: SpecKitContext | AlternateProviderContext | None
) -> list[str]:
    if isinstance(context, AlternateProviderContext):
        return sorted({item.path for item in context.catalog})
    if provider != "spec-kit":
        return []
    specs = PurePosixPath("specs")
    paths = {context.feature} if context and context.feature else set()
    for name, mode in local.entries(specs):
        feature = specs / name
        if (
            _SPEC_FEATURE.match(name)
            and stat.S_ISDIR(mode)
            and local.data(feature / "spec.md") is not None
        ):
            paths.add(feature.as_posix())
    return sorted(paths)


def _capabilities(
    provider: ProviderId, context: SpecKitContext | AlternateProviderContext | None
) -> ProviderCapabilities:
    if isinstance(context, AlternateProviderContext):
        return ProviderCapabilities(
            provider=provider,
            provider_root=context.provider_root,
            version=context.version,
            version_source=context.version_source,
            sdd=context.capabilities.sdd,
            operations=context.capabilities.operations,
            execution=context.capabilities.execution,
        )
    return ProviderCapabilities(
        provider=provider,
        provider_root=".specify" if isinstance(context, SpecKitContext) else None,
        version=context.version if context else None,
        version_source=context.version_source if context else None,
        sdd=provider != "none",
        operations=("project-context", "list-features", "read-feature") if context else (),
        execution="unverified" if provider == "spec-kit" else "unsupported",
    )


def project_references(root: Path, feature: str | None = None) -> dict[str, object]:
    """Return authoritative local paths and current digests without copying authored material."""
    root = _root_path(root)
    manifest, provider, registration = registered_manifest(root)
    configured = manifest.specification.canonical_links or {}
    links: dict[str, object] = {}
    backlog_path = None
    with _directory(None, root.parts[1:]) as fd:
        local = LocalInspection(fd)
        context: SpecKitContext | AlternateProviderContext | None = None
        marker = _PROVIDER_MARKERS.get(provider)
        if feature is not None or marker is None or local.exists(local_path(marker, "provider")):
            if provider == "spec-kit":
                context = read_speckit_context(root, feature)
            else:
                context = read_alternate_context(root, provider, feature)
        features = _features(local, provider, context)
        provider_refs = (
            {artifact.kind: artifact for artifact in context.artifacts} if context else {}
        )
        for kind, fallback in _DEFAULT_LINKS.items():
            if provider == "native" and kind in NATIVE_PROJECT_LINKS:
                artifact = provider_refs.get(kind)
                links[kind] = {"state": "unresolved", "source": "provider"}
                if artifact is not None:
                    links[kind] = {**artifact.to_dict(), "state": "current", "source": "provider"}
                    if kind == "backlog":
                        backlog_path = artifact.path
                continue
            if kind == "constitution" and provider == "spec-kit":
                artifact = provider_refs.get(kind)
                links[kind] = {
                    "path": SPEC_KIT_CONSTITUTION,
                    "source": "provider",
                    "state": "current" if artifact is not None else "missing",
                    "sha256": artifact.sha256 if artifact is not None else None,
                }
                continue
            requested = configured.get(kind)
            path = requested or fallback
            data = local.data(local_path(path, "project link"))
            if kind == "backlog":
                backlog_path = path
            links[kind] = {
                "path": path,
                "source": "manifest" if requested is not None else "fallback",
                "state": "current" if data is not None else "missing",
                "sha256": hashlib.sha256(data).hexdigest() if data is not None else None,
            }
    if registration_status(root).get("registration_sha256") != registration:
        raise BootstrapError("Project registration changed during reference resolution.")
    scope = CanonicalScope(
        project=ProjectScope(tenant="local", project=manifest.project.id), root=str(root)
    )
    contract = CanonicalManifest(
        scope=scope,
        provider=_capabilities(cast(ProviderId, provider), context),
        artifacts=context.artifacts if context else (),
        backlog=BacklogOwnership.markdown(scope, backlog_path) if backlog_path else None,
    )
    return {
        "schema_version": 1,
        "project": manifest.project.id,
        "provider": provider,
        "registration_sha256": registration,
        "feature": context.feature if context else None,
        "features": features,
        "links": links,
        "provider_context": context.to_dict() if context else None,
        "canonical_contract": contract.model_dump(mode="json"),
    }
