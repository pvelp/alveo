"""Pin one explicitly selected canonical task to its checkout and provider setup."""

import hashlib
import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Literal

from alveo.bootstrap.discovery import _directory, _head_revision, _read, _root_path
from alveo.providers.specs.speckit import SpecKitTaskSnapshot, read_speckit_task_snapshot
from alveo.storage import JsonValue

type RevisionState = Literal["git", "unborn", "unversioned"]
_GIT = PurePosixPath(".git")
_METADATA = (
    PurePosixPath(".specify/integration.json"),
    PurePosixPath(".specify/init-options.json"),
)


def _digest(value: object) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True, slots=True)
class _Checkout:
    identity: tuple[int, int]
    revision_state: RevisionState
    base_revision: str | None
    metadata_sha256: str


def _observe_checkout(fd: int, *, include_provider_metadata: bool = True) -> _Checkout:
    location = os.fstat(fd)
    try:
        marker = os.stat(_GIT, dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        state: RevisionState = "unversioned"
        revision = None
    else:
        if not stat.S_ISDIR(marker.st_mode):
            raise ValueError("Git metadata outside the selected checkout requires qualification.")
        try:
            revision = _head_revision(fd, _GIT)
        except (OSError, ValueError):
            raise ValueError("Cannot verify the selected checkout's Git revision.") from None
        state = "git" if revision is not None else "unborn"
    metadata = []
    for path in _METADATA if include_provider_metadata else ():
        try:
            raw = _read(fd, path, 65_536)
        except FileNotFoundError:
            continue
        metadata.append((path.as_posix(), hashlib.sha256(raw).hexdigest()))
    return _Checkout((location.st_dev, location.st_ino), state, revision, _digest(metadata))


@dataclass(frozen=True, slots=True)
class FeatureBinding:
    cwd: Path
    checkout: _Checkout
    feature: str
    provider_version: str | None
    integration: str | None
    canonical_sha256: str

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "schema_version": 1,
            "cwd": str(self.cwd),
            "checkout_id": _digest([str(self.cwd), self.checkout.identity]),
            "revision_state": self.checkout.revision_state,
            "base_revision": self.checkout.base_revision,
            "feature": self.feature,
            "provider": "spec-kit",
            "provider_version": self.provider_version,
            "integration": self.integration,
            "provider_metadata_sha256": self.checkout.metadata_sha256,
            "canonical_sha256": self.canonical_sha256,
        }


def bind_speckit_task(
    root: Path, feature: str, task_id: str
) -> tuple[FeatureBinding, SpecKitTaskSnapshot]:
    root = _root_path(root)
    with _directory(None, root.parts[1:]) as fd:
        checkout = _observe_checkout(fd)
        snapshot = read_speckit_task_snapshot(
            root, feature, task_id, expected_root=checkout.identity
        )
        if _observe_checkout(fd) != checkout:
            raise ValueError(
                "Checkout revision or provider metadata changed during task inspection."
            )
    with _directory(None, root.parts[1:]) as fd:
        info = os.fstat(fd)
        if (info.st_dev, info.st_ino) != checkout.identity:
            raise ValueError("The selected checkout changed during task inspection.")
    context = snapshot.context
    if context.feature is None:
        raise ValueError("Select an explicit feature for a scoped run.")
    return FeatureBinding(
        root,
        checkout,
        context.feature,
        context.version,
        context.integration,
        _digest([item.to_dict() for item in context.artifacts]),
    ), snapshot
