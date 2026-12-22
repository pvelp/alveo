# Local delivery verification

On 2026-12-12, 44 focused checks passed with zero skips. The wider provider
regression run passed 102 checks, including those 44. Ruff lint and format checks
passed for all six files. Strict mypy passed for the three product modules.
The working tree was based on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.
The exact reviewed files are pinned below. These are local contract and
integration checks on macOS 26.6.2 ARM64, Python 3.13.8, SQLite 3.54.1,
Pydantic 2.14.4, pytest 9.2.0, Ruff 0.17.7 and mypy 2.4.1.
Spec Kit reported 1.5.0. No user project was migrated.

## T006 backlog sync

FR-003-003 and FR-003-005 are covered by 14 [connector contract checks](../../../tests/contracts/test_backlog_sync.py).
The [backlog port](../../../src/alveo/providers/backlog/__init__.py) projects one
owner-selected aggregate to one distinct tracker mirror. The Markdown owner
format is a bounded five-column pipe row with feature ID, priority, status,
reference ID and dependency ID. Each value is one identifier. Tracker fields
use dedicated `alveo-<field>-<value>` labels. Only the selected label is edited.
The test transport exercised Jira Cloud v3 issue keys, GitLab v4 project-scoped
IIDs, scoped GET and conditional PUT requests and exact postimage reads.
The private SQLite journal stores claim and observation hashes without task bodies.

The checks covered duplicate rows, repeated delivery after reopening, changed
preimages, a conditional rejection followed by a fresh preview, denied scope,
stale approval and a lost response. An uncertain result blocked a second write
until the receiver showed the requested label at a changed revision. Independent
review reproduced a grant revoked during preview. Regression checks now cover
revocation between reads, during capability negotiation and after the claim.

The host must supply a trusted policy gateway with qualified conditional writes,
bounded transport, current grants and fixed destinations. There is no assumption
that a particular vendor deployment enforces If-Match. Missing strong revisions
or conditional enforcement block synchronization. No live vendor credentials,
native status transitions, remote service calls or Markdown edits were exercised.

## T007 delivery

FR-003-007, FR-003-008, FR-003-009 and change request 2.1 §9 are covered by
16 [lifecycle checks](../../../tests/integration/test_sdd_lifecycle.py). The
[delivery coordinator](../../../src/alveo/orchestration/sdd_lifecycle.py) uses a
registered project, trusted classification and explicit owner persistence choice.
A temporary project used the repository's installed Codex skills and Spec Kit
template. Tests checked the actual invocation names, project override precedence,
unqualified composition refusal and template drift during approval. Provider
instructions receive an explicit feature and no-persist flag. Implementation
uses the scoped executor. Separate intake, review, architecture, escalation,
release and learning handoffs retain their role and input pins.

The broker fixture supplied synthetic grants, stage results and authored outputs.
The real SQLite journal preserved waiting state, initial pins, approval references,
repair deviation and execution claims. Reopening recovered progress. A missing
clarification held the sequence and an uncertain dispatch prevented a retry.
A traced low-risk repair preserved the owner's constitution and Git ignore rules.
Material or elevated-risk work retained the full sequence. Read-only and trivial
routes required explicit project permission. An unchanged prior evidence file
failed verification. The registered knowledge reader returned the accepted
evidence path and digest and a later edit blocked completion replay.

This exercises dispatch at the trusted broker boundary. The runtime must enforce
the role, request, evidence checks and independent approvals. No model was
authenticated, no Git history was changed and no release was published.
Authenticated stage execution remains under T012.

## T014 provider handoff

FR-003-015 is covered by 14 [migration checks](../../../tests/integration/test_spec_provider_migration.py).
The [migration service](../../../src/alveo/bootstrap/provider_migration.py)
supports a registered Spec Kit project and an owner-staged
`.alveo/specification.json` for the native lightweight provider. This direction
allows preservation of the actual authored files. The reviewed preview checks
the full canonical feature list, existing project links, feature aliases, stable
requirement and task IDs, checkbox state, exact paths and byte digests. The
supported map covers up to 64 features. Missing links, ambiguous IDs and copied
files at another path were refused. Arbitrary dialect conversion and AI-DLC
native intent transfer are outside this handoff.

Only the ALVEO-managed registration is atomically replaced under the bootstrap
lock. A private exact registration backup and the reviewed map survive restart.
The source stays authoritative through preview and backup. A distinct handoff
approval is required. Tests interrupted backup between files and publication on
both sides of the atomic rename. Reopening and retrying completed the transfer
or verified the existing result. Backup corruption, registration replacement,
source edits and target drift blocked stale use. A separately reviewed rollback
restored the original registration bytes and preserved later owner edits.
Services bound to the old registration must refresh their bindings.

## Reproduction

Run from the checkout root in Bash or Zsh.

```sh
export SPECIFY_FEATURE_DIRECTORY=specs/003-canon SPECIFY_FEATURE_NO_PERSIST=1
.specify/scripts/bash/check-prerequisites.sh --json --require-tasks --include-tasks
.specify/tooling/.venv/bin/specify --version
sources=(src/alveo/providers/backlog/__init__.py src/alveo/orchestration/sdd_lifecycle.py src/alveo/bootstrap/provider_migration.py)
checks=(tests/contracts/test_backlog_sync.py tests/integration/test_{sdd_lifecycle,spec_provider_migration}.py)
.venv/bin/pytest -q "${checks[@]}" --tb=short
.venv/bin/pytest -q tests/{contracts/test_{backlog_sync,canonical_ports,speckit_provider},integration/test_{sdd_lifecycle,spec_provider_migration,canonical_adoption,project_manifest_refs,canonical_task_updates},contract/test_alternate_spec_providers}.py --tb=short
.venv/bin/ruff check "${sources[@]}" "${checks[@]}"
.venv/bin/ruff format --check "${sources[@]}" "${checks[@]}"
.venv/bin/mypy "${sources[@]}"
shasum -a 256 "${sources[@]}" "${checks[@]}" specs/003-canon/{spec,plan}.md .specify/templates/spec-template.md .specify/tooling/uv.lock
```

| Reviewed input | SHA-256 |
|---|---|
| Backlog port | `308bd77d606653872784b5ee90b9640f42dacf8f53c3b8960e2523deb1c706f5` |
| Delivery coordinator | `65b2bfb57d306722b9e85eba0db7392410168b010336000b4ca428ee7ac521d1` |
| Provider migration | `d9f22fe14a7377ff0da8c24adb3d50bdcc2bf342e9d00e5eadf7c12d939a7cd5` |
| Connector checks | `f6ef2d01100de371d9df217faa489167ab156bf3b53f23872e7e3a3f68fda6a7` |
| Delivery checks | `876e94dc54f12d419b92a425e1f4a9bfc97eceeff9d6ad2cd036e1d6e55f88a7` |
| Migration checks | `2bddce56a0d0e6cde1910d0fcb2a467a2fbf0e32fc968253691a255c907eeb20` |
| Feature specification | `50203ca318b5d10347824ba345413a54f4a71d83608569091f5bfbefdde41020` |
| Feature plan | `201aaaa6d33b2827f4bca270a8c9a698dcdb211f964adadd06cd4eff4415a108` |
| Specification template | `3945437fc35cd30a5b2bf7beea680337c3516826d3efa5a6b92c4a7eca1ba28e` |
| Tooling lock | `b5b50c744a853ccc21519f422b7373f863c2137455408f0dcb8b11bce0aadc3a` |
