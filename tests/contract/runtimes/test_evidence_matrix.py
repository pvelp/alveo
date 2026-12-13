import json

from typer.testing import CliRunner

from alveo.cli import app
from alveo.providers.runtimes.native import FORMAT_VERSIONS


def test_each_profile_separates_format_checks_historical_probe_and_live_runs():
    result = CliRunner().invoke(app, ["runtime", "profiles", "--json"])
    assert result.exit_code == 0, result.output
    report = json.loads(result.stdout)
    expected = {"codex": ("0.175.0", "0.46.0"), "claude-code": ("2.1.345", "2.1.296")}
    profiles = {item["profile_id"]: item for item in report["profiles"]}
    for provider, (candidate, observed) in expected.items():
        for mode in ("external", "interactive", "headless"):
            profile = profiles[f"{provider}-{mode}"]
            evidence = profile["qualification"]
            assert profile["candidate_version"] == candidate
            assert evidence["fixture"]["format_version"] == FORMAT_VERSIONS[provider] == candidate
            capabilities = profile["capabilities"]
            assert set(capabilities) == {
                "shell",
                "files",
                "skills",
                "subagents",
                "background-tasks",
                "sandbox",
                "approvals",
                "structured-output",
                "worker-workspaces",
                "external-events",
                "usage",
                "concurrency",
                "cancellation",
                "resume",
                "durable-sessions",
            }
            assert all(
                item["status"] in {"unverified", "unsupported"} and item["reason"]
                for item in capabilities.values()
            )
            assert "native-projection" in evidence["fixture"]["checks"]
            assert ("event-stream" in evidence["fixture"]["checks"]) == (mode == "headless")
            assert evidence["audit_probe"]["version"] == observed
            assert evidence["live"]["status"] == "unverified"
            assert evidence["live"]["tested_versions"] == profile["tested_versions"] == []
            assert profile["observed_version"] is None
            assert profile["execution_available"] is False


def test_unqualified_handoff_and_missing_account_have_explicit_distinct_outcomes():
    result = CliRunner().invoke(app, ["runtime", "profiles", "--json"])
    assert result.exit_code == 0, result.output
    report = json.loads(result.stdout)
    modes = {item["id"]: item for item in report["handoff_modes"]}
    assert set(modes) == {"manual-file", "work-desktop", "work-cloud"}
    assert modes["manual-file"]["account"] == "client-dependent"
    assert modes["work-desktop"]["source"] == "operator-selected-local-folder"
    assert modes["work-cloud"]["source"] == "operator-approved-upload-or-connector"
    for item in modes.values():
        assert item["delivery"] == "unverified"
        assert item["execution_available"] is False
    assert report["account_access"] == {
        "observed": "unknown",
        "when_required_and_unavailable": "blocked",
    }
