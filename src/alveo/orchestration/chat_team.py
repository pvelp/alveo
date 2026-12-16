"""Private, additive Codex roster binding for a pre-existing, untemplated project."""

import hashlib
import json
from pathlib import Path
from typing import Any

from alveo.bootstrap._workspace_store import _store_dir
from alveo.bootstrap.project import (
    _json_bytes,
    _publish_registration,
    _read_managed_file,
    registered_manifest,
    registration_status,
)
from alveo.bootstrap.team import SOFTWARE_STARTER, preview_packaged_team
from alveo.bootstrap.workspace import _ancestor_ids
from alveo.config import BootstrapManifest
from alveo.storage import owner_storage_location


def with_starter(manifest: BootstrapManifest) -> BootstrapManifest:
    if (
        manifest.team.template
        or manifest.team.mode == "solo"
        or manifest.project.kind != "software"
    ):
        raise ValueError("Only a non-solo project without a template can add chat roles.")
    team = manifest.team.model_copy(update={"template": SOFTWARE_STARTER})
    return manifest.model_copy(update={"team": team})


def _digest(obj: object) -> str:
    return hashlib.sha256(_json_bytes(obj)).hexdigest()


def fingerprint(root: Path, store: Path) -> str | None:
    """Anchor a chat-only role choice in each event's journal binding."""
    with _store_dir(store, owner_storage_location(store)) as fd:
        return fingerprint_at(root, fd)


def fingerprint_at(root: Path, fd: int) -> str | None:
    """Read the binding under the caller's existing private store lock."""
    data, _ = _read_managed_file(fd, ".chat-team-" + _digest(str(root)), private=True)
    return hashlib.sha256(data).hexdigest() if data is not None else None


def binding(
    root: Path, store: Path, roles: list[str] | None, approval: str | None = None
) -> dict[str, Any]:
    info = registration_status(root)
    manifest, provider, registration = registered_manifest(root)
    preview = preview_packaged_team(with_starter(manifest))
    if (
        provider not in ("spec-kit", "none")
        or preview is None
        or info.get("registration_sha256") != registration
    ):
        raise ValueError("Check the original project registration.")
    team = preview["members"]
    assert isinstance(team, list)
    eligible = {row["role"]["id"] for row in team if row["duty"] != "lead"}
    folder = Path(str(info["root"]))
    location = owner_storage_location(store)
    if folder.is_relative_to(location[0]) or (folder.stat().st_dev, folder.stat().st_ino) in (
        _ancestor_ids(location[0]) | {location[1]}
    ):
        raise ValueError("Choose a private store outside the checkout.")
    filename = ".chat-team-" + _digest(str(folder))
    with _store_dir(store, location) as fd:
        data, _ = _read_managed_file(fd, filename, private=True)
        if roles is None:
            if data is None:
                raise ValueError("Preview the project team with alveo start.")
            record = json.loads(data)
            if not isinstance(record, dict) or not isinstance(record.get("roles"), list):
                raise ValueError("Check the private team binding.")
            roles = record["roles"]
        if (
            not roles
            or not all(isinstance(role, str) for role in roles)
            or len(set(roles)) != len(roles)
            or not set(roles) <= eligible
            or len(roles) + 1 > (manifest.team.max_total_agents or len(team))
        ):
            raise ValueError("Select distinct eligible employees within the project limits.")
        payload = {
            "purpose": "codex-chat-only",
            "root": str(folder),
            "registration": registration,
            "instance": info["registration_instance"],
            "store": str(location[0]),
            "identity": location[1],
            "team": _digest(preview),
            "roles": roles,
        }
        raw = _json_bytes({**payload, "payload_sha256": _digest(payload)})
        if data is not None and data != raw:
            raise ValueError("The reviewed Codex team binding changed. Preserve the journal.")
        plan = {**payload, "operation": "create" if data is None else "reuse"}
        digest = _digest(plan)
        if approval is not None:
            if approval != digest or registration_status(root) != info:
                raise ValueError("Preview the Codex team binding again.")
            if data is None:
                _publish_registration(fd, raw, name=filename)
        return {**plan, "digest": digest}
