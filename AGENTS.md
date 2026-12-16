# ALVEO repository instructions

Start with the [Spec Kit project index](docs/project/index.md) and
[constitution](.specify/memory/constitution.md). The master brief is local intake provenance.
Use the active feature's `spec.md`, `plan.md`, `tasks.md` and linked decisions during implementation.
Use Superpowers for engineering checks within those files. Write changes and check off proof in
the canonical feature, and record product-wide architectural decisions in the project ADR.

Use the [pinned Spec Kit toolchain](.specify/tooling/README.md). Invoke installed Spec Kit skills
from Codex. For scripts, bind `SPECIFY_FEATURE_DIRECTORY` explicitly and use
`SPECIFY_FEATURE_NO_PERSIST=1` in parallel work.

Choose descriptive branch names without `codex` anywhere in the name.

Keep product code, schemas, CLI and public documentation in English. Preserve user-owned artifacts.
Product and external effects are governed by the constitution and approved feature plans.
