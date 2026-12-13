"""Synthetic independently resolved authority for disclosure tests."""

from datetime import UTC, datetime, timedelta

import pytest

from alveo.security import network
from alveo.security.policy import (
    Action,
    Disposition,
    PolicyContext,
    PolicyLayer,
    PolicyRule,
    PolicyScope,
    Principal,
    Resource,
)


def _access(mode="work-desktop", operation="export", classification="internal"):
    scope = PolicyScope(
        Principal(actor_id="owner", tenant_id="business", project_id="accounts"),
        Resource(
            tenant_id="business",
            project_id="accounts",
            object_id="brief",
            version="v1",
            audience=f"{mode}:selected",
        ),
        Action(capability="disclosure", operation=operation),
    )
    item = network.Disclosure(scope, "office", "task", classification, "p1")
    policy = PolicyContext(
        revision="p1",
        **{
            layer.value: (PolicyRule(layer.value, scope, Disposition.ALLOW, ()),)
            for layer in PolicyLayer
        },
    )
    return network.Access(
        item,
        policy,
        expires_at=datetime.now(UTC) + timedelta(minutes=5),
        owner_classes=frozenset({"internal"}),
        employer_classes=frozenset({"internal"}),
        provider_approved=True,
    )


@pytest.fixture
def access():
    return _access
