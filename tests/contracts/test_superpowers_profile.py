import hashlib
import io
import json
import tarfile

import pytest
from typer.testing import CliRunner

from alveo.cli import app


def test_profile_reports_unavailable_tools_for_actual_pinned_skills():
    result = CliRunner().invoke(app, ["registry", "superpowers", "--profile", "codex-external"])
    assert result.exit_code == 0, result.output
    profile = json.loads(result.stdout)
    assert profile["commit"] == "22f0b463e7a5e579904dd6211a520321035526f7"
    assert profile["release"] == "7.0.2"
    assert profile["execution_available"] is False
    skills = profile["skills"]
    assert set(skills) == {
        "brainstorming",
        "writing-plans",
        "test-driven-development",
        "systematic-debugging",
        "requesting-code-review",
        "receiving-code-review",
        "subagent-driven-development",
        "verification-before-completion",
        "using-git-worktrees",
    }
    for item in skills.values():
        assert "capability-unsupported:skills" in item["blockers"]
        assert item["description"]
    assert "capability-unsupported:subagents" in skills["subagent-driven-development"]["blockers"]
    assert "capability-unsupported:worker-workspaces" in skills["using-git-worktrees"]["blockers"]
    assert "capability-unsupported:shell" in skills["test-driven-development"]["blockers"]
    assert "task-brief" in skills["subagent-driven-development"]["unsupported_helpers"]
    assert "The Iron Law" not in result.stdout


def test_unknown_host_cannot_borrow_a_profile():
    result = CliRunner().invoke(app, ["registry", "superpowers", "--profile", "unknown"])
    assert result.exit_code == 2 and "profile ID" in result.output


def test_profile_does_not_promote_self_reported_capabilities():
    from dataclasses import replace

    from alveo.providers.runtimes.profiles import runtime_profiles
    from alveo.registry.superpowers import superpowers_profile

    candidate = runtime_profiles()[1]
    declared = replace(
        candidate, evidence=tuple(replace(item, status="verified") for item in candidate.evidence)
    )
    skill = superpowers_profile(declared)["skills"]["requesting-code-review"]
    assert "capability-unverified:subagents" in skill["blockers"]


def test_inert_install_bundle_preserves_original_notice_and_skills():
    from alveo.registry.superpowers import superpowers_bundle

    archive, lock = superpowers_bundle("test-driven-development")
    assert (archive, lock) == superpowers_bundle("test-driven-development")
    manifest = json.loads(lock)
    assert manifest["provenance"]["license"] == "MIT"
    assert manifest["archive_sha256"] == hashlib.sha256(archive).hexdigest()
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        assert all(item.isfile() and not item.mode & 0o111 for item in tar)
        assert hashlib.sha256(tar.extractfile("LICENSE").read()).hexdigest() == (
            "a37e0e9697144819e1d965176ac4ae5bc3fa02d11e7812036bbcadf6dafe2400"
        )
        raw = tar.extractfile("skills/test-driven-development/SKILL.md").read()
        assert hashlib.sha256(raw).hexdigest() == (
            "64b03fce4aee5a97a93160cea8111f3ba13a17b7c001db4bd5836d67fd10705d"
        )
        assert "skills/test-driven-development/writing-good-tests.md" in tar.getnames()
        source = json.loads(tar.extractfile("upstream.json").read())
        assert source["commit"] == "22f0b463e7a5e579904dd6211a520321035526f7"
        assert source["repository"] == "https://github.com/obra/superpowers"
    with pytest.raises(ValueError):
        superpowers_bundle("../unreviewed")


def test_package_rejects_modified_notice_before_bundle_creation(tmp_path, monkeypatch):
    from alveo.registry import superpowers

    (tmp_path / "LICENSE").write_text("different notice")
    monkeypatch.setattr(superpowers, "_ASSETS", tmp_path)
    with pytest.raises(ValueError, match="integrity"):
        superpowers.superpowers_bundle("writing-plans")
