"""Pin one local request file without projecting its prose into the run journal."""

import hashlib
import os
from pathlib import Path

from alveo.bootstrap.discovery import _directory, _read, _root_path
from alveo.context.feature import _digest, _observe_checkout
from alveo.domain.canonical import ArtifactRef
from alveo.learning.sanitize import credential_shaped_text
from alveo.providers.specs._inspection import local_path
from alveo.storage import JsonValue

_REQUEST_LIMIT = 64 * 1024
CHAT_REQUEST_LIMIT = 8000


def bind_local_request(root: Path, relative: str) -> tuple[ArtifactRef, dict[str, JsonValue]]:
    root = _root_path(root)
    path = local_path(relative, "request")
    if (
        path.suffix.lower() not in {".md", ".txt"}
        or any(part.startswith(".") for part in path.parts)
        or credential_shaped_text(relative)
    ):
        raise ValueError("Select a visible project-relative Markdown or text request file.")
    with _directory(None, root.parts[1:]) as fd:
        checkout = _observe_checkout(fd, include_provider_metadata=False)
        try:
            data = _read(fd, path, _REQUEST_LIMIT)
            body = data.decode("utf-8-sig")
        except (OSError, ValueError):
            raise ValueError("Unable to safely read the bounded UTF-8 request file.") from None
        if not body.strip() or any(
            not char.isprintable() and char not in "\r\n\t" for char in body
        ):
            raise ValueError("The request file must contain printable text.")
        if credential_shaped_text(body):
            raise ValueError("The request file contains credential-shaped text.")
        if _observe_checkout(fd, include_provider_metadata=False) != checkout:
            raise ValueError("The checkout changed during request inspection.")
    with _directory(None, root.parts[1:]) as fd:
        info = os.fstat(fd)
        if (info.st_dev, info.st_ino) != checkout.identity:
            raise ValueError("The selected checkout changed during request inspection.")
    return ArtifactRef("request", path.as_posix(), hashlib.sha256(data).hexdigest()), {
        "cwd": str(root),
        "checkout_id": _digest([str(root), checkout.identity]),
        "revision_state": checkout.revision_state,
        "base_revision": checkout.base_revision,
    }
