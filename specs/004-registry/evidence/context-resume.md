# Restoring frozen task context

The Spec Kit package preview and the durable scheduler use the same frozen inputs.
The package includes the active Skill and Power revision, dependency identities and
content digests from the registry of the selected project registration and journal.
A project with no registry history keeps its existing package representation. After
the first install a fresh package review is required. The optional `obligations` and
`unresolved` fields accept lists of distinct project-relative document paths.
The journal retains paths and hashes. Document bodies stay at their sources.

The integration tests reopened the scheduler after package admission, recovered the
policy, criteria, obligation and unresolved references, and detected changes to the
constitution, feature specification and an open question. The CLI refused a stale
package. Different registrations and stores kept their own pins. Editing the projected
Power lock blocked revalidation.

The private promotion test used the installed review Skill 1.0.0 digest as the baseline
for version 2.0.0. Review, evaluation on synthetic cases, human approval and private
release each used an independent Ed25519 signer. The frozen package remained current
on the original Skill and Power generation. Selecting a different registry generation
requires a new review. Cross-project learning transfer belongs to 009/T005.

Before the fix a leased package could start after the registry revoked its Power's
Skill dependency. The test now observes a denied start after reopening the journal.
A second regression test attempts a competing project lock at the actual scheduler
append. The final freshness check and durable start share the registry writer's lock.
Independent review covered project binding, scheduler serialization and tests.
Runtime authorization and Skill activation remain separate gates.

## Verification

On 2026-12-12, all 86 selected tests passed on macOS ARM64, Python 3.13.8,
SQLite 3.54.1 and uv 0.11.7. Ruff lint and format checks and mypy passed.

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q -rs \
  tests/integration/test_context_resume.py tests/orchestration/test_package_staleness.py \
  tests/integration/test_request_registry_binding.py tests/orchestration/test_restore_and_ownership.py \
  tests/orchestration/test_effect_crash_windows.py tests/orchestration/test_leases_and_cancel.py \
  tests/integration/test_learning_promotion.py

shasum -a 256 specs/004-registry/spec.md src/alveo/context/registry.py \
  src/alveo/orchestration/{runs,packages,scheduler}.py tests/integration/test_context_resume.py \
  tests/integration/test_learning_promotion.py | shasum -a 256
# b720f92765fffa2cffc2d26e7437c7a580232d3c1df985b76914103fe989167a
```
