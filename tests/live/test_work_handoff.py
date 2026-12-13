"""An owner must return and review disposable content inside the authorized client."""


def test_owner_observed_disposable_roundtrip(observed_profile):
    result = observed_profile("work-codex")
    assert {
        "client-version",
        "accessible-files",
        "read-write",
        "import-review",
    } <= result.checks.keys()
