# Integrated acceptance on 2026-12-12

## Local scenarios

A single macOS ARM64 run with Python 3.13.8 and SQLite 3.54.1 passed
**623 checks** in 46.10 seconds across the union of scenarios 5–8 and 12.
The command below uses the [reviewed AI-DLC inputs](../../005-orchestration/evidence/aidlc-upstream-contract.md)
and the [qualification environment](../../../docs/releases/qualification.md).
The first launch from Python standard input failed to start a multiprocessing
child. The module invocation below passed the crash window test and the
whole selection.

```sh
python -m pytest -q --tb=short $(python -c 'from alveo.quality.scenarios import JOURNEYS; print(" ".join(sorted({p for i in [5,6,7,8,12] for p in JOURNEYS[i]})))')
```

| Scenario | Evidence exercised |
|---|---|
| 5 | Team scope in one and multiple repositories, DAG scheduling, budgets, bounded repair, leases, cancellation, crash windows and recovery |
| 6 | Standalone processing with synthetic data, ledger, recurrence, import and report checks |
| 7 | Locked registry, capability boundaries, evaluations, promotion, sanitization and controlled reuse |
| 8 | Query access, provenance, derived views, reconciliation and release claims |
| 12 | AI-DLC 2.12.0, single Spec Kit owner, gated transitions, native validation, private Evolution capture and reviewed transfer |

The CLI validated both valid and invalid plugin manifests on the pinned
Darwin ARM64 release. A separate native required-sections Sensor ran on a
synthetic template. Both invocations exited 0. The incomplete artifact
returned failure and the complete artifact returned success. Neither
approved a human gate. The source audit covers the 33 stage files from
revision `a278ff752ef08068e491adaebd191767e4e203d9`. Native authenticated
agent sessions remain outside this check.

The Evolution check binds the accepted event, admission package, workflow
route, reviewed capture and original Spec Kit references to the same
delivery. Missing capture and changed requirements failed validation.
The three canonical files remained unique and byte-identical.
The transfer tests exercise evaluation and recipient authorization separately.

## Outstanding gates

On 2026-12-13 the owner confirmed that Windows via WSL2 and authenticated
Claude Code runs are unavailable for this verification cycle. Both remain
unverified. The [release requirements](../spec.md) and mandatory checks
remain in effect. Linux container results cannot establish WSL2 support.

The Codex portions of [managed Spec Kit stages](native-sdd.md) and
[Skill activation](../../004-registry/evidence/wheel.md) can be exercised
independently on macOS or Linux. Record their outcomes separately from
Claude. The [manual exchange](../../006-runtimes/evidence/manual-codex.md#operator-decision)
and offline Skill discovery establish neither managed execution nor
cross-provider qualification.

The [native Codex observation](../../006-runtimes/evidence/native-codex.md)
covers the pinned executable on one disposable worker. It does not qualify
managed Spec Kit stage runs or Skill activation on either host. There was
no Claude entitlement, independently approved live campaign, licensed
OpenBot tenant or manual Work client round trip. The
[Compose observation](../../007-sidecar/evidence/openbot-connection.md)
only covers the local service. No live result is inferred from a fixture,
the installed CLI version, a package resource or a skipped check.

See the [installation and image results](installed-distributions.md)
for outstanding platform and distribution checks. No external publication,
release signatures or hosted CI execution were performed.

## Final local collection on 2026-12-13

**2199 passed**, 10 skipped and zero failed in 189.53 seconds.
Ruff 0.17.7 passed lint and format across 399 files. Mypy 2.4.1 checked
192 source files. The generated OpenAPI reference matched the repository.
The integrated run used a new locked all-extras environment, the reviewed
upstream checkout and runtime, and the local Compose startup opt-in.
Provider opt-ins were absent. All skips are confined to live cases.

The [per-file measurements](integrated-journeys.json) bind the current
working copy over `c701f804eca59e4d58c5ab3df12c2571ac9d81fc` by content.
Counts overlap between groups. The final row is the workspace regression.

| Local group | Passing checks |
|---|---|
| 1 | 146 |
| 2 | 129 |
| 3 | 159 |
| 4 | 65 |
| 5 | 286 |
| 6 | 39 |
| 7 | 146 |
| 8 | 65 |
| 9 | 134 |
| 10 | 417 |
| 11 | 42 |
| 12 | 99 |
| 13 | 352 |

The six paired synthetic tasks reproduced the [retained context report](../../008-knowledge/evidence/context-benchmark.json).
Median initial context fell by 46.82% against the approved deduplicated full-text
baseline under the same access rules and budget. Each pair preserved required
constraints and valid citations. No model was called for these six comparisons.
Provider charges and actual token savings remain unknown.

The [clean macOS installations](macos-installations.jsonl) checked both
the wheel and source archive with uv 0.11.7, CPython 3.13.8 and SQLite 3.54.1.
The wheel and sdist match the [Linux results](installed-distributions.md#runtime-image).
All archived product files matched the workspace. Neither archive contained
the Git directory, private .env or local master brief.

```text
85a5acac332caffc82fa4180b8ec56c03080361e999f7c7c9b47397202141981  candidate before and after
4245ef40e64358b01351a177a61c828332f7f095b4b75bfa656694b05d2348de  integrated-journeys.json
5fd7d8337372986f8e81fab3eb3e176a56e7721a154eca4733d780fa0a548faa  macos-installations.jsonl
96aedd68f68a4a1ee2067464933cf50b5d07afb33b0688ecdc5f8a2fd221499b  alveo_cli-0.1.0.dev0-py3-none-any.whl
ee81e7b8931a9e8c3fc3c79a828b324b21ee870f577b959bbbe5be82501c48a8  alveo_cli-0.1.0.dev0.tar.gz
ab1faa10410401bd2ee374e6423896197d858486672890e117e0e29a3808a53a  constraints.txt
44197f832f14e0c138e8ec59a57269742e3d51c21a44509fd5047945295b98cb  sbom.cdx.json
cdb91828415257fdf29fa8dea86981819a71a962376c2e09668e07b4cdd8fd4c  sidecar-requirements.txt
```

## Additional macOS interpreter

On 2026-12-13, the [same five installation suites](installed-distributions.md)
passed 27 cases in 27.71 seconds on ARM64 using uv 0.13.14 and managed
Python 3.12.13 with SQLite 3.53.1. An earlier installation of the same
Python version had SQLite 3.50.4 and failed the WAL requirement. The first
offline attempt also lacked index metadata. A fresh interpreter and an
isolated cache populated with the pinned wheels and hash-checked
requirements resolved these prerequisites. The temporary launcher
created in the user's bin directory was removed after target verification.

The [two installed artifacts](macos-python312.jsonl) match the hashes
above. All 262 ALVEO package files matched source bytes. Gitleaks 8.30.0
and Trivy 0.75.0 on the generated Python SBOM reported zero matches for
the macOS distribution without OCI. CycloneDX export is experimental
and a third-party SBOM can omit findings. The independent
[image scan](installed-distributions.md#runtime-image) remains blocking.

## Additional observations on 2026-12-13

The owner subsequently accepted the [manual Codex exchange](../../006-runtimes/evidence/manual-codex.md#operator-decision).
This separate observation covers the portable text input and the actual
returned file on the same wheel. The journal import remains pending
independent review. The previous report's skipped profile stays unchanged.
The full independent campaign, WSL2 and licensed deployment are unavailable.
The [Spec Kit checks](native-sdd.md) exercise native initialization and
concurrent features on both integrations. The [Codex Skill check](../../004-registry/evidence/wheel.md#codex-app-server-discovery-on-2026-12-13)
exercises native host discovery and withdrawal without model use.
See the [WSL2 procedure](../../001-platform/evidence/clean-install.md#wsl2-evidence-collection)
for the remaining platform proof.

## Integrated verification after the manual transport decision

The [updated local collection](manual-followup.json) on 2026-12-13 passed 2207 cases,
skipped 10 and failed zero in 139.83 seconds. All 13 local groups passed.
The skipped checks cover the eight independent campaign observations, the
separately opted-in native Codex invocation and the licensed OpenBot deployment.
The owner-selected manual exchange above was a separate run. No live
campaign result was inferred from a local check or the operator decision.

The first development collection changed during execution and was rejected.
A clean run before the Spec Kit checkbox update and the final run after
it had the same collection and per-file outcomes. Each stayed stable from
start to finish. Both used the same lock, native AI-DLC inputs, Compose
startup and offline Codex discovery check. Ruff covered 402 files, mypy
covered 192 and the generated OpenAPI matched. All task links resolved.

The fresh pre-checkoff wheel and sdist matched the [Linux hashes](installed-distributions.md#runtime-image).
Both installed and uninstalled on macOS and reproduced the prior
[smoke receipts](macos-installations.jsonl) byte for byte. Gitleaks and
the Python SBOM scan reported zero matches for this macOS distribution.
This does not resolve the image findings or establish release eligibility.

The check rejects incomplete evidence before testing, leaves absent
observations unverified and reports malformed submissions without echoing
private JSON fields. The focused live verifier redacts failures on re-read.
An optimized interpreter now refuses the offline Skill probe before launch.

```text
94e1196a904bc53b0c8734aef8bd23d07bfd4d439609e241caa090a0703d390e  candidate before checkoff
bd5abdd2b13d3e5b94b5353548a00490810954649996e9ab77e7d5efb90db0b8  final candidate
845fca13706f0382a81c7e7b5297bb4fc63796d79614c712cdba6a71ea8e6a2a  manual-followup.json
f9a6be819a7be2a2ff1a10594b3223d030043e3711fb64bd5f8840fd158dad58  test collection and outcomes
f2731e4d48e23caaa9d7010220951d6e181c714b42740f204fdb5c4dbcd51784  macOS SBOM
```
