# Worker context assembly

On 2026-12-12, 63 focused tests passed locally on macOS ARM64 under Python 3.13.
The verification used the real local registration, coordinator event store, lease,
authority evaluator, package compiler and locked registry. Ruff, formatting and
strict typing passed on the changed modules. Independent review covered the
policy layers, lease validation, role and resource pins, budget and receipt.

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q -rs \
  tests/integration/test_context_assembly.py tests/integration/test_context_resume.py \
  tests/integration/test_locked_skill_lifecycle.py tests/orchestration/test_leases_and_cancel.py \
  tests/integration/test_request_registry_binding.py tests/orchestration/test_package_staleness.py
```

The coordinator constructs `ContextAssembler` using its durable scheduler, authenticated
executor, trusted policy resolver and clock. The policy resolver must independently
select the reviewed role, package and lease generation using `context_scope`. Each
snapshot requires an unconditional permit from all six layers. A missing layer,
explicit denial, pending approval, outstanding gate, different role or expired lease
blocked requests. A test exposed a cancellation during package verification. The
scheduler now checks current lease state on both sides of that operation.

`assemble` returns the task digest and selected references for its Spec Kit feature,
constitution, requirements, plan, reviewed policy, criteria and outstanding obligations.
Raw task text cannot introduce authority. The UTF-8 byte budget covers the serialized
snapshot. A compact snapshot retains the full role digest and mandatory constraints.
An insufficient budget blocks the operation. Only `receipt()` is intended for logging.
It contains identifiers, digests and byte count. The tests inspect it for private
role material, local paths and project content.

A separate `read_skill` request requires the selected role's precise Skill revision.
The coordinator gives distinct policy decisions to an instruction file and each
explicitly pinned resource. Both require the current package, registry and generation.
A revoked dependency and policy change during a read prevented release. Returned
content is inert input. Calling a model, invoking a script and exposing these reads
through an authenticated worker transport each require their own admission.

| Reviewed input | SHA-256 |
| --- | --- |
| `src/alveo/context/assembly.py` | `ad087c9e67cf0a250e7806333ccc049afe0dac45a61249e1b4710a6df39630c5` |
| `src/alveo/orchestration/scheduler.py` | `8d5014cdeb44cbca08610842414d79b1e9686fef6ed8bccc1240a2f250ed9935` |
| `src/alveo/registry/lifecycle.py` | `3e611a165b65c61e5b24bad460223fcfa21da13dd46e1af343ab581612cae6ae` |
| `tests/integration/test_context_assembly.py` | `2d4d581e2f55b5ba0dde8f224af26aba91e15235327c3896b4a1c9d5261d5551` |
| `specs/004-registry/spec.md` | `2bcdbbeb7c6616f88928ff3b3b5f218b29dd0c0d47d68f1403ae09d8c7cfbb92` |
