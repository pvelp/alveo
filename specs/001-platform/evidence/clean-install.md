# Installed entry point

On 2026-12-12, all nine tests in `tests/integration/test_uv_install.py`
passed on the [three recorded environments](../../011-release/evidence/installed-distributions.md).
The shared record identifies the exact package bytes and commands for FR-001-001.

Each checkout, Git, wheel and sdist installation had its own uv tool directory
and executable directory. The pinned Git origin was created from the selected
source files in temporary storage. A later invalid tip forced selection by
immutable commit. The test read the installed Git metadata to verify the pin.
Fresh processes used the installed entry point with only its directory on PATH.
Version, help, doctor, Bash, Fish and Zsh completion succeeded without a runtime
or daemon. Uninstall removed both the executable and the tool environment.

The local Git origin covers revision selection. No public remote was tested.
WSL2 and pipx were unavailable in that first run.

The [subsequent Linux matrix](../../011-release/evidence/installed-distributions.md#runtime-image)
passed pipx 1.8.0 on ARM64 and emulated x86_64. SC-001-001 remains open.

## WSL2 evidence collection

On 2026-12-13 the available host was Darwin 25.6.0 ARM64, Python 3.13.8,
SQLite 3.54.1 and uv 0.11.7, with changes over
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`. No WSL2 receipt was available.
The following offline selection passed all 21 cases. The new collector
identified the 18 installation and artifact cases in a repeat run. The three
contract tests cover rejection of the local kernel before sync, skipped and
missing checks, mismatched installation results and distribution drift.

```sh
UV_OFFLINE=1 .venv/bin/python -m pytest -q tests/contract/test_wsl_evidence.py \
  tests/integration/test_uv_install.py tests/acceptance/test_release_artifacts.py
```

Fresh offline wheel and sdist smoke checks reproduced the stored
[macOS receipts](../../011-release/evidence/macos-installations.jsonl)
byte for byte. Their combined SHA-256 was
`5fd7d8337372986f8e81fab3eb3e176a56e7721a154eca4733d780fa0a548faa`.
The post-install check matched both artifacts and the five-file inventory.

On a [protected WSL2 host](../../../docs/releases/README.md#platform-checks),
run `sh scripts/verify_release_host.sh wsl2` from the fresh, offline checkout.
Retain the job log and entire `dist/` directory, including `wsl2.txt` and
`wsl2.json`. The latter records the kernel, Git base, candidate digest,
collection digest, mandatory test names and hashes of `installation.jsonl`
and `SHA256SUMS`. The runner checks source stability through installation
and excludes live tests. The owner must independently verify runner identity,
the reviewed candidate and artifact inventory. The kernel check alone cannot
authenticate a host. No WSL2 or hosted CI pass is claimed here.
