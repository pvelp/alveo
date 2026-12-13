"""Generate real reviewed scheduler work outside the project and inspect it from the terminal."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import pytest

pytest.importorskip("fastapi")
from test_experience import FEATURE, PRIVATE, _outcomes

from alveo.server.auth import ProjectConfig, SidecarConfig, TokenConfig
from alveo.storage import supports_fixed_wal
from alveo.ui.terminal import Terminal


@pytest.mark.skipif(not supports_fixed_wal(), reason="SQLite runtime needs WAL fix")
def test_scoped_activity_hides_evidence_and_unobserved_cost(tmp_path):
    root, store = tmp_path / "project", tmp_path / "store"
    store.mkdir(mode=0o700)
    _outcomes(root, journal=store)
    token = secrets.token_urlsafe(32)
    key, token_file, file = (tmp_path / s for s in ("cursor", "auth", "config.json"))
    for path in (key, token_file, file):
        path.touch(mode=0o600)
    key.write_text(secrets.token_hex(32))
    token_file.write_text(token)
    project = "test-experience"
    config = SidecarConfig(
        schema_version=1,
        cursor_key_file=key,
        projects=(ProjectConfig(tenant="local", project=project, root=root, store=store),),
        tokens=(
            TokenConfig(
                id="operator",
                tenant="local",
                projects=(project,),
                role="operator",
                expires_at=datetime.now(UTC) + timedelta(days=1),
                token_sha256=hashlib.sha256(token.encode()).hexdigest(),
            ),
        ),
    )
    file.write_text(config.model_dump_json())
    client = Terminal(file, token_file, "local", project, FEATURE)
    output = client.execute("activity")
    assert "T001 accepted" in output and "unknown" in output and PRIVATE not in output
    assert "T001" not in Terminal(file, token_file, "local", project, "specs/else").execute(
        "activity"
    )
    file.write_text("{}")
    with pytest.raises(ValueError):
        client.execute("activity")
