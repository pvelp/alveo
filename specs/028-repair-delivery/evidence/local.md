# T002 · Journal replay work

[FR-028-002](../spec.md) · [Tests](../../../tests/integration/test_local_work_028.py) ·
[History](../../../src/alveo/orchestration/chat_events.py) ·
[Store](../../../src/alveo/storage/__init__.py)

On 22 December 2026 the read-only SQLite connection counts below failed
the new expectations under 027 and passed under 028 on the same host.
The cycle runs the real coordinator and journal with a simulated test
result. Counts include only history construction. Writes, cancellation
checks and external work are outside the measurement.

| Operation | 027 | 028 |
| --- | ---: | ---: |
| Seven locked histories in a single Balanced cycle to review | 14 | 7 |
| One history with 101 chat records and an unrelated tail | 4 | 1 |

The scoped head and filtered ordered stream now share one SQLite read
transaction. The lock still opens a fresh snapshot each time. The stream
ends before a conditional append. A second writer during replay appears
at the next snapshot and a stale append fails. The isolation test uses
other tenants and projects. Existing tests also check modified rows,
broken chains, changed inputs and registration changes.

## Local timing

Two passes per version in 027, 028, 028, 027 order. Values are median
milliseconds in the history stage over 80 fresh requests after ten warmups.
The longer case adds 100 synthetic rows. These microbenchmarks exclude
model latency, project lock acquisition and execution. They cannot establish
a speedup for complete delivery.

| Chat rows | 027 first | 028 first | 028 second | 027 second |
| --- | ---: | ---: | ---: | ---: |
| 3 | 0.766 | 0.528 | 0.526 | 0.767 |
| 103 | 1.531 | 1.031 | 1.022 | 1.556 |

For each pass set SITE to the installed [027 wheel](../../027-actionable-review/evidence/protocol.md)
site-packages or to the 028 source directory `src`. Use the project virtual
environment from the repository root.

```sh
PYTHONPATH="${SITE}:tests/integration" python -B - <<'PY'
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from test_balanced import configured, start, change, result
from alveo.orchestration.chat_events import chat_history
from alveo.orchestration.chat_session import request, Session

with TemporaryDirectory() as tmp:
    paths = configured(Path(tmp).resolve())
    group, op = start(paths)
    result(paths, op, change())
    for size in (3, 103):
        with chat_history(*paths) as log:
            last = log.last
            for i in range(len(log.records), size):
                event = log._event({"kind": "sample", "index": i}, last)
                last = log._journal.append(log.project.scope, event).event_id
        samples = []
        session = Session()
        for _ in range(90):
            times = {}
            with request(session, times), chat_history(*paths) as log:
                assert len(log.records) == size and log.last == last
            samples.append(times["history"])
        print(size, round(median(samples[10:]) / 1e6, 3))
PY
```

## Verification

macOS arm64, Python 3.13.8, SQLite 3.54.1 and pytest 9.2.0. All 72 focused
tests passed. A wider overlapping run during development passed 159 checks.
The installed restart check required access to the local uv cache and passed
on a separate offline rerun. Ruff 0.17.7 passed lint and formatting and mypy
2.4.1 passed strict checks on both production files.

```sh
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
.venv/bin/python -m pytest -q -p no:cacheprovider --tb=short \
  tests/integration/test_local_work_028.py tests/integration/test_journal_efficiency.py \
  tests/contract/test_local_storage.py
```

| File | SHA-256 |
| --- | --- |
| storage/__init__.py | `e3a2c4b5b354b4f0ae0842c25f7e356e8f9bf910bc2a2755101e1bb70f1ae399` |
| chat_events.py | `5e0c45d0e4d62cd7533966137125d09d9fe44b5baaa9f5e42006ec410c1a24eb` |
| test_local_work_028.py | `539b933707c5c4aa3aa3c688ccdff5c66c85ab90c3c1065c8846fa98f35edf23` |
