"""One-way aggregate projection via a trusted, explicitly scoped issue gateway."""

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from secrets import token_hex
from typing import Annotated, Literal, Protocol
from urllib.parse import quote

from pydantic import Field, StringConstraints

from alveo.bootstrap.discovery import _directory
from alveo.config.loader import _json_mapping, _reject_json_constant
from alveo.config.models import ConfigModel
from alveo.context.feature import _digest
from alveo.domain.canonical import (
    BacklogField,
    BacklogOwnership,
    CanonicalScope,
    MarkdownBacklogOwner,
    TrackerBacklogOwner,
)
from alveo.providers.specs._inspection import LocalInspection, local_path
from alveo.storage import EventInput, LocalEventStore, ProjectScope

_FIELDS = ("priority", "status", "references", "dependencies")
_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,62}")
type Issue = Annotated[int, Field(gt=0, le=2**53 - 1)]


class Link(ConfigModel):
    feature: Annotated[str, StringConstraints(pattern=f"^{_TOKEN.pattern}$")]
    jira: Issue | None = None
    gitlab: Issue | None = None
    target: TrackerBacklogOwner


class Gateway(Protocol):
    """Owner-provisioned gateway. Bind origins, grants, audience and issue scope on each call.

    Enforce the response limit before buffering and never forward redirects or credentials.
    Conditional support requires qualified receiver enforcement for this exact destination.
    """

    def authorize(
        self,
        scope: CanonicalScope,
        link: Link,
        field: BacklogField,
        action: Literal["read", "write", "reconcile"],
        digest: str,
    ) -> bool: ...

    def supports_if_match(self, target: TrackerBacklogOwner) -> bool: ...

    def request(
        self,
        target: TrackerBacklogOwner,
        method: str,
        path: str,
        *,
        body: dict[str, object] | None = None,
        if_match: str | None = None,
    ) -> tuple[int, str, bytes]: ...


class Projection(ConfigModel):
    ownership: BacklogOwnership
    link: Link
    field: BacklogField
    value: str
    source_revision: str
    previous: str | None
    destination_revision: str

    @property
    def digest(self) -> str:
        return _digest(self.model_dump(mode="json"))


def _issue(owner: TrackerBacklogOwner, link: Link) -> tuple[str, str]:
    key = owner.project_key
    if owner.kind == "jira":
        if not re.fullmatch(r"[A-Z][A-Z0-9_]*", key) or link.jira is None:
            raise ValueError("A Jira project and issue number are required.")
        issue = f"{key}-{link.jira}"
        return f"/rest/api/3/issue/{issue}", issue
    if link.gitlab is None or any(p in (".", "..") for p in key.split("/")):
        raise ValueError("A GitLab project path and issue IID are required.")
    return f"/api/v4/projects/{quote(key, safe='')}/issues/{link.gitlab}", f"{key}#{link.gitlab}"


def _tracker(
    gateway: Gateway, owner: TrackerBacklogOwner, link: Link, field: BacklogField
) -> tuple[str | None, str]:
    path, issue = _issue(owner, link)
    jira = owner.kind == "jira"
    code, etag, raw = gateway.request(owner, "GET", path + ("?fields=labels" if jira else ""))
    if code != 200 or len(raw) > 65536:
        raise ValueError("A bounded issue response is required.")
    try:
        record = json.loads(
            raw, object_pairs_hook=_json_mapping, parse_constant=_reject_json_constant
        )
        if jira:
            if record["key"] != issue:
                raise ValueError
            labels = record["fields"]["labels"]
        else:
            if record["references"]["full"] != issue or record["iid"] != link.gitlab:
                raise ValueError
            labels = record["labels"]
        if not isinstance(labels, list) or len(labels) > 256:
            raise ValueError
        prefix = f"alveo-{field}-"
        values = [label[len(prefix) :] for label in labels if label.startswith(prefix)]
        if len(values) > 1 or (values and not _TOKEN.fullmatch(values[0])):
            raise ValueError
    except (TypeError, AttributeError, KeyError, ValueError, RecursionError):
        raise ValueError("Invalid issue, scope or conflicting aggregate labels.") from None
    if not re.fullmatch(r'"[a-zA-Z0-9_.:-]{1,128}"', etag):
        raise ValueError("A strong issue revision is required.")
    return values[0] if values else None, etag


def _markdown(
    root: Path, source: MarkdownBacklogOwner, feature: str, field: BacklogField
) -> tuple[str, str]:
    """Bounded table of feature ID, priority, status, reference ID and dependency ID."""
    with _directory(None, root.parts[1:]) as fd:
        raw = LocalInspection(fd).data(local_path(source.path, "backlog"), limit=65536)
    if not raw:
        raise ValueError("Missing canonical backlog.")
    rows = []
    for line in raw.decode("utf-8-sig").splitlines():
        if line.startswith("|") and line.endswith("|"):
            cells = [cell.strip() for cell in line[1:-1].split("|")]
            if cells[0] == feature:
                rows.append(cells)
    if len(rows) != 1 or len(rows[0]) != 5:
        raise ValueError("Expected one canonical feature row.")
    return rows[0][1 + _FIELDS.index(field)], hashlib.sha256(raw).hexdigest()


def _body(plan: Projection) -> dict[str, object]:
    prefix = f"alveo-{plan.field}-"
    add = prefix + plan.value
    remove = prefix + plan.previous if plan.previous else None
    if plan.link.target.kind == "jira":
        changes = [{"remove": remove}] if remove else []
        return {"update": {"labels": [*changes, {"add": add}]}}
    return {"add_labels": add, **({"remove_labels": remove} if remove else {})}


@dataclass(frozen=True)
class BacklogPort:
    ownership: BacklogOwnership
    gateway: Gateway
    store: LocalEventStore

    @property
    def scope(self) -> ProjectScope:
        project = self.ownership.scope.project
        return ProjectScope(tenant_id=project.tenant, project_id=project.project)

    def _allow_read(self, link: Link, field: BacklogField) -> None:
        scope = self.ownership.scope
        if (
            field not in _FIELDS
            or self.gateway.authorize(
                scope, link, field, "read", _digest(self.ownership.model_dump(mode="json"))
            )
            is not True
        ):
            raise ValueError("Backlog read outside approved scope.")

    def preview(self, link: Link, field: BacklogField) -> Projection:
        self._allow_read(link, field)
        scope = self.ownership.scope
        source = next(row.owner for row in self.ownership.fields if row.field == field)
        if source == link.target:
            raise ValueError("Projection cannot overwrite the field authority.")
        value: str | None
        if isinstance(source, MarkdownBacklogOwner):
            value, revision = _markdown(Path(scope.root), source, link.feature, field)
        else:
            value, revision = _tracker(self.gateway, source, link, field)
        if not value or not _TOKEN.fullmatch(value):
            raise ValueError("Only a bounded aggregate identifier can be projected.")
        self._allow_read(link, field)
        previous, destination = _tracker(self.gateway, link.target, link, field)
        return Projection(
            ownership=self.ownership,
            link=link,
            field=field,
            value=value,
            source_revision=revision,
            previous=previous,
            destination_revision=destination,
        )

    def _key(self, plan: Projection) -> str:
        target = plan.link.target
        return _digest(["backlog", target.kind, _issue(target, plan.link)[0], plan.field])

    def _allow_write(self, plan: Projection, approval: str) -> None:
        if (
            plan.ownership != self.ownership
            or approval != plan.digest
            or self.gateway.authorize(
                self.ownership.scope, plan.link, plan.field, "write", plan.digest
            )
            is not True
        ):
            raise ValueError("Current scoped write approval is required.")

    def apply(self, plan: Projection, approval: str) -> str:
        self._allow_write(plan, approval)
        key = self._key(plan)
        head = self.store.head_sequence(self.scope)
        if self.store.get_event(self.scope, _digest(["applied", plan.digest])):
            return "applied"
        pending = self.store.latest_event(self.scope, kind="backlog.claimed", correlation_id=key)
        if pending and not (
            self.store.get_event(
                self.scope, _digest(["applied", json.loads(pending.payload_json)["plan"]])
            )
            or self.store.get_event(self.scope, _digest(["cancelled", pending.event_id]))
        ):
            raise ValueError("Unknown outcome requires reconciliation.")
        if self.preview(plan.link, plan.field) != plan:
            raise ValueError("Stale backlog preimage.")
        if plan.value == plan.previous:
            return "unchanged"
        target = plan.link.target
        if self.gateway.supports_if_match(target) is not True:
            raise ValueError("Conditional issue writes are unavailable.")
        self._allow_write(plan, approval)
        claim = self.store.append(
            self.scope,
            EventInput(
                event_id=_digest([plan.digest, token_hex(16)]),
                actor_id="backlog-coordinator",
                kind="backlog.claimed",
                correlation_id=key,
                payload={"plan": plan.digest},
            ),
            expected_sequence=head,
        )
        try:
            self._allow_write(plan, approval)
        except ValueError:
            self._cancel(plan, claim.event_id)
            raise
        status, _, _ = self.gateway.request(
            target,
            "PUT",
            _issue(target, plan.link)[0],
            body=_body(plan),
            if_match=plan.destination_revision,
        )
        if status == 412:
            self._cancel(plan, claim.event_id)
            raise ValueError("Receiver rejected a stale preimage. Preview again.")
        if status not in (200, 204):
            raise ValueError("Unconfirmed issue write requires reconciliation.")
        return self.reconcile(plan)

    def _cancel(self, plan: Projection, identifier: str) -> None:
        key = self._key(plan)
        self.store.append(
            self.scope,
            EventInput(
                event_id=_digest(["cancelled", identifier]),
                actor_id="backlog-coordinator",
                kind="backlog.cancelled",
                correlation_id=key,
                causation_id=identifier,
                payload={"plan": plan.digest},
            ),
        )

    def reconcile(self, plan: Projection) -> str:
        key = self._key(plan)
        claim = self.store.latest_event(self.scope, kind="backlog.claimed", correlation_id=key)
        if (
            plan.ownership != self.ownership
            or not claim
            or json.loads(claim.payload_json)["plan"] != plan.digest
            or self.store.get_event(self.scope, _digest(["cancelled", claim.event_id]))
            or claim.correlation_id != key
            or self.gateway.authorize(
                self.ownership.scope, plan.link, plan.field, "reconcile", plan.digest
            )
            is not True
        ):
            raise ValueError("Authorized original claim required.")
        value, version = _tracker(self.gateway, plan.link.target, plan.link, plan.field)
        if value != plan.value or version == plan.destination_revision:
            raise ValueError("Issue postimage unconfirmed. Reconciliation required.")
        self.store.append(
            self.scope,
            EventInput(
                event_id=_digest(["applied", plan.digest]),
                actor_id="backlog-coordinator",
                kind="backlog.applied",
                correlation_id=key,
                causation_id=claim.event_id,
                payload={"observation": _digest([value, version])},
            ),
        )
        return "applied"
