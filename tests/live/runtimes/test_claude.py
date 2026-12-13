"""The licensed API worker must expose both shell and non-shell restrictions."""


def test_authenticated_claude_code(observed_profile):
    result = observed_profile("claude-code")
    assert result.version == "2.1.345"
    assert {"shell-denial", "non-shell-denial", "scope-denial", "artifact"} <= result.checks.keys()
