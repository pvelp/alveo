# One offline build on three platforms

On 2026-12-15 (Europe/Moscow), the local checkout over
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc` reported `alveo 0.1.0a1`.
This is a development snapshot. The version string alone cannot identify
a published package. These results cover FR-001-001 and the local Python
distribution checks of FR-011-005.

## Scope and reproducibility

The frozen inputs comprised `src/alveo/`, `scripts/`, `docs/assets/readme/`,
`pyproject.toml`, `uv.lock`, both README files, `LICENSE`, `docs/cli-guide.md`,
`schemas/openapi/sidecar-v1.yaml`, the spec and plan of features 001 and 011,
`tests/conftest.py` and the nine test files below. Exclude bytecode, cache
directories and hidden files. Sort by repository-relative path, concatenate
each lowercase SHA-256, two spaces, the path and LF, then hash the UTF-8 bytes.
All 371 files matched the working tree before and after the checks.
Other parts of the checkout changed in parallel, so this evidence cannot
establish a stable whole-project release candidate.

```text
373bf599a2c6558ca6892246026853b9e3856640a28b264427909a25dc570e63  frozen inputs
c24824cc11f9fbb09600ff80266572cda4cf93f72fc26d42ef6ad67d4c84cb2e  specs/001-platform/spec.md
b77662dd9e5ed23c4acbd556319039b637bc90cdca5a04f0c54b54d0ac4437d2  specs/011-release/spec.md
5d94f252acea27008be07991a4e0868ea0f5d17cc0e168f88a349b6edba9b7c7  uv.lock
```

On macOS 26.6.2 ARM64 with Git 2.50.1 and pytest 9.2.0, the following
selection passed 43 tests in 72.07 seconds. The one opt-in Docker test
skipped on the first run passed separately in 14.38 seconds. It used a
temporary Git project and synthetic replies from the author and reviewer.
All nine entry-point cases and all nine release-artifact cases passed.
The detached-signature test used temporary keys.

```sh
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
uv sync --offline --locked --all-extras --python 3.13.8
.venv/bin/python -m pytest -q --tb=short \
  tests/acceptance/test_documentation.py tests/acceptance/test_release_artifacts.py \
  tests/acceptance/test_start_installed.py tests/contract/test_distribution_checksums.py \
  tests/contract/test_linux_install.py tests/contract/test_wsl_evidence.py \
  tests/integration/test_installed_workspace.py tests/integration/test_registry_distribution.py \
  tests/integration/test_uv_install.py
ALVEO_TEST_CHAT_DOCKER=1 .venv/bin/python -m pytest -q \
  tests/acceptance/test_start_installed.py::test_installed_balanced_delivery
```

Each macOS checkout, local Git commit, wheel and source installation used
a fresh uv tool store. The Git fixture had an invalid newer tip. The test
checked the installed revision, version, help, doctor, Bash, Fish and Zsh
completion and removal. The Linux cache still held both reviewed Python
archives but lacked Git Debian packages. The Linux rows below cover
installation of the prebuilt archives only.

## Shared package inventory

The platform runs used one macOS build. A local SHA-256 pin checked
consistency before and after installation. The pin carries no publication
authority. The separate pytest session built its own fixture distributions.

```text
c5134a6fc7eccb04dbee9519f7759300f7af0ae902e368482f74c9a74321ec7f  alveo_cli-0.1.0a1-py3-none-any.whl
28c5d527580da51f76c23cefd1c30b6febc508668eed394f9eb2d6e015493855  alveo_cli-0.1.0a1.tar.gz
ab1faa10410401bd2ee374e6423896197d858486672890e117e0e29a3808a53a  constraints.txt
1dcba52e82a6c844a4176d586615645435bb18dd34cbcc9acb95cdf4e819c64c  sbom.cdx.json
cdb91828415257fdf29fa8dea86981819a71a962376c2e09668e07b4cdd8fd4c  sidecar-requirements.txt
6fae52fef760cfe6de0be638727e3c8c56d4b7bc299a9f3f0f855c992f78ebee  SHA256SUMS
```

Use a fresh output directory and set `PIN` to the independently checked
manifest digest for that build. Set `ALVEO_LINUX_CACHE` to an absolute
trusted cache path. For this run both `<arch>/cache.tar` files matched
the [earlier SHA-256 pins](../../011-release/evidence/core-linux.json).
The [Linux installer](../../../scripts/verify_linux_install.sh) mounted
only those inputs, the checked Python inventory and two verifier scripts
read-only. Docker Engine 28.5.1 ran the digest-pinned uv image on LinuxKit
6.10.14 with `--network=none --pull=never`. The process checks the actual
architecture before installing. Use the optional final `--core` argument
only with a separately built Core inventory.

```sh
sh scripts/build_distribution.sh "$DIST"
.venv/bin/python scripts/verify_distribution.py smoke "$DIST" --manifest-sha256 "$PIN" \
  --constraints "$DIST/constraints.txt" --require-wal > macos-arm64.jsonl
sh scripts/verify_linux_install.sh arm64 "$DIST" "$PIN" > linux-arm64.jsonl
sh scripts/verify_linux_install.sh amd64 "$DIST" "$PIN" > linux-x86-64.jsonl
```

| Receipt | Python | uv | Wheel | Source archive | pipx wheel |
|---|---|---|---|---|---|
| [macOS ARM64](macos-arm64.jsonl) | 3.13.8 | 0.11.7 | Pass | Pass | Not run |
| [Linux ARM64](linux-arm64.jsonl) | 3.13.18 | 0.13.14 | Pass | Pass | Pass |
| [Linux x86_64 under emulation](linux-x86-64.jsonl) | 3.13.18 | 0.13.14 | Pass | Pass | Pass |

The three receipt pairs passed `alveo.quality.profiles.verify_installations`
against these two package hashes and the exact host IDs. All six installs
passed the SQLite 3.54.1 WAL gate, command help, Zsh completion, offline
diagnostics, definition authoring, Workspace transfer, project references,
ledger and uninstall checks.

Both Linux architectures also completed the [offline pipx procedure](../../011-release/evidence/installed-distributions.md#linux-arm64-pipx-compatibility-follow-up)
with pipx 1.8.0, the wheel above and the same constraints. Each set of
24 locally cached dependency wheels matched hashes in `uv.lock`. The
installed launcher reported the expected version, displayed help and
generated all three completion formats. Doctor passed with no service,
`pipx runpip alveo-cli check` reported no broken requirements and removal
left no launcher or tool environment.

## Outstanding proof

No protected WSL2 host, Linux checkout or pinned-Git rerun, macOS pipx
installation, remote Git install, hosted CI, image scan, attestation,
authenticated service or publication was verified in this run.
The [WSL2 collection instructions](clean-install.md#wsl2-evidence-collection)
and [outstanding Sidecar scan](../../011-release/evidence/installed-distributions.md#runtime-image)
still apply. Keep 001 T001 and 011 T005 open.

## ADR-049 installation rerun on 2026-12-15

The [readiness package pair](../../011-release/evidence/readiness.md#shared-development-build)
passed the same full-inventory smoke commands and host checks as above.
The three host reports are separate from the earlier build. All 328 files
under `src/alveo` excluding bytecode matched the wheel and source archive
byte for byte. Both archive digests also matched the independent Core
test session's build. The candidate for that session was
`a4eb343c4a7e771877de285dfa6f487be2ad01f48afe53fb23304ce9183b7f65`.

| Receipt | uv wheel | uv source archive | pipx wheel |
|---|---|---|---|
| [macOS ARM64](readiness-macos-arm64.jsonl) | Pass | Pass | Not run |
| [Linux ARM64](readiness-linux-arm64.jsonl) | Pass | Pass | Pass |
| [Linux x86_64 under emulation](readiness-linux-x86-64.jsonl) | Pass | Pass | Pass |

Each receipt pair passed `verify_installations` with its exact host and both
package hashes. All six installations reported SQLite 3.54.1 and passed
the WAL check. Both Linux dependency sets matched 24 locked wheel hashes
each. The pipx runs included three shell completion formats, doctor,
dependency consistency and uninstall. Host versions and limitations of
the earlier run still apply, including the missing WSL2 host and Linux
Git installation. No protected build or publication was performed.

## ADR-050 daily delivery installation on 2026-12-15

The integrated P0, P1 and P2 snapshot over the same base reported
`0.1.0a1`. Its candidate SHA-256 was
`dcfa4320e4df38e4ed8913d162d30624d757c829a08b7f330ae4ec73225f2f0f`.
This version identifies a local development snapshot only.

```text
466fe1f8f1b9d238507d901fc5e86fbd537231efba483ec71f14e2c866d4bcd9  alveo_cli-0.1.0a1-py3-none-any.whl
1bd282cb07f2b51e287c2c447df83f35bade28a2ce0d2c3c22e34f101821db0c  alveo_cli-0.1.0a1.tar.gz
b694bd4930b770fa99960e1d7f6d3258f728496fb01490043071e365f664f843  SHA256SUMS
```

All 332 files under src/alveo excluding bytecode matched both archives.
All three pairs passed the existing installation verifier for these hashes
and their respective host IDs using the offline commands above.

| Receipt | uv wheel | uv source archive | pipx wheel |
|---|---|---|---|
| [macOS ARM64](daily-macos-arm64.jsonl) | Pass | Pass | Not run |
| [Linux ARM64](daily-linux-arm64.jsonl) | Pass | Pass | Pass |
| [Linux x86_64 under emulation](daily-linux-x86-64.jsonl) | Pass | Pass | Pass |

Linux used the same pinned offline image and 24 locked dependency wheels
per architecture. The platform and publication limitations above still apply.

The installed wheel additionally previewed a Russian blog idea in a
fresh directory with Balanced, web roles, a draft and no host sends.
The [existing-site readback](../../006-runtimes/evidence/native-codex.md#real-project-readback-on-2026-12-15)
used the same package and preserved the original project.
