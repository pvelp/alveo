"""Credential mediation and screened owner-private file preparation."""

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import Never
from unicodedata import normalize
from urllib.parse import unquote

from markdown_it.common.utils import unescapeAll

from alveo.config.models import CredentialRef
from alveo.learning.sanitize import credential_shaped_text
from alveo.security.network import CurrentAccess, Disclosure, read_authorized, require_access
from alveo.storage import StorageError, owner_storage_location

# Include qualified environment variables and native-store handles, even without values.
_CREDENTIAL_REFERENCE = re.compile(
    r"""(?ix)
    (?:\b|_)(?:password|passwd|passphrase|(?:client[-_ ]?)?secret(?:[-_ ]?key)?|
        (?:(?:auth|api|session|access|refresh|id)[-_ ]?)?token|
        api[-_ ]?key|private[-_ ]?key|
        credentials?|keychain|keyring|vault|authorization)(?:[-_ ]?ref)?
        ["'`]?[ \t]*[:=]
    | \bstore["']?\s*[:=]\s*["']?(?:native|keychain|vault)\b
    | \benv:[\w-]
    | \b(?:credential|secret)[-_]ref\b
    | (?:\$\{?|%|\b[A-Z0-9_]+_)(?:PASSWORD|TOKEN|SECRET|API_KEY|PRIVATE_KEY)\b
    | (?:^|[\s/`(])(?:\.env|\.netrc|\.ssh|id_rsa)\b
    """
)
_PATH = re.compile(
    r"""(?ix)
    (?<![\w.-])(?:~[\w.-]*|[a-z]:|\$(?:HOME|USERPROFILE))?/(?![\s/]|$)
    | (?<![\w.-])\.\.(?=/|\s|$|[`'")\]?#>])
    | //(?=\S)
    """
)
# Check literal destinations as well as reference definitions. Some renderers
# leave unsafe schemes as plain text, while another client may turn them into links.
_ACTIVE_CONTENT = re.compile(
    r"""(?ix)
    !\[ | <(?:[!?]|/?[a-z][a-z0-9-]*(?:\s|/?>|:))
    | (?:\]\(|\]:)\s*<?[a-z][a-z0-9+.\t\r\n-]*:
    | \b(?:https?|ftp|file|mailto|javascript|vbscript|data|blob):(?=\S)
    | \bwww\. | \bbase64,
    | (?<![\w.+-])[\w.+-]+@[\w.-]+\.[a-z]{2,}\b
    """
)


def _unsafe(text: str) -> bool:
    return (
        any(not char.isprintable() and char not in "\r\n\t" for char in text)
        or credential_shaped_text(text)
        or bool(_CREDENTIAL_REFERENCE.search(text))
        or bool(_PATH.search(text.replace("\\", "/")))
        or bool(_ACTIVE_CONTENT.search(text))
    )


def validate_task_text(text: str) -> None:
    """Reject risky text without echoing it. Success grants no access or export rights."""
    message = "Task text is unsuitable for private file preparation."
    if not isinstance(text, str) or not text.strip():
        raise ValueError(message)
    literal = normalize("NFKC", text)
    if _unsafe(literal):
        raise ValueError(message)
    decoded = normalize("NFKC", unquote(unescapeAll(literal)))
    if decoded != literal and (_unsafe(decoded) or re.search(r"%[0-9a-fA-F]{2}", decoded)):
        raise ValueError(message)


@dataclass(frozen=True, slots=True)
class ExportDocument:
    """One exact document selected by the coordinator from reviewed source metadata."""

    item: Disclosure
    kind: str
    sha256: str


@dataclass(frozen=True, slots=True)
class ExportPreview:
    digest: str
    audience: str
    provider_exposure: bool
    byte_count: int


_EXPORT_DENIED = "The selected source or private destination requires review."


class PrivateExport:
    """Prepare a single screened document. This port cannot open a client or transfer it.

    Trusted callers select the source, current policy reader and isolated private outbox.
    The read port resolves one object ID in that assignment and enforces a bounded read.
    """

    def __init__(
        self,
        source: ExportDocument,
        current: CurrentAccess,
        read: Callable[[str], bytes],
        outbox: Path,
    ):
        self._source, self._current, self._read, self._outbox = source, current, read, outbox
        self._published = False

    def _render(self) -> tuple[ExportPreview, bytes]:
        source = self._source
        item = source.item
        resource = item.scope.resource
        if source.kind != "task-markdown" or item.scope.action.operation != "export":
            raise PermissionError(_EXPORT_DENIED)
        try:
            raw = read_authorized(item, self._current, lambda: self._read(resource.object_id))
            if len(raw) > 256 * 1024 or hashlib.sha256(raw).hexdigest() != source.sha256:
                raise ValueError
            validate_task_text(raw.decode("utf-8"))
            path, identity = owner_storage_location(self._outbox)
            if any(path.iterdir()):
                raise ValueError
            data = json.dumps(
                ["private-export-v1", asdict(source), str(path), identity], sort_keys=True
            )
            preview = ExportPreview(
                hashlib.sha256(data.encode()).hexdigest(),
                resource.audience,
                not resource.audience.startswith("local:"),
                len(raw),
            )
            require_access(item, self._current)
            return preview, raw
        except (OSError, ValueError, StorageError):
            pass
        raise PermissionError(_EXPORT_DENIED)

    def preview(self) -> ExportPreview:
        return self._render()[0]

    def publish(self, reviewed: str) -> None:
        from alveo.providers.runtimes._packet_store import publish_packet

        location = owner_storage_location(self._outbox)
        preview, data = self._render()
        if preview.digest != reviewed:
            raise PermissionError(_EXPORT_DENIED)

        def recheck() -> None:
            require_access(self._source.item, self._current)

        try:
            self._published = publish_packet(
                self._outbox,
                self._source.sha256,
                data,
                expected_location=location,
                verify_current=recheck,
                exclusive=True,
            )
            return
        except (OSError, StorageError):
            pass
        raise PermissionError(_EXPORT_DENIED)

    def telemetry(self, *, opt_in: bool = False) -> dict[str, int]:
        return {"published": int(self._published)} if opt_in is True else {}


class CredentialHandle:
    """An opaque, process-local key. The referenced store owns all credential bytes."""

    __slots__ = ()

    def __reduce__(self) -> Never:
        raise TypeError("Credential handles cannot be serialized.")


_CREDENTIAL_DENIED = "The scoped credential is unavailable. Check the current local binding."


class CredentialBroker:
    """Use only the coordinator's current local binding, never an imported reference.

    The native store performs the fixed operation for this recipient. It must not
    delegate raw credentials to worker code. No value or diagnostic is forwarded.
    """

    def __init__(
        self,
        current: CurrentAccess,
        binding: Callable[[Disclosure], CredentialRef | None],
        apply_local: Callable[[CredentialRef, Disclosure], None],
    ):
        self._current, self._binding, self._apply = current, binding, apply_local
        self._lock = Lock()
        self._pending: dict[CredentialHandle, tuple[Disclosure, CredentialRef, float]] = {}

    def _local(self, item: Disclosure) -> CredentialRef:
        if item.scope.action.operation != "credential":
            raise PermissionError(_CREDENTIAL_DENIED)
        require_access(item, self._current)
        try:
            ref = self._binding(item)
            if isinstance(ref, CredentialRef):
                return ref
        except Exception:
            pass
        raise PermissionError(_CREDENTIAL_DENIED)

    def resolve(self, item: Disclosure) -> CredentialHandle:
        ref = self._local(item)
        handle = CredentialHandle()
        with self._lock:
            now = monotonic()
            self._pending = {k: v for k, v in self._pending.items() if v[2] > now}
            if len(self._pending) >= 128:
                raise PermissionError(_CREDENTIAL_DENIED)
            self._pending[handle] = (item, ref, now + 60)
        return handle

    def consume(self, handle: CredentialHandle) -> None:
        with self._lock:
            pending = self._pending.pop(handle, None)
        if pending is None:
            raise PermissionError(_CREDENTIAL_DENIED)
        item, ref, expiry = pending
        if monotonic() >= expiry or self._local(item) != ref:
            raise PermissionError(_CREDENTIAL_DENIED)
        require_access(item, self._current)
        if monotonic() >= expiry:
            raise PermissionError(_CREDENTIAL_DENIED)
        try:
            self._apply(ref, item)
            return
        except Exception:
            pass
        raise PermissionError(_CREDENTIAL_DENIED)
