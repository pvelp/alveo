import hashlib
import subprocess
import sys
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "verify_distribution.py"


def test_distribution_manifest_records_exact_wheel_sdist_and_sbom_bytes(tmp_path: Path) -> None:
    artifacts = {
        "alveo_cli-0.1.0.dev0-py3-none-any.whl": b"wheel fixture",
        "alveo_cli-0.1.0.dev0.tar.gz": b"sdist fixture",
        "sbom.cdx.json": b'{"bomFormat":"CycloneDX","specVersion":"1.5"}\n',
    }
    for name, contents in artifacts.items():
        (tmp_path / name).write_bytes(contents)
    result = subprocess.run(
        [sys.executable, str(_SCRIPT), "checksums", str(tmp_path)],
        check=False,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    expected = [f"{hashlib.sha256(data).hexdigest()}  {name}" for name, data in artifacts.items()]
    assert result.stdout.splitlines() == sorted(expected, key=lambda row: row.split("  ", 1)[1])


def test_distribution_manifest_rejects_an_ambiguous_wheel_set(tmp_path: Path) -> None:
    for name in ("first.whl", "second.whl", "first.tar.gz", "sbom.cdx.json"):
        (tmp_path / name).touch()
    result = subprocess.run(
        [sys.executable, str(_SCRIPT), "checksums", str(tmp_path)],
        check=False,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 2, result.stderr
    assert "exactly one wheel and sdist" in result.stderr
