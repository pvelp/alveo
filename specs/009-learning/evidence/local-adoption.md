# Local adoption of a reviewed Skill or Power

[T005 and T007](../tasks.md) cover [FR-009-005 and FR-009-007](../spec.md).
The working tree was tested on 2026-12-12 over base
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc` on macOS ARM64 with CPython 3.13.8,
SQLite 3.54.1, uv 0.11.7, cryptography 51.0.1 and pytest 9.2.0.

## Scope of verification

The initial Docker multiarch candidate was held for unknown vocabulary. The first
Power proposal failed at its structured dependency field. A separate failing
test exposed a target signer aliasing a source authority. The passing suite
uses synthetic registrations, local signed packages, a real task journal, real
Ed25519 signatures and repeated offline evaluation observations.

- **SC-009-005** — An independent project receives a reviewed procedure through
  the owner coordinator. Its synthetic manifest check previously accepted a
  single-platform image. Applying the two reviewed steps rejects that image and
  accepts an image covering both required architectures. The adopter receives
  no candidate receipt, private source data, registration path or task references.
  A leaked project name blocks intake and review. A healthy monitor retains the
  pin. Source revocation, rollback, changed rights, changed target authority and
  registry revocation block subsequent resolution. The source lock stays intact.
  Adoption rejects an alias of the source directory, the original writer acting
  as adopter and either authority changing during dependency verification.
  The rotation tests confirm that rejection leaves no target journal.
- **SC-009-007** — A Power adds an exact required Skill. Missing dependency
  coverage, omitted pins, permission requests, baseline regression and expired
  approval cannot produce a release. The adopter must already have the exact
  dependency. Selection replay preserves both projects' existing registry
  generations. Revoking the adopted dependency blocks further resolution.

These are service-level fixture checks. The trusted local coordinator needs live
access to both registrations and owner stores at resolution. An adoption pin
confers no publication or executable rights. The fixtures do not run Docker,
a model or an external runtime. They verify denial at the next resolution,
without attempting to interrupt a running process or recall previously read text.

## Owner CLI

The [adoption guide](../../../docs/cli-guide.md#adopt-a-reviewed-skill-or-power-in-another-project)
documents the two authority digests and the exact message and signature formats.
The CLI test promotes a real local fixture and verifies that the preview hides
the source path and receipt. Unapproved lookup, one missing signature, a repeated
signer and a changed owner document fail. An identical approved retry succeeds,
and lookup returns only the reviewed procedure with empty permissions.

## Reproduction

The following selection passed 84 tests. Ruff lint and format checks passed for
the scoped Python files. Strict mypy passed for the learning package and
registry revocation module.

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q \
  tests/integration/test_learning*.py tests/integration/test_evolution_power_reuse.py \
  tests/contract/test_learning_evals.py tests/integration/test_locked_skill_lifecycle.py \
  tests/integration/test_adopt_procedure.py
```

SHA-256 of the scoped working files at verification time follows. The release
record must still identify the final integrated revision.

```text
78c460d5e82a90dfd2ab2afab1f30f565fbf85262fa89b34c57cc47f762ec8ba  src/alveo/learning/resolution.py
102640df9734c245e81a3f78b84b2cef663357be6d19a29d4f534281eac16106  src/alveo/learning/promotion.py
d9f3cb20fe30fcba20ecf534584f18ad925de0760897be6b0c42e4a58bb6d868  src/alveo/learning/sanitize.py
b1e6df3589242ea85551bcc2a104b0d0a3e0018740d035fb23dfbc3f97e04c04  src/alveo/registry/revocation.py
dfc56a47b290e70ca24d4f22d3e4cd2e875db489041364f31e0267095f39187d  tests/integration/test_learning_transfer.py
87ecf6e1d9fbbeffa858039ac3084d26c843934d2bf2332b56bfc3d433a06b22  tests/integration/test_evolution_power_reuse.py
62bea78d009c6a821df3d2ffe06579156416c6ac1cc8e96d9fd787d65a20dc5d  specs/009-learning/spec.md
2afedbba35defddf3f48f92f55c7c491b547842fc44144fabfb6b6d04357019b  src/alveo/learning/evaluate.py
68f9094fa03c5b0ef8fae4685c26e6a22faaabb043a95f8edd3d986a0f13f814  src/alveo/cli/skills.py
7f65fa5d3e8d695385f48d0856a02fe5666d48ee412b1bdbcae3f332510eb291  tests/integration/test_adopt_procedure.py
a392b35350c4941ea696e3df0bc2a4f2eaac6d4ea0a435b5787f2b256352aff9  tests/integration/test_learning_promotion.py
```
