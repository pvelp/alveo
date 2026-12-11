import secrets

import pytest

from alveo.server.auth import ServiceError
from alveo.server.events import Cursors


def test_cursor_remains_bounded_for_long_feature_paths_and_rejects_reuse() -> None:
    key = secrets.token_bytes(32)
    scope = ("tasks", "operator", "tenant", "project", "feature/" + "a" * 1000)
    cursors = Cursors(key, clock=lambda: 0.0, ttl=30)
    cursor = cursors.create(scope, 100, "canonical-revision")
    assert len(cursor) <= 1024
    assert cursors.read(cursor, scope, "canonical-revision") == 100

    with pytest.raises(ServiceError) as changed:
        cursors.read(cursor, scope, "different-revision")
    assert changed.value.status == 409
    with pytest.raises(ServiceError) as unauthorized:
        cursors.read(cursor, (*scope[:-1], "feature/other"), "canonical-revision")
    assert unauthorized.value.status == 400
    with pytest.raises(ServiceError) as expired:
        Cursors(key, clock=lambda: 31.0).read(cursor, scope, "canonical-revision")
    assert expired.value.status == 410
