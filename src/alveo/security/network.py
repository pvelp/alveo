"""Live disclosure and transport policy for trusted coordinator callers."""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from ipaddress import IPv6Address, ip_address
from typing import Literal

from alveo.security.policy import Disposition, PolicyContext, PolicyScope, evaluate

_HOST = re.compile(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::([1-9][0-9]{0,4}))?", re.I | re.ASCII)
_ID = re.compile(r"[a-z][a-z0-9-]{0,63}")
_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_HTTPS = re.compile(rf"https://((?:{_LABEL}\.)+[a-z]{{2,63}})(/(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_-]*)")
_READS = frozenset({"api", "stream", "reconnect", "search", "output"})
_DENIED = "Disclosure is outside the current authorized scope."


def loopback_status(hosts: Sequence[str], origins: Sequence[str]) -> Literal[200, 400, 403]:
    """Accept one loopback authority and at most one matching HTTP origin."""
    match = _HOST.fullmatch(hosts[0]) if len(hosts) == 1 else None
    if not match or (match[1] and int(match[1]) > 65535):
        return 400
    if origins and tuple(origins) != (f"http://{hosts[0]}",):
        return 403
    return 200


@dataclass(frozen=True, slots=True)
class Disclosure:
    scope: PolicyScope
    workspace: str
    task: str
    classification: str
    revision: str


@dataclass(frozen=True, slots=True)
class Access:
    """Trusted, live, authenticated token and resource binding for exactly one object.

    A lookup must return None on revocation or failed authentication. Its item comes from
    the current assignment and source inventory, independent of the requested item.
    """

    item: Disclosure
    policy: PolicyContext
    expires_at: datetime
    owner_classes: frozenset[str] = frozenset()
    employer_classes: frozenset[str] = frozenset()
    provider_approved: bool = False
    endpoints: tuple[str, ...] = ()
    addresses: frozenset[str] = frozenset()


type CurrentAccess = Callable[[], Access | None]


def _checked_call[T](operation: Callable[[], T]) -> T:
    """Keep adapter diagnostics and exception chains out of public errors."""
    try:
        return operation()
    except Exception:
        pass
    raise PermissionError(_DENIED)


def require_access(item: Disclosure, current: CurrentAccess) -> Access:
    """Intersect the active token, exact object, operator and employer rules."""
    active = _checked_call(current)
    scope = item.scope
    mode, _, account = scope.resource.audience.partition(":")
    if (
        active is None
        or active.item != item
        or active.policy.revision != item.revision
        or active.expires_at.utcoffset() is None
        or datetime.now(UTC) >= active.expires_at
        or scope.action.capability != "disclosure"
        or not all(_ID.fullmatch(value) for value in (item.workspace, item.task, account))
        or mode not in {"local", "work-desktop", "work-cloud"}
        or (mode != "local" and active.provider_approved is not True)
        or item.classification not in {"internal", "private"}
        or not isinstance(active.owner_classes, frozenset)
        or not isinstance(active.employer_classes, frozenset)
        or item.classification not in active.owner_classes & active.employer_classes
        or evaluate(scope.principal, scope.resource, scope.action, active.policy).disposition
        is not Disposition.ALLOW
    ):
        raise PermissionError(_DENIED)
    # This local port cannot complete gated effects. Missing owner classification
    # or a declared prerequisite must go back through the durable approval path.
    try:
        gates = active.policy.effect_gates(scope)
    except ValueError:
        raise PermissionError(_DENIED) from None
    if gates:
        raise PermissionError(_DENIED)
    return active


def read_authorized(item: Disclosure, current: CurrentAccess, read: Callable[[], bytes]) -> bytes:
    """Call per object, hit or frame, including after a cursor resume."""
    if item.scope.action.operation not in _READS and item.scope.action.operation != "export":
        raise PermissionError(_DENIED)
    require_access(item, current)
    data = _checked_call(read)
    require_access(item, current)
    return data


@dataclass(frozen=True, slots=True)
class PinnedPeer:
    address: str
    tls_name: str
    path: str
    item: Disclosure
    redirects: int
    port: Literal[443] = 443


@dataclass(frozen=True, slots=True)
class RoutePolicy:
    """Validate a single HTTPS hop. No automatic redirect, proxy or second lookup.

    The caller must connect to the numeric address with TLS verified against tls_name,
    use the exact returned path and recheck access before disclosing data. A peer is
    routing information only. External effects still require their own authorization.
    """

    current: CurrentAccess
    resolve: Callable[[str], tuple[str, ...]]

    def pin(self, item: Disclosure, url: str, *, previous: PinnedPeer | None = None) -> PinnedPeer:
        active = require_access(item, self.current)
        match = _HTTPS.fullmatch(url) if len(url) <= 2048 else None
        if (
            not match
            or item.scope.action.operation not in _READS
            or len(match[1]) > 253
            or not item.scope.resource.audience.startswith("work-cloud:")
            or not isinstance(active.endpoints, tuple)
            or url not in active.endpoints
            or not isinstance(active.addresses, frozenset)
            or not active.addresses
            or (
                previous is not None
                and (
                    previous.item != item
                    or previous.tls_name != match[1]
                    or previous.redirects >= 3
                )
            )
        ):
            raise PermissionError(_DENIED)
        host, path = match.groups()
        answers = _checked_call(lambda: self.resolve(host))
        try:
            if not isinstance(answers, tuple) or not 1 <= len(answers) <= 16:
                raise ValueError
            for answer in answers:
                if not isinstance(answer, str):
                    raise ValueError
                ip = ip_address(answer)
                if (
                    str(ip) != answer
                    or answer not in active.addresses
                    or not ip.is_global
                    or ip.is_multicast
                    or ip.is_reserved
                    or isinstance(ip, IPv6Address)
                    and (ip.ipv4_mapped or ip.scope_id or ip.sixtofour or ip.teredo)
                ):
                    raise ValueError
        except ValueError:
            answers = ()
        if not answers or require_access(item, self.current) != active:
            raise PermissionError(_DENIED)
        return PinnedPeer(
            answers[0], host, path, item, 0 if previous is None else previous.redirects + 1
        )
