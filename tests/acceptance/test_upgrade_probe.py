"""Contract boundaries of the opt-in, offline alpha.4 upgrade rehearsal."""

import subprocess
import sys
from pathlib import Path


def test_wrong_release_fails_before_install(tmp_path):
    fake = tmp_path / "alveo_cli-0.1.0a4-py3-none-any.whl"
    fake.write_bytes(b"not the release")
    result = subprocess.run(
        [sys.executable, Path(__file__).with_name("benchmark_upgrade.py"), fake, fake, "0" * 64],
        capture_output=True,
        text=True,
        timeout=15,
        cwd=tmp_path,
    )
    assert result.returncode and "wheel digest mismatch" in result.stderr
    assert list(tmp_path.iterdir()) == [fake]
