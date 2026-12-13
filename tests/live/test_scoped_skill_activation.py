"""Check host negotiation separately from installed package resources."""

import pytest


@pytest.mark.parametrize("provider", ["codex", "claude-code"])
def test_actual_scoped_activation(observed_profile, provider):
    result = observed_profile("skill-" + provider)
    assert {"scope-denial", "withdrawal", "activation", "host-negotiation"} <= result.checks.keys()


def test_offline_codex_skill_lifecycle(tmp_path):
    """The native host must see the exact active lock only in the selected root."""
    import os
    from pathlib import Path

    binary = os.environ.get("ALVEO_TEST_CODEX_SKILL_BINARY")
    if not binary:
        pytest.skip("No reviewed disposable Codex skill host selected.")
    from .codex_skill_probe import probe

    report = probe(tmp_path.resolve(), Path(binary))
    assert report["version"] == "codex-cli 0.175.0"
    assert report["skill"] == "2befe7fc55bcadaa3d97dd9e8efeb633d2561c0ebe74c5a8b17c4d9e7e4520b3"
    assert report["visible"] == [[False, False], [True, False], [False, False]]
    assert report["stale_refused"] and not report["model_invoked"]
    print(report)


def test_optimized_python_refuses_probe_before_touching_the_host(tmp_path):
    import subprocess
    import sys
    from pathlib import Path

    source = Path(__file__).with_name("codex_skill_probe.py")
    check = subprocess.run(
        [
            sys.executable,
            "-I",
            "-O",
            "-c",
            "from pathlib import Path; import runpy,sys; "
            "runpy.run_path(sys.argv[1])['probe'](Path.cwd(), Path('missing'))",
            str(source),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert check.returncode != 0 and "Probe requires enabled assertions" in check.stderr
    assert not list(tmp_path.iterdir())
