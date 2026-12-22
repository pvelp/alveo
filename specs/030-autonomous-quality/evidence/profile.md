# T003 · Coordinator refresh profile

[Criterion](../spec.md) · [Coordinator tests](../../../tests/integration/test_profile_030.py) · [Package loader](../../../src/alveo/registry/catalog.py)

## Measured path

A Balanced author has supplied a proposal. A scripted test result advances
it to independent review. The real chat coordinator now asks for current
host observations. Repeated read-only refreshes for this same grant must
return the same cursor and cannot dispatch work or rerun the tests.

In a cProfile run of 50 refreshes against the installed 029 wheel,
`load_builtin_catalog` accounted for 115 ms of 504 ms cumulative time.
The 030 run measured 69 ms in the same function out of 486 ms overall.
Profiling includes instrumentation, particularly on nested Python calls.
The independent elapsed measurements below omit the profiler.

The loader still reads both bounded package resources on every request.
One entry keyed by the two complete byte strings reuses successful
decoding and role resolution. Callers receive independent copies, including
the mutable field sets on frozen Pydantic definitions. No project data,
grant, permission, registration, host state or journal cursor is cached.
A change to either file with identical length and modification time
invalidates reuse. The coordinator checks the team pin, refuses the change
and becomes available again once the exact original content is restored.

| Four refreshes starting from an unseen valid byte pair | 029 | 030 |
| --- | ---: | ---: |
| Bounded catalog reads | 8 | 8 |
| Definition decodes | 8 | 2 |
| Extra test runs or host calls | 0 | 0 |

## Local timing

Each cell is the median time per refresh in milliseconds over 40 samples
after ten warmups. Each pass starts a new process and disposable project.
Run order was 029, 030, 030, 029. Both passes were faster in the observed
030 run. This comparison covers a warm local refresh after a successful
check. It excludes model latency, Docker execution, installation, CLI
startup and human time. It cannot predict an end-to-end speed improvement.

| Version | First pass | Second pass |
| --- | ---: | ---: |
| 029 | 5.905 | 6.062 |
| 030 | 5.198 | 5.214 |

A repeat of the commands below measured 9.865 and 9.077 ms on 029 and
6.380 and 6.272 ms on 030. The host was shared and elapsed values varied
between runs. The exact decode-count reduction is the regression criterion.

Use the installed 029 site-packages directory (`SITE`) from the
[029 protocol](../../029-team-efficiency/evidence/protocol.md) and run
the following from the repository root with the development environment.

```sh
for code in "$SITE" "$PWD/src" "$PWD/src" "$SITE"; do
  PYTHONPATH="$code:$PWD/tests/integration" python -B - <<'PY'
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from pytest import MonkeyPatch
from test_profile_030 import ready
import alveo

with TemporaryDirectory() as tmp, MonkeyPatch.context() as patch:
    refresh, first, checks = ready(Path(tmp).resolve(), patch)
    samples = []
    for _ in range(50):
        t = perf_counter_ns()
        observed = refresh()
        samples.append(perf_counter_ns() - t)
        assert observed == first
    assert len(checks) == 1
    print(alveo.__file__, median(samples[10:]) / 1e6)
PY
done
```

## Verification

On macOS ARM64, Python 3.13.8, pytest 9.2.0, the decode-count test first
failed against 029 with six extra decodes. All four focused tests passed
on 030. In the broader run 166 passed. The installed restart test could
not initially open the uv cache. That one test passed on a separate
offline rerun with local cache access. Ruff 0.17.7 passed lint and format.
Mypy 2.4.1 passed for the loader.

```bash
export SPECIFY_FEATURE_DIRECTORY=specs/030-autonomous-quality SPECIFY_FEATURE_NO_PERSIST=1
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
python -B -m pytest -q -p no:cacheprovider --tb=short \
  tests/integration/test_{profile_030,chat_session,chat_cycle,chat_team,local_work_028,pipeline_029,planning_029,team_library,workspace_binding,workspace_team,portable_team_catalog,coordinator,request_registry_binding}.py \
  tests/contract/test_registry_foundation.py
```

Input SHA-256 values follow.

```text
d0fee549d4fa60992f414c04cfa40d38ebe7354cb25c6a5b43c483ab4a62ea6a  specs/030-autonomous-quality/spec.md
e58ff3e437d06b6d9a5d67f69bc6deaa2dbcbaeaf75c292035c5b6ebe562268b  src/alveo/registry/catalog.py
36d0031c3409b3d2dc54709626ef6d680532e66e30d9cf7a1839ae300cedb700  tests/integration/test_profile_030.py
```
