# T004 and T005 · Prepared teams and early review

[Requirements](../spec.md) · [Coordinator](../../../src/alveo/orchestration/coordinator.py) · [Availability](../../../src/alveo/orchestration/coordinator_waves.py)

## T004 · Reuse the current roster

The [prepared team tests](../../../tests/integration/test_prepared_team_028.py)
first failed on a missing reuse result. Balanced availability for a new-file
group now returns the current roles and profile together with a redacted
plan ID. All bound employees must be idle and verified, with no missing
opening. Match the exact requested roster before skipping the separate
roster query. Approval still requires the full preview. The pinned profile
is checked again and the runner still needs live preflight. Losing Docker
after preview blocks execution without spending a test reservation.

Local CLI in-process medians in milliseconds for an existing four-person
roster. Each sample covers verified roster reuse, availability and a
matching full assignment preview. Two warmups and ten measured requests
per pass. No model or Docker execution. The current source also includes
the concurrent journal optimization. These measurements do not isolate
that effect or give a full delivery timing.

| Pass | Version | CLI invocations per sample | Median ms |
| --- | --- | ---: | ---: |
| 1 | 027 | 3 | 88.00 |
| 2 | 028 | 2 | 63.30 |
| 3 | 028 | 2 | 67.38 |
| 4 | 027 | 3 | 89.11 |

Set SITE to the [027 wheel](../../027-actionable-review/evidence/protocol.md)
site-packages or to the current source directory `src` and use the repository
virtual environment.

```sh
PYTHONPATH="${SITE}:tests/integration" python -B - <<'PY'
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from test_chat_planning import batch
from test_coordinator import view
from test_milestone import ARGS, activity
from test_team_chat import ROSTER, call
import alveo

with TemporaryDirectory() as tmp:
    paths, body = batch(Path(tmp).resolve())
    roles = sorted(call(paths)["members"])
    roster = dict(ROSTER, roles=roles, threads=body["threads"])
    samples = []
    for _ in range(12):
        start = perf_counter_ns()
        report = view(paths, *ARGS, "--availability", body=activity(body))
        info = report["availability"]
        if info.get("reuse"):
            assert info["reuse"]["roles"] == roles
        else:
            assert call(paths, roster)["reusable"]
        assert call(paths, body)["plan_id"] == info["plan_id"]
        samples.append((perf_counter_ns() - start) / 1e6)
    print(alveo.__file__, bool(info.get("reuse")), median(samples[2:]))
PY
```

## T005 · Continue an eligible pair

The [overlap tests](../../../tests/integration/test_overlap_028.py)
first reproduced a return-to-chat decision of `observe` despite a valid
early test. Startup and resume now direct the host to the ordinary
`team coordinate --chat` path at test and review. A complete journal
snapshot, one matching unresolved group and an approved disjoint author
pair are required. The preview reserves nothing. The actual command
checks the cursor and requires fresh observations of the running peer and
the idle reviewer. Integration waits for both reviews. Failed tests,
missing approval, reservation uncertainty and stale peers cannot open
the early review path.

## Verification · 22 December 2026

On Python 3.13.8 the following 212 tests passed with pytest 9.2.0.
This includes 12 new tests. The first sandboxed invocation passed 207
and failed to set up five installed CLI tests due to uv cache access.
The full repeat used the existing cache offline. The new tests use
simulated host observations and test runner outcomes. No live turn or
benchmark claim depends on them.

```zsh
export SPECIFY_FEATURE_DIRECTORY=specs/028-repair-delivery SPECIFY_FEATURE_NO_PERSIST=1 PATH=$PWD/.venv/bin:$PATH PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
pytest -q --tb=short -p no:cacheprovider tests/integration/test_{prepared_team_028,overlap_028,coordinator,coordinator_waves,coordinator_decisions,coordinator_receipts,roster_start,milestone,overlap_scope,chat_cycle,foreground_coordinator,group_advance,environment_efficiency}.py
ruff check tests/integration/test_{prepared_team,overlap}_028.py src/alveo/orchestration/coordinator{,_waves}.py
ruff format --check tests/integration/test_{prepared_team,overlap}_028.py src/alveo/orchestration/coordinator{,_waves}.py
mypy src/alveo/orchestration/coordinator{,_waves}.py
```

Ruff 0.17.7 and mypy 2.4.1 passed.

| Input | SHA-256 |
| --- | --- |
| spec.md | `602bb83a3aa227ea6fe31b09c2a8feb0d1a5bd2262e205e36023dec091752c9a` |
| coordinator.py | `2721ca2bb2f81fe616fab8092ba144fe144fec08a0b37a2eb59308f9c7380d4f` |
| coordinator_waves.py | `e776c5a67c3bc05f957b2f09d997c425bfbf15ef77e95f47663183c9ff75f4fd` |
| test_prepared_team_028.py | `fc34b370db3501d9b1bb789e5201d6aeba7ff27df09a983c76066004ccab0fd3` |
| test_overlap_028.py | `76cd41b81d795de3617b0a0df3dc439250b039f2f01f1b4c320a1a22af0d7f66` |
