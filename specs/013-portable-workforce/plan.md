# Portable workforce implementation

Follow the [constitution](../../.specify/memory/constitution.md), [ADR-068](../../docs/project/adr.md#adr-068--portable-workforce-and-workflow-reuse) and existing ADR-036–038, 041, 052, 055, 066 and 067. Preserve public schemas and outstanding grants. A materially different authority or incompatible contract requires owner review first.

## Parallel work

- T001 and T005 share the code proposal boundary in `providers/runtimes`. Reuse scope, prompt and patch validation. T004 uses these files after T001. Review findings remain untrusted data.
- T002 and T003 use the existing delegation and chat context mechanisms. T008 shares journal observations. T006 builds on staffing and the selection from T002.
- T007 extends the existing advisor independently of dispatch. T009 uses the built-in catalog and bootstrap template selection independently of other tracks.
- Check integration across tracks including unknown delivery, changed plans, installed package resources and multiple project types. Retain the existing fallback paths where supported. No second backlog or workflow engine.

## Verification

Write failing local tests first. Exercise synthetic projects and trusted fixture data only. Review diffs, lint, type-check, rerun affected tests and record exact inputs and limits before checking tasks. No real host activity or installation. Separate local proof from release qualification.
