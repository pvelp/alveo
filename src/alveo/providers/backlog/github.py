"""Offline GitHub link intent and receipt. Only the trusted host contacts GitHub."""

import json
import os
import re
from datetime import datetime
from pathlib import Path

from alveo.orchestration.chat_events import chat_history
from alveo.orchestration.runs import _digest
from alveo.providers.specs.speckit import read_speckit_task_snapshot
from alveo.security.secrets import validate_task_text
from alveo.storage import _DATABASE_NAME, EventInput, LocalEventStore

_REPOSITORY = re.compile(
    r"https://github\.com/(?P<repo>[A-Za-z0-9][A-Za-z0-9-]{0,38}/[\w-][\w.-]{0,99})",
    re.ASCII,
)
_TARGET = re.compile(
    _REPOSITORY.pattern + r"/(?P<kind>issues|pull)/(?P<number>[1-9][0-9]{0,14})",
    re.ASCII,
)


def link(
    root: Path,
    store: Path,
    feature: str,
    task: str,
    url: str,
    revision: str | None,
    approval: str | None,
    receipt: dict[str, object] | None,
) -> dict[str, object]:
    match = _TARGET.fullmatch(url)
    if (
        not match
        or not re.fullmatch(r"[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+){0,15}", feature)
        or (len(feature) > 256 or not re.fullmatch(r"T[0-9]{3,12}", task))
    ):
        raise ValueError("Check the GitHub URL, canonical feature directory and task ID.")
    validate_task_text(feature)
    if revision is not None:
        try:
            if len(revision) != 20:
                raise ValueError
            datetime.strptime(revision, "%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            raise ValueError(
                "Provide the observed UTC timestamp as YYYY-MM-DDTHH:MM:SSZ."
            ) from None

    with chat_history(root, store) as log:
        project = log.project
        if project.provider != "spec-kit":
            raise ValueError("GitHub references require a registered Spec Kit project.")
        # Issue and PR spellings share one number space. Never reserve a second
        # comment via a case change, alternate spelling or updated task revision.
        identity = [match["repo"].lower(), match["number"], feature.casefold(), task]
        key = _digest(["github.link", project.scope.project_id, identity])
        done = _digest(["github.linked", key])
        marker = "ALVEO-link-" + key[:24]
        comment = f"Canonical task `{feature}/tasks.md` · `{task}`\n\n`{marker}`"
        details = {"url": url, "feature": feature, "task": task, "comment": comment}
        journal = None
        if os.path.lexists(log.location[0] / _DATABASE_NAME):
            journal = LocalEventStore(store, create=False, expected_location=log.location)
        claim = journal.get_event(project.scope, key) if journal else None
        linked = journal.get_event(project.scope, done) if journal else None
        if linked and not claim:
            raise ValueError("Check the original GitHub reservation.")
        if claim and journal:
            saved = json.loads(claim.payload_json)
            if (
                approval is not None
                or claim.kind != "github.link"
                or claim.correlation_id != log.binding
                or claim.actor_id != "local-cli"
                or claim.schema_version != 1
                or claim.revision != 1
                or claim.causation_id is not None
                or saved.get("url") != url
                or saved.get("task") != task
                or saved.get("feature") != feature
            ):
                raise ValueError("Check the original GitHub reservation. Never resend.")
            permalink = re.compile(re.escape(url) + r"#issuecomment-[1-9][0-9]{0,18}")
            if linked:
                previous = json.loads(linked.payload_json).get("url")
                if (
                    linked.kind != "github.linked"
                    or linked.causation_id != key
                    or linked.actor_id != "local-cli"
                    or linked.correlation_id != log.binding
                    or linked.schema_version != 1
                    or linked.revision != 1
                    or not isinstance(previous, str)
                    or not permalink.fullmatch(previous)
                    or receipt is not None
                ):
                    raise ValueError("Check the existing GitHub receipt.")
                return {**details, "state": "linked", "receipt": previous}
            if receipt is None:
                return {**details, "state": "reconcile"}
            observed = receipt.get("url")
            if (
                set(receipt) != {"url", "body"}
                or receipt["body"] != comment
                or not isinstance(observed, str)
                or not permalink.fullmatch(observed)
            ):
                raise ValueError("Verify the reserved comment text and permalink on the target.")
            journal.append(
                project.scope,
                EventInput(
                    kind="github.linked",
                    event_id=done,
                    actor_id="local-cli",
                    correlation_id=log.binding,
                    causation_id=key,
                    payload={"url": observed},
                ),
            )
            return {**details, "state": "linked", "receipt": observed}
        if receipt is not None:
            raise ValueError("No matching GitHub reservation to reconcile.")
        source = read_speckit_task_snapshot(project.root, feature, task)
        if source.context.feature != feature:
            raise ValueError("Use the canonical feature path.")
        if revision is None:
            if approval is not None:
                raise ValueError("Verify the target and current revision before reserving.")
            return {**details, "state": "unverified"}
        digest = _digest([log.binding, details, revision, source.context.to_dict()])
        if approval is None:
            return {**details, "state": "preview", "revision": revision, "digest": digest}
        if approval != digest:
            raise ValueError("The GitHub link preview changed. Review the current plan.")
        journal = journal or LocalEventStore(store, expected_location=log.location)
        journal.append(
            project.scope,
            EventInput(
                kind="github.link",
                event_id=key,
                actor_id="local-cli",
                correlation_id=log.binding,
                payload={"digest": digest, "url": url, "feature": feature, "task": task},
            ),
        )
        return {**details, "state": "reserved", "revision": revision, "digest": digest}
