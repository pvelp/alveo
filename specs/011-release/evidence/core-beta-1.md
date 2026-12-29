# Core 0.1.0-beta.1 preparation

[Canonical tasks](../tasks.md) · [Publication procedure](../../../docs/releases/publishing.md)

## T024 · Integration

The owner froze feature work after 030 and authorized an integration merge
after successful CI and review. A clean checkout started at public alpha.4
`97e6e76f91a156f8b9891c507d256c02b8953782`. Local private Git history,
project journals, personal trial inputs and signing material stayed out.
The release manifest, changelog and current package version stayed on the
public baseline. The integration requested `Release-As: 0.1.0-beta.1`.

[PR 11](https://github.com/pvelp/alveo/pull/11) changed 641 files.
Independent review identified two provisioned Docker cases whose default
skips would block Core. ADR-045 applies only to their exact execution IDs.
The neighboring checks remain mandatory. All four passed with the local
pinned Docker image. The no-Docker collection had no unexpected skip marks.
CodeQL flagged a test that copied an authority fixture. The test now builds
an explicit synthetic denied policy. Hosted Python and Actions analyses
reported zero findings on the final merge preview. Linux also exposed
ANSI formatting inside a CLI flag. The test checks the actual plain help
text. The two longest qualification jobs now allow 35 minutes.

The reviewer inspected the follow-up changes and recommended merging on
green. Local macOS ARM64, Python 3.13.8 checks included 301 security tests,
the CLI help test, 35 release and scenario contract checks, Ruff, mypy and
Kingfisher 2.22.0 staged and history scans. The full hosted
[branch](https://github.com/pvelp/alveo/actions/runs/51150244478) and
[PR](https://github.com/pvelp/alveo/actions/runs/51150260564) runs each passed
11 required checks on `569f24567211c2e6ce6491e2e6368fc7849b5a51`.
The two macOS Python 3.13 jobs required a retry for runner capacity.
Linux ARM64 Python 3.13 recorded 5,433 passes and 96 skips in Verify.
Release hosts were outside the selected profile.
The squash merge `ece26f9b07472803f9ac9da7002c654c2fd90261` has the same
Git tree `1faac9b6e08ac6ffcf059114c69e184f20dafb21` as the reviewed head.

## T025 · Proposal

[Release Please](https://github.com/pvelp/alveo/actions/runs/51166330627)
generated [PR 12](https://github.com/pvelp/alveo/pull/12/files). At
`59d0d1ab938618334ef30de72b1e789f9ff5d255` the diff changes only the
changelog, manifest, project metadata and ALVEO's own lockfile version.
The local candidate passed 100 publication, public surface, schema, secret
policy and documentation checks including offline installs with uv 0.11.7.
The integration tree's rehearsal of the version transition installed both
Core formats on macOS ARM64 and verified the private ledger and workspace.

The bot-triggered PR run required action. Following the release procedure,
the operator workflows were dispatched explicitly on the normalized head.
The [rehearsal build](https://github.com/pvelp/alveo/actions/runs/51166546932)
produced exactly five files. The reviewed SHA-256 of SHA256SUMS was
`0057d8c733e46694d98d6554445a8aeda6ec0a03e2182c78a660a413c41ac501`.
The local inventory check and Kingfisher distribution scan passed.
All 395 package files in the wheel and all source files in the 415-file
source archive matched the proposal. Generated PKG-INFO was excluded from
the source byte comparison. The rehearsal is ineligible for publication.

The Core rehearsal completed on the proposed revision. The full Core
collection passed 5,432 checks across all 13 local journeys. It excluded
97 environment-specific cases under the Core profile. Both the wheel and
source archive installed on macOS ARM64, Ubuntu x86-64 and Ubuntu ARM64.
All six receipts reported `alveo 0.1.0b1` and matched the downloaded
artifact hashes. SQLite version safety, definition authoring, project
references, scoped commands, standalone ledger and workspace portability
passed in all six. GitHub retried the macOS installation after the first
job expired waiting for a runner.

[Verify on the release branch](https://github.com/pvelp/alveo/actions/runs/51166540602)
passed all 11 required jobs, including the macOS Python 3.13 retry.
The optional release-host job was outside this rehearsal. Both workflows
ran on the exact head above. The four paths and base were checked again
before marking the proposal ready for owner review. The separate
[main integration run](https://github.com/pvelp/alveo/actions/runs/51166330261)
does not qualify a release merge. T026 still requires the owner's review
and a distinct post-merge build and decision.

## Guide verification

The updated guides and their illustrations are a separate documentation
change based on the integrated tree. They do not change the proposal.
The local suite passed 100 publication, public surface, schema, secret
policy and documentation checks. All 77 local links in each language
resolved. The cover and Office preview fit both 390 and 960 pixel layouts.
The SVGs use only internal references. Kingfisher 2.22.0 passed on the
staged guide changes and reachable public history.

## T025 · Refreshed proposal after T027

The [feature selection fix](beta-resume.md) supersedes the first rehearsal.
[PR 14](https://github.com/pvelp/alveo/pull/14) passed all 11 required jobs
on the [branch](https://github.com/pvelp/alveo/actions/runs/51284293440)
and [merge preview](https://github.com/pvelp/alveo/actions/runs/51284450800).
GitHub retried macOS jobs that expired before acquiring runners.
The squash merge `08fd2a76c97c26d3d4cee9f3bc5bc6eed6a59e49` matched the
reviewed tree at `9783a09a356b61cd37a72ac72d8801cec3c21872`.
[Release Please](https://github.com/pvelp/alveo/actions/runs/51305634877)
updated [PR 12](https://github.com/pvelp/alveo/pull/12/files) to
`17207850450ecfa48d7f2860d9654c4f262859db`. It includes the fix in the
changelog, proposes `0.1.0-beta.1` in the manifest and changes only
ALVEO's own version to `0.1.0b1` in pyproject.toml and uv.lock.

Local macOS ARM64 verification of the new head passed the offline lock
check and 114 packaging, contract, documentation and regression tests.
The [Core rehearsal](https://github.com/pvelp/alveo/actions/runs/51305802629)
produced the five expected files. The SHA-256 of SHA256SUMS was
`27889ce1230d8ff874fbd4b566043e26037e18fa8bd49d65a63fd8a45a644a27`.
The GitHub archive digest, local inventory and Kingfisher checks passed.
All 395 wheel package files and all 414 source archive files other than
generated PKG-INFO matched the reviewed revision byte for byte. Both
formats installed in disposable local uv environments and reported
`alveo 0.1.0b1`. The Core report covered all 13 local journeys with
5,436 passes and 97 explicit environment exclusions.

### Timing observation

The first [PR macOS 3.13 run](https://github.com/pvelp/alveo/actions/runs/51305721082/job/158492437406)
recorded two GETs and no POST in
`test_stalled_listener_times_out_without_replaying_post`. The test's
100 ms timeout also covers the recipient check. A disposable listener
delaying that check by 200 ms reproduced the trace before dispatch.
With a prompt identity response and delayed receipt, the same timeout
allowed exactly one POST. With the normal five-second timeout and a
200 ms identity delay, delivery succeeded once. The CI trace cannot
establish which phase timed out. All 48 Desktop contract checks passed
locally and the unchanged case passed 20 separate runs. No live agent
was involved. No test threshold, assertion or runtime code was changed.

### Final rehearsal results

The [unchanged macOS retry](https://github.com/pvelp/alveo/actions/runs/51305721082/job/158518410258)
passed 5,436 tests with 97 environment exclusions. The remaining retries
covered only macOS jobs cancelled before runner acquisition.
[Main](https://github.com/pvelp/alveo/actions/runs/51305634825),
[PR 12](https://github.com/pvelp/alveo/actions/runs/51305721082) and
[release branch](https://github.com/pvelp/alveo/actions/runs/51305797426)
each passed all 11 required Verify jobs. Protected release hosts were
outside scope. All five Core rehearsal jobs passed. The six installation
reports matched both package hashes on macOS ARM64, Ubuntu ARM64 and
Ubuntu x86-64. All six passed SQLite safety and workspace checks.

The final proposal still had the same four paths, base and head. T026
remains open for personal owner approval, merge, fresh qualification
on main, independent review, a signed decision and protected deployment.
The branch rehearsal cannot publish. PyPI remains deferred.

## T026 · Qualification on main

The [owner's review](https://github.com/pvelp/alveo/pull/12#pullrequestreview-6478706288)
approved `17207850450ecfa48d7f2860d9654c4f262859db`.
[PR 12](https://github.com/pvelp/alveo/pull/12) merged as
`b9e38bca27df2e3ad937016948ae810d384f2cc8` on 2026-12-23 UTC. The proposal
and merge have the same tree `0cfda4ff0aa09ed4e572990006d181499cb0fcf1`.
Independent review confirmed the proposal and its exact approval.
[Verify](https://github.com/pvelp/alveo/actions/runs/51326232261) passed
all 11 required jobs on the merge revision.

The [Core candidate](https://github.com/pvelp/alveo/actions/runs/51326232248)
is a separate build. Its SHA-256 of SHA256SUMS is
`f93ad47d89556546143e3033a5c60cc3ac2d8fd9353f21ce7206a9380a283b0b`.
The 13-journey report matched the source fingerprint with 5,436 passes
and 97 explicit Core exclusions. Both Linux hosts passed both installs.
On macOS ARM64 the local check used the existing Python 3.13.8 development
environment with the merge source first on the import path. The offline uv
cache lacked mypy and cffi wheels for a fresh development environment.
All 301 security tests passed. The two distributions installed with uv
in separate temporary tool directories and reported `alveo 0.1.0b1`.
Kingfisher passed the local inventory. The hosted Trivy report recorded
zero Python dependency findings in the supplied SBOM.

The [hosted macOS install](https://github.com/pvelp/alveo/actions/runs/51326232248/job/158597002168)
passed after three attempts expired waiting for runner capacity.
The successful run reused the original build. All six hosted receipts
matched the two distribution hashes. The GitHub archive digests and their
extracted contents matched for Core, the scenario report and all three
installation reports. All six candidate jobs passed, including
[provenance](https://github.com/pvelp/alveo/actions/runs/51326232248/job/158598169048).
GitHub CLI verified all five files against the expected repository,
Core workflow, hosted runner, main ref and full merge revision. The
verified SLSA statements matched all five file hashes and attempt four
of run `51326232248`.

The independent reviewer checked 19 artifacts, eight required checks,
the installation receipts and the five attested files. The reviewed
plan SHA-256 was `df6d8c6329ed829ad211c1f1e530e18d3a0901bd11962f938b89528492303525`.
The private release audit independently reproduced the reviewer's
prepared record SHA-256 `6ffa4f29243e88500493f517b50771f79729953e6a002635f26383d727349371`
with no waivers. This record covers GitHub Core only. It grants no
publication authority.

## T026 · GitHub publication

The owner signed the exact GitHub decision for build `51326232248`.
The local ticket verifier checked the signed intent against the reviewed
record, the plan, the registered checkout and the package inventory.
On 2026-12-23 UTC the [publication workflow](https://github.com/pvelp/alveo/actions/runs/51342200966)
verified the prior review, revision, owner signature and provenance.
The owner approved the protected GitHub deployment. The GitHub publisher,
public installation check and Release Please finalization all succeeded
in the first run. The PyPI job was skipped.

[ALVEO Core v0.1.0-beta.1](https://github.com/pvelp/alveo/releases/tag/v0.1.0-beta.1)
was published as a GitHub prerelease at 2026-12-23 13:21:50 UTC. The public
tag resolved to the approved merge revision. The downloaded wheel, source
archive, constraints, CycloneDX SBOM and SHA256SUMS matched the signed
inventory byte for byte. The public SHA256SUMS digest matched the reviewed
digest above.

On macOS ARM64, a fresh temporary uv tool directory installed the public
wheel with the downloaded constraints and offline dependencies. All 395
installed package files matched the wheel. The CLI reported `alveo 0.1.0b1`,
the chat guide included plan approval, the frontend web practice granted
no permissions and the demo Office produced a nonempty HTML file.
No existing CLI installation was changed. This completes T026 for GitHub
Core only. T019 remains independent.

## T006 · Published beta quick start

Both guides now use the [published Core beta](https://github.com/pvelp/alveo/releases/tag/v0.1.0-beta.1).
On macOS ARM64, a fresh uv tool directory installed the linked wheel with
cached dependencies. The CLI reported `alveo 0.1.0b1`, printed the startup
guide and rendered the Office demo. Both languages passed the installation
example and source archive checks. All 78 local references in each guide
resolved. Offline Chromium decoded all six inline images per language at
390 and 960 pixels without horizontal page overflow. The cover, Balanced
and context illustrations have new filenames and unchanged contents.
