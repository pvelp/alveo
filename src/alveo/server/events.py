"""Signed pagination and event cursors for the local sidecar."""

import base64
import binascii
import hashlib
import hmac
import json
from collections.abc import Callable
from time import time

from alveo.server.auth import ServiceError
from alveo.storage import StoredEvent


def _scope_digest(scope: tuple[str, ...]) -> str:
    return hashlib.sha256(json.dumps(scope, ensure_ascii=True).encode()).hexdigest()


class Cursors:
    def __init__(self, key: bytes, *, clock: Callable[[], float] = time, ttl: int = 300) -> None:
        self._key = key
        self._clock = clock
        self._ttl = ttl

    def create(self, scope: tuple[str, ...], position: int, revision: str) -> str:
        payload = json.dumps(
            [_scope_digest(scope), position, revision, int(self._clock()) + self._ttl],
            ensure_ascii=True,
            separators=(",", ":"),
        ).encode()
        signed = payload + hmac.digest(self._key, payload, "sha256")
        return base64.urlsafe_b64encode(signed).rstrip(b"=").decode("ascii")

    def read(self, token: str, scope: tuple[str, ...], revision: str) -> int:
        try:
            if not token.isascii() or not 1 <= len(token) <= 1024:
                raise ValueError
            data = base64.b64decode(token + "=" * (-len(token) % 4), b"-_", validate=True)
            payload, signature = data[:-32], data[-32:]
            if not hmac.compare_digest(signature, hmac.digest(self._key, payload, "sha256")):
                raise ValueError
            saved_scope, position, saved_revision, expires = json.loads(payload)
            if (
                not isinstance(saved_scope, str)
                or not hmac.compare_digest(saved_scope, _scope_digest(scope))
                or type(position) is not int
                or not 0 <= position < 2**63
                or type(expires) is not int
            ):
                raise ValueError
        except (ValueError, TypeError, binascii.Error, RecursionError):
            raise ServiceError(400, "Invalid cursor.") from None
        if expires <= self._clock():
            raise ServiceError(410, "Cursor expired. Start a fresh observation.")
        if saved_revision != revision:
            raise ServiceError(409, "The canonical source changed. Start a fresh observation.")
        return position


def sse_run_batch(
    events: tuple[StoredEvent, ...], cursors: Cursors, scope: tuple[str, ...], run_id: str
) -> str:
    frames = []
    for event in events:
        if event.kind not in {
            "run.planned",
            "run.cancelled",
            "run.review-requested",
            "run.review-decided",
        }:
            continue
        cursor = cursors.create(scope, event.sequence, run_id)
        payload = json.dumps(
            {
                "schema_version": 1,
                "run_id": run_id,
                "sequence": event.sequence,
                "kind": event.kind,
                "created_at": event.created_at,
            },
            separators=(",", ":"),
            ensure_ascii=True,
        )
        frames.append(f"id: {cursor}\nevent: {event.kind}\ndata: {payload}\n\n")
    return "".join(frames) or ": caught up\n\n"
