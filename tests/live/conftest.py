"""Verification-only entry point. This never launches a provider or requests a key."""

import os
from pathlib import Path

import pytest

from alveo.quality.live import load_campaign, read_observation
from alveo.quality.scenarios import candidate_digest


def _checked(function, *args):
    try:
        return function(*args)
    except (OSError, ValueError, RecursionError):
        pass
    pytest.fail("Cannot verify the selected live observation.", pytrace=False)


@pytest.fixture
def observed_profile():
    root = Path(__file__).resolve().parents[2]
    selected = os.environ.get("ALVEO_LIVE_EVIDENCE")
    digest = os.environ.get("ALVEO_LIVE_CAMPAIGN_SHA256")
    if not selected and not digest:
        pytest.skip("Not run. No owner-reviewed live campaign selected.")
    if not selected or not digest or not Path(selected).is_absolute():
        pytest.fail("Supply an absolute evidence directory and a separate campaign pin.")
    directory = Path(selected)
    before = candidate_digest(root)
    plan = _checked(load_campaign, directory, digest, before)

    def verify(case):
        proof = _checked(read_observation, directory, plan, case)
        if (
            candidate_digest(root) != before
            or _checked(load_campaign, directory, digest, before) != plan
        ):
            pytest.fail("The reviewed campaign or candidate changed.", pytrace=False)
        return proof

    return verify
