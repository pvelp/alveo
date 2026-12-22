# Web tool reuse across work groups

[Criterion](../spec.md) · [Integration tests](../../../tests/integration/test_environment_029.py) · [Installed baseline](../../028-repair-delivery/evidence/protocol.md)

## T005 · What changed

The same foreground chat session can send verified public web tool
archives in multiple groups without repeating their Base64 and JSON
encoding. Reuse requires equality of every archive name and byte, in
order. Each session holds at most one encoding and its immutable inputs
(up to 16 MiB raw plus the encoding). No files from the task, credentials,
test results, container state or authorization enter this cache. It
ends with the session. A changed input replaces the entry and an
oversized set bypasses reuse.

Every run still reads the private archive files and validates location,
ownership, permissions and checksums. Image inspection, journal validation,
scope, current checks and isolated execution are unchanged. React and
Next.js also reuse the immutable parse of the bundled lockfile. Its
contents are reread, and platform selection runs afresh. No browser
assets or application sources are retained. The Python runner is unchanged.

## Before and after

| Measured operation | 028 | 029 |
| --- | ---: | ---: |
| Archive encodings across two approved Balanced web groups in one session | 4 | 1 |
| Test and integration invocations observed by the runner | 4 | 4 |
| Encodings for three submissions split across two sessions | 3 | 2 |
| Valid lockfile parses across two build and two browser selections | 4 | 1 |

The first run showed duplicate encoding and parsing. Against the 028
wheel the two-group test reached both patches with four encodings and
failed the new count assertion. The current implementation passes.
The test uses temporary Git projects, real CLI and journal operations,
scripted agent responses and simulated Docker observations. A changed
archive, permission, store identity or image readiness blocks the next
operation. Different pins refresh the payload. Each stage still receives
the intended current files.

## Local verification

Darwin arm64, Python 3.13.8. The following run passed 217 tests including
all 10 new tests. The two optional Docker web jobs were deselected.
Ruff 0.17.7 and mypy 2.4.1 passed. These checks cover resource reuse and
transport preparation only.

```zsh
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PATH=$PWD/.venv/bin:$PATH UV_OFFLINE=1
python -B -m pytest -q -p no:cacheprovider --tb=short tests/integration/test_{environment_029,environment_efficiency,prepared_team_028,chat_session,web_delivery}.py tests/contract/runtimes/test_{testbox,web_tools,frontend_tools,web_scope,frontend_scope}.py -k 'not test_disjoint_web_jobs_recheck_both_suites'
files=(src/alveo/providers/runtimes/{testbox,web_tools}.py src/alveo/orchestration/chat_session.py)
ruff check "$files[@]" tests/integration/test_environment_029.py
ruff format --check "$files[@]" tests/integration/test_environment_029.py
mypy "$files[@]"
```

| Input | SHA-256 |
| --- | --- |
| testbox.py | `0ab2539ccebb05130e8d91c7e378f525b423fcbbde1d7f318a56538d49213325` |
| web_tools.py | `75904d2a311e22efb333421dbcd126b374e231cf30df2f8fcee53aacc14de558` |
| chat_session.py | `5c8ec6078b3202c84a07b051d91d18021b05ef9210fc91df186f9c6373b8db4c` |
| test_environment_029.py | `6836cd044cce9a88b8ebd7bc7f574c9ca4fcd2d4da7c99db9a8b99e3e1377422` |

## Timing the preparation stage

On the same machine, in order 028, 029, 029, 028, median preparation
times were 38.970, 15.478, 15.411 and 37.646 ms. Two synthetic 4 MiB
packages were reread and verified at preflight and execution. Each
median covers 12 requests after one warm-up. Network, actual image
inspection, container work, model latency and project setup are excluded.
This is a local preparation measurement only.

Set PYTHONPATH to the installed baseline site-packages directory or
to `src` for the candidate and run from the project root.

```sh
python -B - <<'PY'
import base64, hashlib
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from alveo.providers.runtimes import testbox, web_tools
from alveo.orchestration.chat_session import Session, request
from alveo.storage import owner_storage_location

def observe(root, payload, current, profile):
    current()
    assert len(payload) > 10 * 1024**2
    return {"status": "passed", "tests": 1}

testbox._observe = observe
web_tools._present = lambda: True
with TemporaryDirectory() as name:
    store = Path(name).resolve()
    expected = owner_storage_location(store)
    pins = []
    for value in (b'a', b'b'):
        raw = value * (4 * 1024**2)
        digest = base64.b64encode(hashlib.sha512(raw).digest()).decode()
        package = web_tools.Package(value.decode(), "1", digest)
        pins.append(package)
        target = store / package.file
        target.write_bytes(raw)
        target.chmod(0o600)
    web_tools.PACKAGES = tuple(pins)
    times = []
    session = Session()
    for i in range(13):
        files = {"app.ts": f"export const n = {i}", "app.test.ts": "export {}"}
        t0 = perf_counter_ns()
        with request(session, None):
            testbox.preflight("web", store=store, expected=expected)
            testbox.run_tests(files, "web", store=store, expected=expected, current=lambda: None)
        times.append((perf_counter_ns()-t0)/1e6)
    print(testbox.__file__, round(median(times[1:]), 3))
PY
```
