"""Exchange versioned project configuration through the regular setup coordinator."""

import hashlib
import hmac
import json
import os
import re
from dataclasses import replace
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BeforeValidator, StringConstraints

from alveo.bootstrap.project import (
    _DIRECTORY,
    _LEGACY_OWNER,
    BootstrapError,
    BootstrapPlan,
    LegacyRegistration,
    RestoreSource,
    _decode_registration,
    _identity,
    _json_bytes,
    _open_managed,
    _project_root,
    _read_managed_file,
    _read_registration,
    _registration_content,
    _require_managed_owner,
    _resolve_root,
    compile_plan,
    registered_manifest,
)
from alveo.config import BootstrapManifest
from alveo.config.loader import (
    _json_mapping,
    _read_manifest,
    _reject_json_constant,
    _validate_text,
)
from alveo.config.models import ConfigModel, _check_version

_ARCHIVE_NAME = re.compile(r"project\.detached-[0-9a-f]{64}\.json")
_SHA256 = re.compile(r"[0-9a-f]{64}")


class PortableBundle(ConfigModel):
    """A bounded configuration envelope with no runtime state or credential bindings."""

    schema_version: Annotated[Literal[1], BeforeValidator(_check_version)]
    manifest: BootstrapManifest
    manifest_sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


def _portable_configuration(manifest: BootstrapManifest, selected: str) -> BootstrapManifest:
    portable = manifest.model_dump(
        mode="json",
        exclude_none=True,
        exclude={
            "project": {"description"},
            "runtime": {"overrides": {"__all__": {"credential_ref"}}},
            "environments": {
                "__all__": {"runtime": {"overrides": {"__all__": {"credential_ref"}}}}
            },
        },
    )
    portable["specification"]["provider"] = selected
    return BootstrapManifest.model_validate(portable)


def _digest(manifest: BootstrapManifest) -> str:
    data = manifest.model_dump(mode="json", exclude_none=True)
    return hashlib.sha256(_json_bytes(data)).hexdigest()


def export_bundle(root: Path) -> PortableBundle:
    """Project portable configuration from the owner-approved registration."""
    manifest, provider, _ = registered_manifest(root)
    portable = _portable_configuration(manifest, provider)
    return PortableBundle(schema_version=1, manifest=portable, manifest_sha256=_digest(portable))


def load_bundle(path: Path) -> BootstrapManifest:
    """Validate the configuration envelope and its digest before compiling any writes."""
    try:
        raw = _read_manifest(path)
        data: object = json.loads(
            raw.decode("utf-8-sig"),
            object_pairs_hook=_json_mapping,
            parse_constant=_reject_json_constant,
        )
        _validate_text(data)
        bundle = PortableBundle.model_validate(data)
    except (OSError, ValueError, RecursionError):
        raise BootstrapError("Invalid, unreadable or unsupported project bundle.") from None
    if not hmac.compare_digest(_digest(bundle.manifest), bundle.manifest_sha256):
        raise BootstrapError("Project bundle failed its integrity check.")
    manifest = bundle.manifest
    provider = manifest.specification.provider
    if provider == "auto" or manifest != _portable_configuration(manifest, provider):
        raise BootstrapError("Project bundle contains non-portable configuration.")
    return manifest


def compile_legacy_migration(root: Path) -> BootstrapPlan:
    """Use a private legacy registration as a pinned source of portable settings."""
    root = _resolve_root(root)
    with _project_root(root) as root_fd:
        identity = _identity(root_fd)
        source, version = _read_registration(root_fd, legacy=True)
    if source is None or version is None:
        raise BootstrapError("No legacy registration was found in the project.")
    manifest, provider, observed = _decode_registration(source, owner=_LEGACY_OWNER)
    if source != _registration_content(manifest, provider, observed, owner=_LEGACY_OWNER):
        raise BootstrapError("The legacy registration was modified and was preserved.")
    if provider == "native":
        from alveo.providers.specs import read_alternate_context

        read_alternate_context(root, provider="native")
    plan = compile_plan(_portable_configuration(manifest, provider), root)
    if plan.root_identity != identity or plan.provider != provider:
        raise BootstrapError("Project root or provider changed during migration preview.")
    if provider == "native" and "manifest_sha256" not in json.loads(plan.provider_details):
        raise BootstrapError("The native manifest could not be pinned for the migration.")
    return replace(
        plan,
        legacy_source=LegacyRegistration(version, hashlib.sha256(source).hexdigest()),
    )


def compile_restore(
    root: Path, archive: str, expected_digest: str
) -> tuple[BootstrapPlan, dict[str, object]]:
    """Verify a detached registration and preview preserving its exact bytes."""
    if not _ARCHIVE_NAME.fullmatch(archive) or not _SHA256.fullmatch(expected_digest):
        raise BootstrapError("Supply the archive filename and SHA-256 from the detach report.")
    root = _resolve_root(root)
    with _project_root(root) as root_fd:
        root_identity = _identity(root_fd)
        directory = _open_managed(root_fd)
        if directory is None:
            raise BootstrapError("The detached registration archive is unavailable.")
        try:
            _require_managed_owner(directory)
            content, version = _read_managed_file(directory, archive, private=True)
        finally:
            os.close(directory)
    if (
        content is None
        or version is None
        or not hmac.compare_digest(hashlib.sha256(content).hexdigest(), expected_digest)
    ):
        raise BootstrapError("The detached registration failed its integrity check.")
    manifest, provider, _ = _decode_registration(content)
    plan = compile_plan(manifest, root)
    if (
        plan.root_identity != root_identity
        or plan.provider != provider
        or (not plan.needs_create and plan.content != content)
    ):
        raise BootstrapError("The archive conflicts with current project ownership or provider.")
    restored = replace(plan, content=content, restore_source=RestoreSource(archive, version))
    body = {
        "operation": "restore",
        "archive": f"{_DIRECTORY}/{archive}",
        "archive_sha256": expected_digest,
        "setup": restored.to_dict(),
    }
    return restored, {**body, "digest": hashlib.sha256(_json_bytes(body)).hexdigest()}
