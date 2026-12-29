"""Reviewed professional procedures use the normal signed transfer path."""

import json
import time

import pytest
from test_learning_transfer import (
    coordinator,
    environment,
    evidence,
    promote,
    submit,
    transition,
)
from test_locked_skill_lifecycle import owner  # noqa: F401

from alveo.learning.sanitize import PROFESSIONAL_RULES
from alveo.registry.lifecycle import RegistryLifecycle
from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


@pytest.mark.parametrize(
    "role,rule",
    [
        ("product-analyst", "Compare cover capacity with the current product sheet."),
        ("sound-designer", "Compare cue timing against the current cut."),
        ("travel-agent", "Reject expired supplier offers before quoting."),
    ],
)
def test_signed_profession(tmp_path, owner, role, rule):  # noqa: F811
    assert PROFESSIONAL_RULES[role] == rule
    service, first, keys, feed = environment(tmp_path / "origin-private")
    stored = feed._store.get_event(feed.scope, first.receipt_id)
    draft = {
        **first.procedure.model_dump(mode="json"),
        "sources": json.loads(stored.payload_json)["sources"],
        "rationale": "Verify each source before acceptance.",
        "patches": [rule],
        "failure_cases": ["The source is invalid."],
    }
    receipt = submit(service.candidates, draft)
    assert receipt.status == "pending-review", receipt.reasons
    resolver, key = coordinator(service, RegistryLifecycle(*owner))
    promote(service, keys, receipt, evidence(receipt, feed.scope))
    pin = resolver.preview(int(time.time()) + 600)
    with pytest.raises(ValueError):
        resolver.resolve(pin)
    data = pin.signing_bytes()
    resolver.adopt(pin, keys["human"].sign(data), key.sign(data))
    assert resolver.resolve_for_role(pin, role) == rule
    with pytest.raises(ValueError):
        resolver.resolve_for_role(pin, "editor")
    transition(service, keys, receipt, "revoke")
    with pytest.raises(ValueError):
        resolver.resolve_for_role(pin, role)


@pytest.mark.parametrize("rule", PROFESSIONAL_RULES.values())
def test_no_free_vocabulary(rule):
    from alveo.learning.sanitize import _screen

    assert _screen(rule, set(), vocabulary=True) == set()
    assert "private-identifier" in _screen(rule, {rule.split()[1]}, vocabulary=True)
    assert "unrecognized-text" in _screen(rule + " Check.", set(), vocabulary=True)
