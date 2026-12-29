# CR v2.1 installed Workspace checks on 2026-12-15

Partial evidence for [T009](../tasks.md) and [FR-011-009](../spec.md).
The [installed tests](../../../tests/acceptance/test_workspace_installed.py)
used a fresh offline uv tool store on macOS 26.6.2 ARM64 with uv 0.11.7,
CPython 3.13.8, SQLite 3.54.1 and pytest 9.2.0. The package reported here
is a local build from modified sources over Git
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.

## Local verification

The focused run passed 11 checks in 19.38 seconds. It included new and
existing project startup, the two README setup cases, archive contents,
the installed Workspace tests, the benchmark suite and one signed
file exchange test. The exchange used the development environment with
the registry extra and disposable worker and reviewer keys. A worker
return stayed pending until a separate signed review. No client delivery
was inferred.

The wheel CLI bound two workspaces in one private store. They reused the
same project, slot and employee IDs with different packaged roles. Each
employee held one assignment on a project with two Git repositories
and another on a business project with only a Unicode Vault. All four
lookups returned the expected scope and runtime with no grants.
Inventory distinguished a symlink, instructions and sensitive text.

The CLI refused attachment before backup. The approved backup matched
the original binding byte for byte. With a verified backup for each
workspace, an approval for one could not attach the other's source.
Attachment selected the expected Markdown file and retry reported no
change. Rollback refused an intervening edit and preserved it. Only
after the fixture restored the reviewed source did rollback recover the
original binding. The test compares SHA-256 for every file and literal
link targets before and after each CLI invocation, including the Git
index, staged objects, unstaged CRLF text, untracked note and Vault
settings. The other workspace's binding stayed intact.

## Installed context comparison

The wheel's isolated Python interpreter ran the
[benchmark](../../../tests/acceptance/benchmark_context.py). Every non-timing
field reproduced the [retained source digests, citations and measurements](../../008-knowledge/evidence/context-benchmark.json).
A second clean installation of the same wheel produced the single timing
observations below. Both methods used the same authorization and 4,000-token
budget, passed all 46 constraints and returned zero invalid citations.
Both had zero repeat reads and zero model calls. The median estimated
initial context reduction was 46.82%. Provider usage and cost remain unknown.

| Preset | Full estimate | Selected estimate | Reads per method | Full ns | Selected ns |
|---|---:|---:|---:|---:|---:|
| Marketing research | 498 | 273 | 6 | 43779917 | 15539875 |
| Copywriting | 562 | 277 | 7 | 48862417 | 13582625 |
| PM status | 522 | 269 | 7 | 51079208 | 11565625 |
| Feature development | 609 | 283 | 8 | 54411416 | 18564208 |
| Security review | 476 | 265 | 6 | 43332250 | 13145917 |
| Technical writing | 461 | 261 | 6 | 41179709 | 12778708 |

## Reproduction and limits

Use a locked development environment with all extras and a populated
offline uv cache. The test fixture builds the distribution, installs
the selected wheel outside the checkout and uninstalls it on teardown.

```sh
export UV_OFFLINE=1
candidate() {
  .venv/bin/python -c 'from pathlib import Path; from alveo.quality.scenarios import candidate_digest; print(candidate_digest(Path.cwd()))'
}
candidate
.venv/bin/python -m pytest -q --tb=short \
  tests/acceptance/test_workspace_installed.py \
  tests/acceptance/test_context_benchmark.py \
  tests/acceptance/test_documentation.py::test_readme_one_pass_setup \
  tests/integration/runtimes/test_exchange.py::test_signed_submission_pending_until_exact_independent_receipt \
  tests/acceptance/test_release_artifacts.py::test_optional_components_and_licenses_match_release_inputs \
  tests/acceptance/test_start_installed.py::test_installed_start_from_chat \
  tests/acceptance/test_start_installed.py::test_installed_start_keeps_openbot_and_spec_kit
candidate
```

SHA-256 values for the focused run follow.

```text
3a36d92d19dc5b1ec7b6b05f5cd526e2ea7ad645cdd50f21204319ac46df8821  candidate before and after
c5134a6fc7eccb04dbee9519f7759300f7af0ae902e368482f74c9a74321ec7f  alveo_cli-0.1.0a1-py3-none-any.whl
28c5d527580da51f76c23cefd1c30b6febc508668eed394f9eb2d6e015493855  alveo_cli-0.1.0a1.tar.gz
ab1faa10410401bd2ee374e6423896197d858486672890e117e0e29a3808a53a  constraints.txt
b77662dd9e5ed23c4acbd556319039b637bc90cdca5a04f0c54b54d0ac4437d2  specs/011-release/spec.md
3cf9ec02b9df4709452221b35e288b2f969a5890ebf38e2ff539cf25cd6a723a  specs/011-release/plan.md
2da9eeb9a298b1a3c8523b57d8b5ca6db61df1e39b942fe6cbc82f63ead2c025  tests/acceptance/test_workspace_installed.py
```

## Broader regression diagnostics

The first broader run returned 385 passes, a sandbox error binding a
synthetic 127.0.0.1 listener in `test_delivery_over_desktop_loopback_through_cli`
and a failed `test_optional_components_and_licenses_match_release_inputs`
comparison after the packaged Office HTML changed during testing. The
loopback case passed in isolation with local socket access.

The repeat covered all 374 cases in `JOURNEYS[13]`, the documentation
suite, the archive comparison and the two startup checks above. All 387
passed in 96.71 seconds, including the synthetic loopback case. The wheel
matched the focused run. The broader run began with the candidate above
and ended at `436c3d48fc6e01b9e71e0c2f5d0dee0216a39a6b6bdf997e5c4411d6e858721e`.
Verification inputs changed during the run, including a separate publication
test. Discard both broader runs for release qualification.

This evidence covers synthetic local data. A separately authorized
Work/Codex round trip with visibility and reviewed import on this candidate
remains unverified. The [earlier manual observation](../../006-runtimes/evidence/manual-codex.md)
used a different wheel. No real migration, Obsidian client session, full
locked release suite, cross-platform matrix or release decision is claimed.

## Combined local rerun

On 2026-12-15 after the scenario registration and confirmation changes,
the same development environment ran all paths in
`alveo.quality.scenarios.JOURNEYS[13]` plus
`tests/acceptance/test_published_install.py` and
`tests/acceptance/test_release_artifacts.py`. All 385 tests passed in
60.31 seconds. The candidate digest before and after the selection was
`d5fadb26d9beafe02f260c83500932f2ae5317046c648794318ca24ff6842eda`.
This selection includes actual isolated local wheel installation, private
synthetic workspaces, synthetic loopback traffic, benchmark and recovery
tests. The live client approval and release gates remain outstanding.

## Stable Core run with ADR-049

The [complete Core record](readiness.md#integrated-core-result) includes
379 passing checks across 29 files for journey 13. All three installed
Workspace cases passed using the same wheel as the cross-platform matrix.
They covered migration and restoration, employee isolation and reproduction
of all six benchmark pairs. The retained median estimated input reduction
was 46.82 percent under the same budget, using the UTF-8 byte estimator.
It measures input selection only. An owner-approved live handoff for this
exact candidate is still needed for T009.

## Integrated local rehearsal on 2026-12-27

This additional local verification concerns T009, with no change to vendor
acceptance. On a disposable macOS ARM64 checkout, the test selection above
was extended with `test_platform_and_canon.py`, `test_context_rot.py` and
the entire signed exchange module. With the pinned Spec Kit 1.5.0 installed,
56 tests passed. The unsigned rehearsal fingerprint
`99434cf13e1d2e1014e7861424e787ed907a4f493663acf81eb6582ffbfc7467`
matched before and after the selection. This is intermediate evidence
before the profile correction.

The clean installed interpreter also ran the six-preset context benchmark.
Both methods preserved all 46 constraints with zero invalid citations and no
model calls. Median reduction of estimated input was 46.82% against the
same authorized complete documents, each read once with the same budget.
No elapsed development time, provider usage, improvement in user outcomes
or compatibility with an authenticated assistant was inferred.
