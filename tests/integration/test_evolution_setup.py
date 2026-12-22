"""Read-only Evolution guidance for a pair of disposable project registrations."""

import hashlib
import json
import shlex
import time
from pathlib import Path

import pytest
from test_locked_skill_lifecycle import owner  # noqa: F401
from typer.testing import CliRunner

from alveo.cli import app
from alveo.storage import LocalEventStore, supports_fixed_wal

run = CliRunner()


def invoke(*args):
    result = run.invoke(app, ["learning", "check-transfer", *map(str, args)])
    assert result.exit_code == 0, result.output
    return result.stdout


def pair(source, target):
    return [
        "--root",
        source[0],
        "--store",
        source[1],
        "--target",
        target[0],
        "--target-store",
        target[1],
    ]


def test_setup_guide_stops_at_missing_projects_before_proposing_trust(tmp_path):
    source = (tmp_path / "source-private", tmp_path / "source-store")
    target = (tmp_path / "target-private", tmp_path / "target-store")
    args = pair(source, target)
    report = json.loads(invoke(*args))
    assert set(report) == {"state", "blockers", "authorized", "release_checked"}
    assert report["state"] == "blocked"
    text = invoke(*args, "--guide")
    assert "source-registration" in text and "target-registration" in text
    assert "--store" in text and "--target-store" in text
    assert "authority-context" not in text and "learning transfer" not in text
    assert str(tmp_path) not in text
    assert not list(tmp_path.iterdir())


def test_setup_guide_rejects_shared_scopes_and_requires_consent(owner):  # noqa: F811
    text = invoke(*pair(owner, owner), "--same-owner", "--guide")
    assert "shared-project" in text and "shared-store" in text
    assert "source-learning" in text and "opt-in" in text
    assert "learning transfer" not in text and "authority-context" not in text


@pytest.fixture
def released_pair(tmp_path, owner):  # noqa: F811
    if not supports_fixed_wal():
        pytest.skip("Requires fixed SQLite WAL")
    from test_learning_promotion import _cli_promotion

    args, _, _ = _cli_promotion(tmp_path / "source-private", rollback=False, operator=True)
    source = (Path(args[3]), Path(args[1]))
    return source, owner


def test_guide_explains_missing_and_invalid_records_without_opening_journals(
    released_pair, monkeypatch
):
    source, target = released_pair
    candidate = source[1] / "candidate-authority.json"
    policy = source[1] / "promotion-authority.json"
    candidate.write_text('{"bad":"PRIVATE-MARKER"}')
    content = json.loads(policy.read_bytes())
    content["grader"] = content["release"]
    policy.write_text(json.dumps(content))
    before = {p: p.read_bytes() for p in (candidate, policy)}

    def forbidden(*args, **kwargs):
        pytest.fail("The setup guide opened an event database.")

    monkeypatch.setattr(LocalEventStore, "__init__", forbidden)
    text = invoke(*pair(source, target), "--guide", "--same-owner")
    assert "candidate-authority.json" in text and "learning candidate authority-context" in text
    assert "promotion-authority.json" in text and "skills authority-context" in text
    assert "adoption-owner.json" in text and "human" in text
    assert "PRIVATE-MARKER" not in text and content["human"]["key"] not in text
    assert "learning transfer" not in text and str(source[0]) not in text
    assert all(p.read_bytes() == raw for p, raw in before.items())
    assert not list(target[1].iterdir())


def test_guide_requires_current_binding_rights_and_matching_human(released_pair):
    source, target = released_pair
    candidate = source[1] / "candidate-authority.json"
    doc = json.loads(candidate.read_bytes())
    doc["prepare"]["role"] = "deny"
    doc["binding"]["registration_sha256"] = "0" * 64
    candidate.write_text(json.dumps(doc))
    promotion = json.loads((source[1] / "promotion-authority.json").read_bytes())
    signer = target[1] / "adoption-owner.json"
    signer.write_text(json.dumps(promotion["grader"]))
    signer.chmod(0o600)
    text = invoke(*pair(source, target), "--guide", "--same-owner")
    assert "candidate-rights" in text and "candidate-binding" in text
    assert "same-owner" in text and "public key" in text
    assert "learning transfer" not in text
    assert promotion["grader"]["key"] not in text


def test_guide_preview_runs_with_independently_supplied_pins_only(released_pair):
    source, target = released_pair
    candidate = source[1] / "candidate-authority.json"
    promotion = source[1] / "promotion-authority.json"
    policy = json.loads(promotion.read_bytes())
    signer = target[1] / "adoption-owner.json"
    signer.write_text(json.dumps(policy["human"]))
    signer.chmod(0o600)
    args = pair(source, target)
    default = invoke(*args, "--guide")
    assert "independent-owner" in default and "learning transfer" not in default
    text = invoke(*args, "--guide", "--same-owner")
    assert "operator" in text and "review" in text and "owner-signature" not in text
    assert str(source[0]) not in text and policy["human"]["key"] not in text
    assert set(target[1].iterdir()) == {signer}
    preview = next(line for line in text.splitlines() if line.startswith("alveo learning transfer"))
    values = {
        "$SOURCE": str(source[0]),
        "$SOURCE_STORE": str(source[1]),
        "$TARGET": str(target[0]),
        "$TARGET_STORE": str(target[1]),
        "$AUTHORITY": hashlib.sha256(candidate.read_bytes()).hexdigest(),
        "$PROMOTION": hashlib.sha256(promotion.read_bytes()).hexdigest(),
        "$OWNER": hashlib.sha256(signer.read_bytes()).hexdigest(),
        "$DEADLINE": str(int(time.time()) + 600),
    }
    assert all(digest not in text for key, digest in values.items() if key != "$DEADLINE")
    words = shlex.split(preview)[1:]
    result = run.invoke(app, [values.get(word, word) for word in words])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["adopted"] is False


def test_guide_distinguishes_unconfigured_authority_from_untrusted_files(released_pair):
    source, target = released_pair
    candidate = source[1] / "candidate-authority.json"
    candidate.rename(source[1] / "original.json")
    signer = target[1] / "adoption-owner.json"
    signer.symlink_to(source[1] / "original.json")
    text = invoke(*pair(source, target), "--guide", "--same-owner")
    assert "[candidate-authority.json] Missing" in text
    assert "[adoption-owner.json] Missing" not in text
    assert "[adoption-owner.json]" in text
    assert "chat-lessons" in text and "--setup" in text
    assert not candidate.exists() and signer.is_symlink()


def test_service_policy_uses_independent_preview_by_default(tmp_path, owner):  # noqa: F811
    if not supports_fixed_wal():
        pytest.skip("Requires fixed SQLite WAL")
    from test_learning_promotion import _cli_promotion

    args, _, _ = _cli_promotion(tmp_path / "source-private", rollback=False)
    signer = owner[1] / "adoption-owner.json"
    signer.write_text(json.dumps({"actor": "receiver", "key": "4" * 64}))
    signer.chmod(0o600)
    text = invoke(*pair((Path(args[3]), Path(args[1])), owner), "--guide")
    assert "service review" in text and "human approval" in text
    assert "learning transfer" in text and "--same-owner" not in text
