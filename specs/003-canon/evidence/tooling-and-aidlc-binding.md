# Spec Kit tooling and AI-DLC binding evidence

## T015 — Canonical CLI and Spec Kit tooling

`project references` and `project context` export the same feature paths and SHA-256
digests from a custom feature directory. The contract test compares all original files
after export and checks that the responses omit authored bodies.

`project speckit-capabilities` inventories stage files and optional extension declarations
under the pinned Spec Kit 1.5.0 profile. Tests cover disabled and conditional hooks, unknown
events, a legacy profile and duplicate configuration keys. A declared hook receives no
dispatch authority. An approval decision for an exact, pinned executable hook remains
unverified.

The local protocol test launches the pinned `specify mcp` stdio server with its working
directory set to a disposable project. The official MCP client negotiates the session,
discovers the three read operations in the ALVEO inventory and uses the typed artifact
list operation. The client also confirms that workflow execution is absent from the
advertised tools and that the generic command tool is outside the ALVEO inventory. This
receipt covers local protocol behavior.
[Spec Kit 1.5.0](https://github.com/github/spec-kit/releases/tag/v1.5.0)

## T016 — AI-DLC binding and native state preview

`workflow bind` takes an existing Spec Kit feature and task ID, uses the scoped checkout
and registration checks, and lists stage refs and task IDs with the pinned method revision.
Tests preserve the original CRLF task file and every other project file. The projection
retains Spec Kit as the owner of the authored artifacts and ALVEO as checkpoint owner.

The native state reader checks the version 8 format from AI-DLC 2.12.0. It reports an
overlapping running workflow, unmapped stages and unit-level progress, unsupported statuses
and evidence gaps. Tests use unchanged upstream fixtures for a completed run and an active
Construction run with separate units. A change to the original requirement invalidates
an already held binding. The comparator tests exercise missing or changed approval and check
pins using controlled evidence inputs. A native state snapshot carries no verified approval
or check evidence. Full workspace export validation and independently verified migration
parity remain open.
[Pinned state format](https://github.com/awslabs/aidlc-workflows/blob/a278ff752ef08068e491adaebd191767e4e203d9/docs/guide/10-state-and-audit.md) ·
[Fixture source](https://github.com/awslabs/aidlc-workflows/tree/a278ff752ef08068e491adaebd191767e4e203d9/tests/fixtures) ·
[MIT-0 license](https://github.com/awslabs/aidlc-workflows/blob/a278ff752ef08068e491adaebd191767e4e203d9/LICENSE)

## Reproduce the checks

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q \
  tests/contracts/test_canonical_cli.py \
  tests/contracts/test_speckit_extension_boundary.py \
  tests/integration/test_aidlc_spec_kit_authority.py
```

The protocol case requires the pinned [Spec Kit environment](../../../.specify/tooling/README.md).

On 2026-12-12, the focused suite passed 19 tests. The full suite with local loopback
available passed 1,056 tests without skips on macOS ARM64, CPython 3.13.8, SQLite
3.54.1 and uv 0.11.7. Ruff lint, Ruff format, strict mypy and the Sidecar schema check
passed. The base revision was `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.
The SHA-256 below identifies the changed source, tests and fixture bytes in the verified
worktree.

```sh
shasum -a 256 \
  src/alveo/cli/__init__.py src/alveo/cli/workflows.py \
  src/alveo/providers/specs/aidlc_bridge.py src/alveo/providers/specs/speckit_tooling.py \
  tests/contracts/test_canonical_cli.py tests/contracts/test_speckit_extension_boundary.py \
  tests/fixtures/aidlc/state-completed.md tests/fixtures/aidlc/state-construction.md \
  tests/integration/test_aidlc_spec_kit_authority.py | shasum -a 256
# bd0f282a680aaaa6a8833c7dcc23b9eccf9f8bc16820890ea3aae295a75ffb15
```

## Subsequent verification

The [dispatch checks](local-provider-dispatch.md) cover explicit local hook
approval, all three read tools and scoped single-unit workspace parity.
A native migration still requires separate owner approval and recovery.
