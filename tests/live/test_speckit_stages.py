"""Each actual managed stage, approval and disposition requires an independent observation."""

import pytest


@pytest.mark.parametrize("provider", ["codex", "claude-code"])
def test_scoped_provider_stage_execution(observed_profile, provider):
    result = observed_profile("speckit-" + provider)
    assert {
        "managed-output",
        "stage-dispositions",
        "approval",
        "canonical-ownership",
    } <= result.checks.keys()
