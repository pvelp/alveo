# T017 · Professional profiles and current assignment authority

[FR-004-017 and SC-004-005](../spec.md) · [Plan](../plan.md) ·
[Earlier packaged-role evidence](workspace-employees.md)

On 2026-12-12 **124 tests** passed with synthetic project and Workspace
fixtures. Initially the existing declaration rejected the optional
`professional` field. The new fixtures exercise one profile in two projects
with separate assignments and runtimes. They verify immutable revisions,
preserved instruction files, unchanged packaged prohibitions, direct
selection, legacy teams and exact Skill selection. A local owner can repeat
`--skill studio/inspect@2.0.0` on `workspace show studio --project site`.
An unavailable Skill revision, a tie and a reviewer who authored the work
produce separate diagnostics. This checks declared competence. A Skill
still needs its own lock and grant before use.

The reviewed Workspace declaration names the professional source. It adds
plain-text instructions, quality criteria and exact Skill references to the
packaged role. Optional experience references identify the approval date,
source, digest and applicability. The effective role digest and employee
history pin the owner's selection. Conflicting Skill versions or instructions
that repeat a normalized role prohibition block binding. Semantic conflicts
in free-form wording still require owner review.

The coordinator supplies trusted author and reviewer assignments. The
separation check only verifies current assignments and distinct employee
identities. It cannot authorize review, establish the reviewer's role or
grant cross-project access. An employee can read or export only its own
professional declaration to the local caller with matching live disclosure
policy. The projection omits experience, other assignments and project
history. Owner export of an entire Workspace remains a separate operation.

A synthetic withdrawal denied both reads and exports through the original
assignment while the second project retained access. Reinstatement could
not replay the old grant. Independent review prompted an additional check
for a changed professional revision followed by a rollback. Neither step
restored access under the earlier grant. A stale reviewer originally produced
a store error. The coordinator now returns an explicit denial.

## Reproduce

macOS 26.6.2 ARM64, CPython 3.13.8, SQLite 3.54.1, Pydantic 2.14.4,
pytest 9.2.0. Ruff 0.17.7 lint and format and strict mypy 2.4.1 passed on
the affected modules. Working tree on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.

```sh
.venv/bin/pytest -q tests/integration/test_{employee_profiles,workspace_employees,workspace_binding,workspace_context}.py \
  tests/integration/runtimes/test_{exchange,task_packet}.py tests/contracts/test_role_team_schema.py --tb=short
shasum -a 256 specs/004-registry/{spec,plan}.md \
  src/alveo/{bootstrap/{workspace,_workspace_store},cli/workspace,config/{models,workspace},context/resolver,registry/employees,domain/roles,security/network}.py \
  tests/integration/test_{employee_profiles,workspace_employees,workspace_binding,workspace_context}.py \
  tests/integration/runtimes/test_{exchange,task_packet}.py tests/contracts/test_role_team_schema.py uv.lock | shasum -a 256
# 7e5266ca42d670fffd33789960420987fc5db37568fbfecdd4aeb13307196ebe
```
