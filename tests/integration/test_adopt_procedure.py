import hashlib
import json
import time

import pytest
from test_learning_promotion import _cli_promotion
from test_locked_skill_lifecycle import owner as owner
from typer.testing import CliRunner

from alveo.cli import app
from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


def test_two_owner_selection_from_local_cli(tmp_path, owner):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    source = tmp_path / "source"
    args, human, receipt = _cli_promotion(source, rollback=False)
    adopter = Ed25519PrivateKey.generate()
    target, store = owner
    authority = store / "adoption-authority.json"
    authority.write_text(
        json.dumps({"actor": "adopter", "key": adopter.public_key().public_bytes_raw().hex()})
    )
    authority.chmod(0o600)
    config = [
        "skills",
        "adopt",
        *args,
        "--target",
        str(target),
        "--target-store",
        str(store),
        "--owner-sha256",
        hashlib.sha256(authority.read_bytes()).hexdigest(),
    ]

    def call(*extra, code=0):
        result = CliRunner().invoke(app, [*config, *extra])
        assert result.exit_code == code, (result.output, result.exception)
        assert str(source) not in result.output and receipt.receipt_id not in result.output
        return json.loads(result.stdout) if not code else None

    preview = call("--expires-at", str(int(time.time()) + 600))
    selection = tmp_path / "selection.json"
    selection.write_text(json.dumps(preview))
    call("--selection", str(selection), code=2)
    signature = tmp_path / "export.sig"
    acceptance = tmp_path / "adopt.sig"
    message = preview["signing_text"].encode("ascii")
    signature.write_bytes(human.sign(message))
    acceptance.write_bytes(adopter.sign(message))
    command = ["--selection", str(selection), "--export-signature", str(signature)]
    call(*command, code=2)
    call(*command, "--adoption-signature", str(signature), code=2)
    confirmed = call(*command, "--adoption-signature", str(acceptance))
    assert confirmed["status"] == "adopted" and confirmed["permissions"] == []
    assert call(*command, "--adoption-signature", str(acceptance)) == confirmed
    resolved = call("--selection", str(selection))
    assert resolved["procedure"] == receipt.procedure.model_dump(mode="json")
    assert resolved["permissions"] == []
    authority.write_text("{}")
    call("--selection", str(selection), code=2)
