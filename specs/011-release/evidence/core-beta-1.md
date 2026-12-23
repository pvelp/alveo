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

## T006 · Published beta quick start

Both guides now use the [published Core beta](https://github.com/pvelp/alveo/releases/tag/v0.1.0-beta.1).
On macOS ARM64, a fresh uv tool directory installed the linked wheel with
cached dependencies. The CLI reported `alveo 0.1.0b1`, printed the startup
guide and rendered the Office demo. Both languages passed the installation
example and source archive checks. All 78 local references in each guide
resolved. Offline Chromium decoded all six inline images per language at
390 and 960 pixels without horizontal page overflow. The cover, Balanced
and context illustrations have new filenames and unchanged contents.
