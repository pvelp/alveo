# Offline release checks and record preparation

On 2026-12-12, [T001 and T007](../tasks.md) covered the local verification
and preparation controls for [FR-011-001 and FR-011-007](../spec.md).
[Operator guide](../../../docs/releases/README.md) ·
[Decision](../../../docs/project/adr.md#adr-019--offline-release-review)

The integration suite uses a real accepted coordinator task, independent
consistency decision, private SQLite journal and Ed25519 signatures against
synthetic validator reports and inventory. The scenario 11 contract checks
all fifteen artifact categories, distinct paths, mandatory checks and refusal
of injected readiness or publication claims. Tests cover superseded reviews,
missing output, changed code and canonical bytes, wrong revisions, failed and
skipped results, waiver scope, replay and repair exhaustion.

Review exposed insufficient binding to the version and destination, ambiguous
inventory scope, linked plan and approval inputs and a missing task in a stale
scheduler snapshot. The final verifier binds the version to each report and
the destination to the signed record. It rejects linked input files and
inconsistent snapshots. Four link regressions and the stale snapshot test
failed before correction and passed afterwards.

## Local verification

The following selection passed 71 tests. The release suites account for
29 integration and 24 acceptance cases. The scheduler suite covers the
existing repair controls. The schema extraction in the operator guide ran
successfully with the same package.

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q \
  tests/integration/test_release_gates.py tests/acceptance/test_release_record.py \
  tests/orchestration/test_repair_exhaustion.py
```

The working tree was based on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.
The host was macOS ARM64 with CPython 3.13.8, SQLite 3.54.1, uv 0.11.7,
pytest 9.2.0, cryptography 51.0.1, Ruff 0.17.7 and mypy 2.4.1.
The scoped SHA-256 values identify the local inputs.

```text
ad2946989862270ab2640f85777e119a40346ff0b17a5b5515930b5e986ca461  specs/011-release/spec.md
4ff81386f19b23e657e48bf47c42c7da298679d45475b8e458fb0182f520f3a1  src/alveo/quality/converge.py
4a2dace2dac40e224c0ad9e84f13002c94aa6b6655a472b056559cc38b12ec0a  src/alveo/quality/evidence.py
3e1155878cf609bd6294a0f617f7b485c5ea1abb623a1532abe053716170de4d  src/alveo/quality/release.py
cdd42c5653c4a9d02034af096410edc4fe7d7ac99d878602ba0b5f7a51217e6a  src/alveo/cli/audit.py
491b3645151f2e973edd796a793c72a225808a4025a30a722cff0a1c70a3c177  tests/integration/test_release_gates.py
15b8c3571cffe96fea2a27f025a06d345f57d78b0c97df49dff70e04010aa850  tests/acceptance/test_release_record.py
b81d7309d98c387ef7c82f1e27f93f998c25955dbd6a4681ea3bb160080dd649  tests/orchestration/test_repair_exhaustion.py
3f6eaca73122b05e7633a9c40c11a496e156e0616769aaaa188824e17a5f4fb5  scripts/check_distribution.sh
1f2a5c9d37cfc91985f9e1806bc19e31e135bf5450fb50818390ec09ff82d4b1  scripts/verify_distribution.py
2a9399ac2c376a80ac7608c02fa48a18207c2804b9f28dc22faa24561387fb33  docs/releases/README.md
04e1d0d76c21f75cdb89ce1ad5bad53cdc4e38c2fffc3232d19a76673c32b269  uv.lock
```

## Local distribution check

Run with a populated offline uv cache, an isolated project environment and
an empty output directory. The test process needs local loopback for the
Sidecar protocol checks.

```sh
UV_OFFLINE=1 UV_PROJECT_ENVIRONMENT="$temp/env" sh scripts/check_distribution.sh "$temp/artifacts"
```

Ruff, formatting, strict mypy and the Sidecar schema comparison passed.
All 1,524 tests passed. The script built both development artifacts and a
CycloneDX inventory. Both isolated uv tool installs passed command discovery,
scoped command help, definition authoring, project references, standalone
ledger and SQLite WAL checks. Each was uninstalled. These are the observed
SHA-256 values for this build.

```text
f4de09c915792894742503c185b4c067f4587fb933e99650d64b122a9d727dfc  alveo_cli-0.1.0.dev0-py3-none-any.whl
a7af14eaa654796e6d3f20ee6e3224de73e584022761190bb944b12908ee261a  alveo_cli-0.1.0.dev0.tar.gz
c803cd2ab7c84a64f03ba75e35650ef98f6f477560105e741e47316dbb51610b  sbom.cdx.json
```

These checks prove the record mechanism and a local development build.
The owner still reviews the coverage and origin of every report. A prepared
record covers only its reviewed inventory. No full ALVEO release record,
external publication, artifact attestation, authenticated vendor check or
additional platform result is claimed here.
