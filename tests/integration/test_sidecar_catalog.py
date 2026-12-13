"""Feed the HTTP catalog from the live learning and lifecycle journals."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import pytest

pytest.importorskip("ag_ui")
pytest.importorskip("fastapi")
from fastapi.testclient import TestClient
from test_learning_sanitization import setup_candidate, submit

from alveo.orchestration.hook_lifecycle import receipt
from alveo.server.app import create_app
from alveo.server.auth import ProjectConfig, SidecarConfig, TokenConfig
from alveo.storage import supports_fixed_wal


@pytest.mark.skipif(not supports_fixed_wal(), reason="SQLite runtime needs WAL fix")
def test_sidecar_catalog_exposes_only_current_receipts(tmp_path):
    root = tmp_path / "workspace"
    learning, feed, draft, *_ = setup_candidate(root)
    result = submit(learning, draft)
    assert result.status == "pending-review"
    store = feed._store
    kind = "team.proposal"
    for registration in ("0" * 64, feed._instance):
        proposal = receipt(feed.scope, registration, kind, "1" * 64)
        store.append(feed.scope, proposal, expected_sequence=store.head_sequence(feed.scope))
    journal = (root / "state").rename(tmp_path / "journal")
    key = tmp_path / "key"
    key.touch(mode=0o600)
    key.write_text(secrets.token_hex(32))
    token = secrets.token_urlsafe(32)
    config = SidecarConfig(
        schema_version=1,
        cursor_key_file=key,
        projects=(
            ProjectConfig(tenant="local", project="test-experience", root=root, store=journal),
        ),
        tokens=(
            TokenConfig(
                id="operator",
                token_sha256=hashlib.sha256(token.encode()).hexdigest(),
                tenant="local",
                projects=("test-experience",),
                role="operator",
                expires_at=datetime.now(UTC) + timedelta(days=1),
            ),
        ),
    )
    with TestClient(
        create_app(config),
        base_url="http://127.0.0.1",
        headers={"Authorization": "Bearer " + token},
    ) as client:
        for resource, expected in [
            ("team-proposals", proposal.event_id),
            ("skill-candidates", result.receipt_id),
        ]:
            response = client.get("/v1/tenants/local/projects/test-experience/" + resource)
            assert response.status_code == 200, response.text
            (item,) = response.json()["items"]
            assert set(item) == {"sequence", "reference"}
            assert item["reference"] == expected
