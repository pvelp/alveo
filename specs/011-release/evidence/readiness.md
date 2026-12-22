# Read-only observation readiness

On 2026-12-15 the local development snapshot over
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc` reported version
`0.1.0a1`. The package hashes below identify this test build.
It has no release authorization.

## T020 verification

The installed base CLI listed no live profiles for Core, four profiles
with 28 required checks for Core with Codex, and eight profiles with 59
checks for Full. The [operator guide](../../../docs/releases/qualification.md#check-live-evidence-before-running-the-suite)
covers the explicit pins and exit statuses. No report was supplied by
a real operator. All positive signature tests used disposable identities.

Before the change the CLI lacked the subcommand and the group verifier
accepted an earlier output modified while it checked the last profile.
A separate regression demonstrated that expiry during the final plan
read could go undetected. The tests now cover both failures, reuse of
one path or identical bytes across profiles, invalid input redaction,
mismatched pins, profile separation and absence of writes. Independent
review identified the expiry case and a stale test fixture. Both were
corrected before the final build.

## Shared development build

```text
26b047cc9388119daa48d75394106813f8419d3e4a18cbb35b86f48b80744fb2  alveo_cli-0.1.0a1-py3-none-any.whl
dcd56a8919ff8c0b3df2be5d10340a5929ba618863b5e20cc5f7914384dace65  alveo_cli-0.1.0a1.tar.gz
2248a3e73922b013b4354559f4eb8cac7efb7357a9b06cf61e262537b6ea381e  SHA256SUMS
```

## Focused tests

On macOS ARM64, Python 3.13.8 and uv 0.11.7, the following selection
passed 159 tests in 83.85 seconds. Two signed activation checks were
skipped because there was no owner-reviewed campaign. The native
[Codex discovery check](../../004-registry/evidence/wheel.md#rollback-from-the-installed-wheel-on-2026-12-15)
ran offline with the same wheel. No model was invoked.

```sh
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export ALVEO_TEST_CODEX_SKILL_BINARY="$REVIEWED_CODEX"
.venv/bin/python -m pytest -p no:cacheprovider --tb=short -q -rs \
  tests/live/test_scoped_skill_activation.py tests/integration/test_registry_distribution.py \
  tests/live/test_runtime_acceptance.py tests/integration/test_uv_install.py \
  tests/acceptance/test_release_artifacts.py tests/acceptance/test_platform_and_canon.py \
  tests/contract/test_core_scenarios.py tests/integration/test_release_gates.py \
  tests/acceptance/test_release_record.py
```

The [three-platform matrix](../../001-platform/evidence/offline-matrix.md#adr-049-installation-rerun-on-2026-12-15)
covers the same package pair. The [separate host checks](vendor-verification.md#adr-049-follow-up-on-2026-12-15)
include the signed observations that could not run. With both live variables
unset, `scripts/verify_scenarios.py --profile core-codex` exited 1 before
pytest, listed all four required observations as absent and retained
`campaign_status` as `not-run`. No signed host claims were issued.

## Optional verification dependency

A separate command check supplied the same four synthetic, dual-signed
Core with Codex observations to the clean base wheel and to the checkout
with the registry extra. The base command exited 2 with the registry
installation hint. With the extra it exited 0, listed four verified
profiles and printed the earliest expiry in UTC. Neither run disclosed
the directory or the witness key. A before and after byte comparison
found no changed, removed or added evidence files.

## Integrated Core result

The [complete report](readiness-core.json) from
`scripts/verify_scenarios.py --profile core` records 3,301 passing tests
in 441.42 seconds under pytest 9.2.0. All 13 local journeys passed.
The runner explicitly excluded 89 provisioned or host cases. It recorded
no partial collection and no live campaign. The collection SHA-256 was
`29351ab3cb9f5b2bc0ee6358c69643e53b37bc5a07b0e9fdc497f0f2d78b5595`.
Candidate SHA-256 before and after the suite was
`a4eb343c4a7e771877de285dfa6f487be2ad01f48afe53fb23304ce9183b7f65`.
The PATH inventory in this report is separate from the explicitly pinned
Codex executable selected in the offline Skill test.

Ruff checks and formatting passed for source, scripts and tests. Mypy
passed for 248 source files. This is local evidence only. Independent
signed observations, protected host checks and publication stay separate.
