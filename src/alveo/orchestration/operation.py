"""Consume one pinned end-of-Operation signal and automatically invoke private Evolution."""

import time
from pathlib import Path

from alveo.bootstrap.project import _lock_project
from alveo.learning.evolution import EvolutionJournal
from alveo.learning.experience import _digest
from alveo.learning.imports import CaptureGrant, validate_selection


class OperationListener:
    """Bounded local observer. The caller supplies owner consent for exactly one selection."""

    def __init__(self, root: Path, store: Path):
        self.journal = EvolutionJournal(root, store)

    def _selection(self, pin: str) -> tuple[CaptureGrant, dict[str, str]]:
        journal = self.journal
        grant = journal._grant(pin)
        if grant.trigger != "operation-completed":
            raise ValueError("Select an Operation completion grant.")
        validate_selection(grant)
        enabled = journal._enabled()
        if enabled:
            journal._accepted(grant)
        shard = grant.completion or grant.corroboration
        body = {
            "binding": grant.binding,
            "trigger": grant.trigger,
            "accepted_sha256": grant.accepted_sha256,
            "terminal_sha256": shard.sha256,
            "authority_sha256": pin,
            "collection": "private-receipt" if enabled else "disabled",
        }
        return grant, {**body, "digest": _digest(["observe-operation-v1", body])}

    def preview(self, pin: str) -> dict[str, str]:
        with _lock_project(self.journal.feed.root):
            return self._selection(pin)[1]

    def consume(self, pin: str, approval: str, *, wait_seconds: int = 0) -> dict[str, str]:
        if type(wait_seconds) is not int or not 0 <= wait_seconds <= 300:
            raise ValueError("Use a bounded wait between zero and 300 seconds.")
        end = time.monotonic() + wait_seconds
        journal = self.journal
        while True:
            with _lock_project(journal.feed.root):
                grant, review = self._selection(pin)
                if approval != review["digest"]:
                    raise ValueError("Review this exact subscription before observing.")
                if review["collection"] == "disabled":
                    break
                try:
                    journal._source(grant, pin)
                except (ValueError, OSError):
                    if journal._grant(pin) != grant or not journal._enabled():
                        raise ValueError("Capture authority changed.") from None
                else:
                    break
            remaining = end - time.monotonic()
            if remaining <= 0:
                return {"status": "waiting", "digest": approval}
            time.sleep(min(remaining, 0.25))

        # Never retain a project lock while waiting or reacquire it recursively.
        result = journal.preview(pin)
        if result.outcome == "unauthorized" or self.preview(pin) != review:
            raise ValueError("The reviewed subscription changed.")
        if result.outcome == "invalid-import":
            # A vanished or changed file is not evidence of an invalid upstream record.
            journal._source(grant, pin)
        receipt = journal.capture(pin, approve=result.digest)
        return {
            "status": "recorded",
            "outcome": receipt.outcome,
            "observation_sha256": receipt.digest,
            "digest": approval,
        }
