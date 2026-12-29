# Local Core 1.0 qualification, 2026-12-26

This record covers [the selected scope](../../../docs/releases/core-1.md) under
[ADR-099](../../../docs/project/adr.md#adr-099--one-core-distribution-for-individual-projects-teams-and-companies).
The authoritative status is in [the release path](../tasks.md#core-10-release-path).
All examples used synthetic workspaces. No model calls, live project changes,
hosted CI, release approval, publication, participant study or comparative
trial formed part of this verification.

## Source and artifacts

| Input | Exact local identity |
| --- | --- |
| Public main baseline in the local mirror | `181c403759e73d84a1c8e33c27c8f290b60c2f6a` |
| Integration, retaining beta metadata | `d6edae84544bb65a58ca79c7f84dec8f317bfdae` |
| Stable rehearsal | `cbf46c200cf0fab05d78de15dbb71df0ce8bd705` |
| Rehearsal manifest SHA-256 | `3ae283fab1a18c0d633ec841e1ea93084ba64b2b2032fa8018cba811a9329e38` |
| Stable wheel SHA-256 | `08468993e58afccd420d89a677d0f477e5cf59d66bfb2fac53f7e61762b968ab` |
| Stable source archive SHA-256 | `92058f49a85cc8f0abb716c9b4f8a89b47d4b4d2003a80c75a48e0f0e5753309` |
| Public beta.1 wheel SHA-256 | `c20853199bf4000fc0a2e08ff41745a17cb4ce68824e442264a0d67be295af78` |
| Local two-branch bundle SHA-256 | `d3fe3f2dc98bb8c467bd2983c2f88e284f1d012aa543463fa53219adece0455e` |

For T036 only allowlisted source, tests, documentation and fixtures were
reconciled over the public history. Local intake, credentials, personal
project identifiers, private history and stale local release metadata
were excluded. Both refs restored from the incremental bundle in a fresh
copy of the baseline. Git connectivity, whitespace and clean checkout checks
passed. All four public beta inventory entries passed SHA-256 verification.
The local integration build retains the beta version but has different
bytes. Only the public beta wheel was used as the upgrade starting point.

For T034 the temporary stable configuration uses default versioning, no
prerelease type and a one-time release-as of 1.0.0. The draft differs from
integration only in release configuration, version manifest, project metadata
and lockfile. Release Please itself was not run. The local publication code
verified the version, inventory, tag syntax and an ephemeral test signature.
Substituting the destination, package version, revision, inventory digest or
run number failed verification. The workflow tests cover the reviewed PR,
manual dispatch, protected environment and separate publication permissions.
No real tag, approval or signing material was created.

## Core scenarios

The [aggregate receipt](core-1-local.json) covers all 13 named scenarios
on the rehearsal revision. The checkout fingerprint before and after the
run matched. A dedicated locked environment ran
`python scripts/verify_scenarios.py REPORT --profile core` with the pinned
Spec Kit executable available. All 6,312 selected tests passed with no
failures, unexpected skips or partial collection. The 117 predefined
[profile exclusions](../../../src/alveo/quality/profiles.py) receive no
credit in that count. Browser evidence is recorded separately below.

## Package and recovery

- On the restored integration branch, `sh scripts/check_distribution.sh OUT --core`
  passed 153 tests and both installation checks with cached dependencies.
  Ruff checked and verified formatting of 834 files. Mypy checked 356 source
  files on the stable rehearsal.
- On macOS ARM64, Python 3.13.8, SQLite 3.54.1 and uv 0.11.7, the stable
  wheel and source archive both passed `verify_distribution.py smoke` with
  `--core --require-wal`, including standalone operation and uninstall.
  [The upgrade test](../../../tests/acceptance/benchmark_upgrade.py) used
  the two pinned wheels and `--pairs 1`. The two-member team, synthetic
  chat bindings, registration and journal survived the switch and rollback.
  Individual and five-team workspaces reopened. The 15 installed dependency
  versions matched. This was a functional check only.
- On Linux ARM64 and x86-64 under local emulation for x86-64, Docker used
  the pinned uv 0.13.14 image from `scripts/verify_linux_install.sh` without
  networking. Each cache used locked Python dependencies verified against
  their hashes. The stable wheel installed, displayed its version and help,
  and resumed individual and company workspaces. The image's SQLite 3.46.1
  correctly blocked team history writes. The beta-to-stable check also
  stopped at team setup. No WAL check was disabled.

## Operator and company checks

For T037 and T040 the three exact [operator inputs](../../../docs/releases/core-1.md)
were run through the installed command with a review and a second start.
All three previews preserved the empty folders. The individual resumed with
one employee. The development team resumed without dispatch. The agency
reported sales, website and social teams on the same dashboard.

With the installed wheel first on the import path, the following suites
passed 54 cases in total. The browser cases used provisioned Chromium.
Checks included keyboard control, narrow screens, reduced motion, expired
or changed state, session recovery and both README setup examples.

- `tests/test_{business_browser,live_browser,operations_browser}.py`
- `tests/acceptance/test_office_browser.py`
- `tests/integration/test_chat_session.py`
- `tests/acceptance/test_documentation.py`

Run [the quarter check](core_company_quarter.py) with the Python interpreter
of the isolated Core installation. It reconciles 857 synthetic journal records
including a void across five teams. A serialization round trip preserved
all data. A direct alteration of history was rejected. Two daily leads, one
qualification and a sale every other day give the following checks.

| UTC window | Leads | Qualified | Sales | Net cash, EUR | Reported revenue less cost, EUR |
| --- | ---: | ---: | ---: | ---: | ---: |
| 7 days | 14 | 7 | 4 | 134.25 | 59.00 |
| 30 days | 60 | 30 | 15 | 465.00 | 165.00 |
| 90 days | 180 | 90 | 45 | 1,395.00 | 495.00 |

This exercises the calculation layer. It does not demonstrate a concurrent
multi-owner service, real business performance or capacity under load.

## Independent review

T039 covered local authority, data boundaries and artifact preparation.
The fixes and checks include the following.

- Reject swapped workspace journals, restrict detailed business data to an
  explicit report view, reject identifying slugs on new records and retain
  readable, voidable older records.
- Recheck handoffs and withdrawn assignments. Preserve valid links, completed
  missions and accepted fact follow-ups in closed teams without blocking a
  separate active team. Refuse new work in closed teams and keep stale,
  incomplete, foreign or expired evidence invalid.
- Two installed Office tests found a race after confirming a document or
  reply. The native close event could fire after the first hidden DOM
  snapshot. Both cases reproduced with a mutation observer. The preview
  now clears before closing. Rechecks covered approval, cancellation,
  Escape and the existing 19 visibility-sensitive actions. Switching tabs
  is not a general screen lock. Some dialogs such as notes can remain open.
- Independent review confirmed the carry-forward from
  `d4b612d2f6f043cddbfc833045a3102412cf2e61`. Of 1,520 tracked entries,
  only a test message changed on the intermediate pass. The next delta
  shortened the optional client guide from 2,252 to 2,111 bytes and
  refreshed its installer pin. Review confirmed the original approval and
  recovery rules. Rebuilt wheels and source archives were byte-identical.
  The plugin version stayed at 0.1.0. An older cached guide will fail the
  strict identity check. No live plugin upgrade was attempted.
- Kingfisher 2.22.0 passed the full Git history with the existing baseline
  and the distribution without online validation. Trivy 0.75.0 checked
  90 lockfile inventory entries and reported zero vulnerabilities in the
  Core SBOM with its local database dated 2026-12-15. Refresh the database
  for release qualification. No current external security result is implied.

The initial full run found an over-budget client guide and an outdated
three-example test. The corrected company test exercises all five documented
requests and checks isolation between an agency and Wedding Hub. The
test-only change did not alter packaged bytes. Setting PYTHONPATH
to the checkout also affected isolated test launchers. The corrected run
used a dedicated locked installation with no inherited PYTHONPATH. The
focused plugin, update and recovery suites passed all 33 tests. Earlier
partial or failed runs have no pass credit. Counts from different suites
overlap and must not be added.

## Native recovery gate for T038

The integration branch selects stable 1.0.0 while retaining the public
beta version in the manifest, project metadata and lock. The checked
four-file proposal was a local fixture. No bot PR was used for this proof.
Its wheel and source archive were byte-identical to the rehearsal above.

The [upgrade check](../../../scripts/verify_core_upgrade.sh) ran on macOS
ARM64 with the public beta.1 wheel and the reviewed stable files. See the
[local receipt and input digests](core-1-upgrade.json). The clean install
and rollback probes verified the independently supplied build digest.
An incorrect digest stopped both probes. The beta checksum guard also
rejected a substituted file. Independent review confirmed the manifest
check runs before installing either candidate artifact.

The local integration package check passed 153 cases. The focused run
covered 82 distribution, inventory, publication and release-gate tests.
Test counts overlap. These checks complement the earlier full run, which
belongs to the exact rehearsal inputs listed above.

Hosted CI must repeat the checks. For the 1.0.0 release proposal and the
merge build, collect the three installation and three upgrade artifacts
from the same Core candidate run. Require the exact public baseline hash,
candidate wheel hash, successful rollback and unchanged team state. Verify
the journal on native Linux ARM64 and x86-64 before closing T038.

## Final local integration and guide refresh

The [integration receipt](core-1-integration.json) separates two clean revisions
and a disposable version rehearsal. The public baseline is unchanged.

- The Core profile at `b1cf2b94e1e01d1b560f8dd09f9487e2f2390838` passed
  6,314 selected tests and all 13 local journeys. The 117 predefined
  exclusions receive no credit. Collection was complete and the product
  fingerprint was unchanged across the run.
- `1d28d7822c14e4e79febb2d5c13451349aabc929` adds the English and Russian
  guides, a fictional Office screenshot and its documentation assertion.
  A second clone restored this tip from the two-commit bundle. All 25
  documentation and release artifact tests and all 27 focused Office and
  browser tests passed. Each guide resolved 86 local references and decoded
  seven images at 390 and 1440 pixels in a local Markdown rendering.
- The README contributes to package metadata. Rebuilt 1.0.0 fixtures passed
  fresh wheel and source installation on macOS ARM64. The beta.1 upgrade
  preserved the team, resumed both additional modes and rolled back. The
  manifest and distribution digests in the receipt apply to that simulation
  only. Kingfisher checked the changes, branch history and distribution
  offline. Trivy used the previously cached database dated 2026-12-15.
  Native Linux CI, fresh advisory data and the final candidate remain pending.

## Final integration retest, 2026-12-27

The [final local receipt](core-1-final.json) covers the exact integration tip
`1d28d7822c14e4e79febb2d5c13451349aabc929` including the revised guides.
An initial run could not find Spec Kit in the checkout and was interrupted.
It receives no credit. After exposing the pinned executable at its expected
path, the three affected tests passed and the full Core profile passed
6,314 tests across all 13 journeys with identical fingerprints before
and after. The profile excluded 117 cases by design. No selected test skipped.

Another disposable clone simulated the four release metadata edits.
All 143 focused tests passed on version 1.0.0. The wheel, source archive
and constraints matched the earlier guide refresh byte for byte. The two
component inventories differed only by serial number and timestamp.
These counts overlap. Native CI and owner review remain pending under T038
and T035 respectively.

## Remaining release controls

The review is local. Hosted workflow settings, actual Release Please output,
CI on native hosts, publisher provenance, owner review and signature, protected
publication and post-release verification remain separate gates under
[011](../../011-release/tasks.md). T026 and T033 have no measurement credit.
Any new release revision requires fresh matching evidence.

## T042 · Inspect recovery reports offline, 2026-12-27

Use the trusted review checkout and its locked development environment.
Keep the unmodified `core/` directory and the original installation and
upgrade artifacts for each runner together in a fresh physical directory.
Use the runner names `macos-15`, `ubuntu-24.04-arm` and `ubuntu-24.04`.
Each runner needs `installation-<runner>/installation.jsonl` and
`upgrade-<runner>/upgrade.json`. Summaries omit the observations and are
insufficient. Obtain the manifest digest from the independently reviewed
build. Do not recalculate a trusted value from the downloaded directory.

```sh
.venv/bin/python -I scripts/check_core_recovery.py "$reports" --manifest-sha256 "$manifest"
```

All files must be ordinary single-link files. Use the physical directory
name on macOS, for example under `/private/tmp`. The offline matrix checks
the versions pinned by the candidate workflow, the native platform recorded
by each installation, exact package hashes, the frozen upgrade dependency
set, both startup samples, mode resumption, history and rollback. Repeated
observations fail even if package capitalization or numeric spelling changes.
The upgrade probe has no authenticated host or run ID. Confirm the provenance
of all six reports against one hosted run separately before any owner review.

The [installation](recovery/installation-macos-15/installation.jsonl) and
[rollback](recovery/upgrade-macos-15/upgrade.json) are raw receipts for an
isolated repeat with the unsigned rehearsal from the final integration above.
With a copy of that rehearsal's `core/` distribution alongside those two
directories, append `--rehearsal-host macos-15` to the inspection command.
The reviewed manifest was
`a3c69a3cec36df99acc0de9e01e7f3c1a54d77cf886a1d8f51ae9191a69f1251`.
Python 3.13.8, SQLite 3.54.1 and uv 0.11.7 passed this single-host rehearsal.
The matrix correctly rejected the local tool versions. Neither Linux host
is represented here. This establishes no native CI result, release authority,
or performance improvement from a single pair.

The 150-test run included the recovery inspector, stable upgrade gate, local
storage, Core publication and scenario contracts and release artifact acceptance.
The independent review was repeated after correcting tool pins, constraint
identity, unexpected status fields and duplicate measurement handling.
Ruff and strict package typing passed. The frozen distribution is unchanged.
