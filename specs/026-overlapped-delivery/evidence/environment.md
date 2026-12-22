# T004 · Environment preparation

2026-12-21 · [FR-026-004 / SC-026-004](../spec.md) ·
[Tests](../../../tests/integration/test_environment_efficiency.py) ·
[ADR-077](../../../docs/project/adr.md#adr-077--reusing-the-coordinator-process)

## Work removed

All measurements below start after the initial preview. A fresh approval
reconstructs the inventory and checks its digest. When reusing an existing
private journal and a present, pinned Python image, that inspection already
checks the same Docker socket, command, status, diagnostics and image ID as
unittest preflight. Journal creation or an image pull still requires a final
check. Ready web profiles skip a no-op provisioning preview. They still
verify the archives and images in preflight, including the Next architecture.

| Operation per approved reuse | Before | After |
| --- | ---: | ---: |
| Python image ID inspections | 2 | 1 |
| Web image ID inspections | 3 | 2 |
| React or Next image ID inspections | 6 | 4 |
| Next native architecture inspections | 3 | 2 |
| Python command hashes in one Balanced cycle | 16 | 1 |

The operation-count tests intercept Docker calls and use synthetic web
archives. For command hashes they follow a real local chat cycle up to its
review refresh with a scripted test result. Only the hash of an exact
command tuple is reusable for the same profile inside one synchronous
request. The runner reads the current web manifest and program each time.
No daemon status, permission, test result or project content is cached.
A change to the command, web pins or local image still invalidates readiness.
No wire fields or image pins changed.

## Local Docker measurement

On macOS 26.6.2 arm64 and CPython 3.13.8 the median approved reuse took
43.471 ms before and 21.531 ms after, a 50.5% reduction in that operation.
All eleven measured pairs made two and one image inspections respectively.
The new path took less time in every pair. No container ran and the two
temporary directories stayed empty. This measures a small part of setup
only. It does not estimate overall delivery latency.

Load the verified 025 wheel's `bootstrap/start_environment.py` and the
current implementation with the same local dependencies. Use one fresh
project directory, one empty mode-0700 journal and a cached unittest
image. Preview once and require no pull. Alternate which implementation
runs first in each pair. Time `environment(root, store, "unittest", digest)`
with `perf_counter_ns`, discarding one warm-up pair. At the two runtime
transport boundaries count and forward only the matching pinned Docker
image inspection. Require identical returned plans with `prepared=True`.

## Verification

Five cases reproduced duplicate work before the change. A separate failing
test exposed a stale process-wide web command after a manifest change.
All nine focused tests passed after the fixes. The broader suite below
passed 186 cases with pytest 9.2.0 using the existing offline uv cache for
two installed CLI checks. Ruff lint and format passed for all four Python
files. Strict mypy passed for the three product modules.

```sh
export PATH="$PWD/.venv/bin:$PATH" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
export SPECIFY_FEATURE_DIRECTORY=specs/026-overlapped-delivery SPECIFY_FEATURE_NO_PERSIST=1
python -m pytest -p no:cacheprovider -q tests/integration/test_{environment_efficiency,start,start_stack,start_interactive,start_idea,journal_efficiency,chat_session,balanced_validation}.py tests/unit/test_start_environment.py tests/contract/runtimes/test_{testbox,web_tools,frontend_tools,mutation_runner}.py --tb=short
```

| Source | SHA-256 |
| --- | --- |
| 025 wheel | db7cf451328c64071b80f1e8c1b1411d1145e16e268389482404b5546524de45 |
| 025 start_environment.py | ae232c84fedbe657c02c14e5ae1fd7a9095dc2c609f8712f8bcf12a57b7e2d76 |
| 025 chat_session.py | 0639424b4691d88202d0a122a901c4bb340a42180588f5fb313a8e2aa8cb534b |
| 025 testbox.py | 29f5231d88f5f3bdab4d5e87eb75e6f4642a0a6aacb74a16c136fd1c9dee51fb |
| spec.md | a25e58031eb0e375be7153ea68d1da895c2dd5c4fc1b9abd05fd85b206599a0a |
| 026 start_environment.py | 04f9ee07fdbff0f81ca3ec479726b67098559bef2ca2d437c586b087f9aa1c72 |
| 026 chat_session.py | 190eb800c2799dd5d4b2ae08596b7d50ac7617e1b4a74644160a0613473a47c9 |
| 026 testbox.py | fca700c3e413fc684e0476adf09a3277624f8674e5155c5f4292d7d405139cfb |
| test_environment_efficiency.py | 1d8ca2abb64f085628fe36079cc13b3b1a3d0d552b04e06dfbb28035b08d5ba1 |
