# Integrated local verification

The existing release scope in ADR-045 separates desktop browser execution
from the offline Core suite. The initial Core pass identified two additional
Chromium cases missing from that list. Added their exact IDs and asserted
that adjacent ordinary tests remain mandatory. No change to Full or its
acceptance criteria.

The following run with a preinstalled local Playwright and Chromium passed
43 tests. It includes Office, the decision inbox, the efficiency panel,
measurement validation and the release-profile contract.

```sh
ALVEO_OFFICE_PLAYWRIGHT=1 .venv/bin/pytest -q tests/acceptance/test_office_browser.py tests/acceptance/test_delivery_metrics.py tests/contract/test_core_scenarios.py --tb=short
```

Set NODE_PATH to the trusted local Node modules directory if needed.

## Whole-tree gates

The first Core run was discarded. It recorded 4,431 passes, two browser
skips and one failed wheel installation check. The working tree changed
after the test wheel was built. A byte comparison found five differences
including the packaged Skill. The installer correctly rejected the mismatch.
After rebuilding, all 373 package files in the new wheel matched the working
tree byte for byte. The independent installed documentation, installer,
draft and reassignment rerun passed 25 tests.

The [preliminary inventory](interfaces.md) measured the CLI, configuration
schemas, journal, HTTP and MCP contracts. At this stage T027 still required a compatibility decision and enforcement. The inventory does not extend the public contract.

The final 100-task endurance rerun passed in 44.13 seconds. This is the
elapsed time of a local test fixture, with no inference latency. The
[original endurance evidence](endurance.md) describes the two campaign sizes.

The feature preflight used the pinned Spec Kit scripts with
SPECIFY_FEATURE_DIRECTORY=specs/017-core-readiness and
SPECIFY_FEATURE_NO_PERSIST=1. The check covered the six requirements
and success criteria, sequential task IDs, local Markdown references and
proof links for completed tasks. Ruff passed lint and format checks across
647 files. Mypy passed on 290 source files. No live campaigns, external
publication, real-chat sends or changes to a user's project were run.

## Earlier Core result

2026-12-20 · Darwin arm64 · Python 3.13.8 · SQLite 3.54.1 · pytest 9.2.0.

The complete offline Core run passed **4,438 tests and all 13 local journeys**.
No selected test failed or skipped. Collection was complete. The run took
745.59 seconds. The candidate matched before and after the run and on
independent recomputation.

| Fingerprint | SHA-256 |
|---|---|
| Candidate | `68bc2bc1d1662be5f85ae9a158c5a871f2c5895b04169905d24e797230f0c343` |
| Test collection | `7f30a8b22f7f6fa496ce1064d57b33eecfb34f2ab555ffff7f4bc5f700238bcb` |

The runner identified 95 tests outside this profile. These comprised 77
provisioned Docker cases, 11 host or signed observations, three desktop
Chromium cases, two native AI-DLC cases and two Compose cases. The
separate focused browser and Docker runs cover only part of Full.
No live campaign was supplied. This is local evidence, without release
authorization or a cross-platform compatibility claim.

```sh
export SPECIFY_FEATURE_DIRECTORY=specs/017-core-readiness SPECIFY_FEATURE_NO_PERSIST=1
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export PATH="$PWD/.venv/bin:$PATH"
report_dir=$(mktemp -d)
python scripts/verify_scenarios.py "$report_dir/core.json" --profile core
```

## Integrated rerun after local plugin, specialist, Evolution and compatibility work

2026-12-20 · macOS ARM64 · Python 3.13.8 · SQLite 3.54.1 · pytest 9.2.0.

The same Core command above passed **4,515 tests and all 13 local journeys**.
No failures, missing journey files or skips among selected tests. The
[summary](core-summary.json) records the exact candidate before and after,
the collection hash, 95 exclusions and the per-journey counts. Recomputing
the candidate separately returned the same SHA-256. Elapsed time was
720.40 seconds including runner overhead. Ruff and format checks covered
654 files. Strict mypy checked 291 source files. Git diff whitespace checks
passed. The integrated run used the local offline uv cache and private
temporary fixtures. No live campaign was supplied.

[Plugin discovery](plugin.md), [specialist rehearsal](specialists.md),
[Evolution](evolution.md), [interface compatibility](interfaces.md) and
[package switch measurements](upgrade.md) describe their own environments
and limitations. Kingfisher 2.22.0 passed the local Core distribution,
the plugin directory and this feature directory with validation disabled.
This targeted scan does not satisfy the independent release audit in T031.
No clean release revision, real-user trial or stable release is claimed.

## Core after independent review

The [review](security-review.md) added three workspace revocation cases
and one restored audit case. After recording T031, the same offline
command passed **4,519 tests and all 13 local journeys** in 732.62 s
including runner overhead. The [new summary](core-after-review.json)
records zero failed or skipped selected tests. The 294 test files and all
95 individual exclusions matched the prior report. Only the two files
listed in the review changed their passing counts, by three and one.
Ruff lint and format passed across 654 files. Git whitespace checks passed.

The final candidate digest was
`b75cf13e8bcc0428d6b9f2b079225677f3096b1aec4ea960acd3e5b808f00e3e`
before and after the suite and on independent recomputation. To reconcile
the 870 fingerprinted inputs, recalculated the hashes in memory with the
previous tasks.md bytes and then with the four additions omitted. Both
earlier snapshots in the review matched exactly. No product files changed.
This confirms the local suite and leaves the clean revision, operator
trials and stable release decisions outstanding.

## Local release metadata preflight

On 2026-12-20 a disposable source copy compared the checkout with archived
alpha.4 commit `97e6e76f91a156f8b9891c507d256c02b8953782`. This was a local
reference only. No remote branch was read or updated. Copying all development
files over that snapshot would regress the release manifest, changelog,
package version and lock entry from alpha.4 to alpha.1.

For the packaging check only, retained the archived changelog, manifest and
lock, plus the 0.1.0a4 project version with the current source inclusion rules.
The archived lock differed only in the project version. All 924 base paths
remained present. There were 215 additions and 184 changed files in the
1,139-path preview. The reviewed workspace was left unchanged.

The isolated version check read 0.1.0-alpha.4. The Python 3.13 cache lacked
a mypy wheel, so the preview used the [verified 3.12.13 build](interfaces.md#python-31213-with-a-newer-sqlite-build)
with a frozen offline dependency set. All 201 tests passed in 19.27 seconds.
The selection combined the 92 interface checks with test_core_publication,
test_core_distribution, test_distribution_checksums, test_release_record,
test_release_claims and test_release_gates. All 374 package files matched
the reviewed development wheel. Kingfisher 2.22.0 passed the source preview,
distribution and private study archives with credential validation disabled.

The preview digest was
`30de5e4a2b7f8d93108ec2a900645644b4ba08e0a626780c8cc6b7cce97595d4`.
The rebuilt package reused an existing version for local verification only.
Never redistribute it or treat it as the published alpha.4. Reconcile against
the actual base before a new release. No stable version switch, signing,
clean integration decision or release approval occurred.
