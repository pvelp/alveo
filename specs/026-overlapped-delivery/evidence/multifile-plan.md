# T007 · Multi-file parcel pipeline

[Scope](../spec.md) · [Frozen fixture](../../../tests/acceptance/multifile_026.py) · [Contract tests](../../../tests/acceptance/test_multifile_026.py)

## Workload frozen before live execution

Two authors work in parallel on a synthetic seven-file Python project.
Both see the immutable `parcel.py` interface and only their own two editable
modules and one read-only test file. The interface represents a lot of
goods as a named tuple of zone, SKU and positive units. No project data
or private examples enter any model prompt.

| Task | Editable files | Behavior | Public tests |
| --- | --- | --- | ---: |
| T001 | decode.py, receive.py | Validate ASCII records, normalize fields and aggregate by first appearance without a total cap | 6 |
| T002 | zones.py, pack.py | Group a one-pass iterable by zone, split lots across capacity boundaries and preserve order | 6 |

The private grader substitutes six end-to-end checks for the public tests
on the combined result. Cases include interleaved zones, non-ASCII input,
large aggregate counts, capacity one, mixed remainders and subclasses of
int. Invalid inputs must fail as specified. Check the original files
remain byte-for-byte unchanged. Never apply the patch.

## Matched conditions

Use fresh ephemeral Codex CLI 0.175.0 threads, gpt-6.3-astra, medium
reasoning, no tools, delegations or retries. Run installed wheels, the same
dependency constraints and the same offline Docker profile in each arm.
Run arms in the listed order. Give each author the exact task from GOALS,
the same original files from snapshot(task) and both editable paths.
Use direct JSON instructions for the baseline and actual ALVEO messages for
Balanced. Keep the four Balanced greetings serial, then overlap authors
and subsequently overlap independent reviews. No repairs, extra review,
milestones or permissions added in 026. This isolates the change between
builds under the shared parallel review configuration. It does not evaluate
a staggered start between authors and reviewers.

| Arm | Grading tools | Author turns | Reviewer turns | Greetings |
| --- | --- | ---: | ---: | ---: |
| Direct | 025 parser, patch formatter and test runner | 2 | 0 | 0 |
| Balanced 025 | Installed 025 | 2 | 2 | 4 |
| Balanced 026 | Installed 026 | 2 | 2 | 4 |

For the direct baseline independently parse both proposals, run the two
public suites in order and then the combined suite. For Balanced use
the actual project startup, assignment, observation, tests, independent
review, integration and read-only acceptance preview. A review stop must
remain a delivery stop even if the diagnostic checks pass later. Record
both code correctness and delivery success. Code correctness requires
all four edited modules, twelve passing combined public checks and six
passing private checks. Delivery additionally requires an integrated
patch and every applicable workflow gate. One pair of tasks per arm
cannot establish a general effect or an error rate.

Separate setup through team readiness from delivery through a checked
patch or a stop. Report post-delivery grading separately. The acceptance
preview validates a ready patch outside the timed delivery interval.
Keep elapsed wall times, author and reviewer overlap, byte counts,
verdicts, proposal hashes and actual turn count. Reserve each turn
before dispatch and refuse to rerun an arm after any attempt.

## Local verification on 2026-12-21

The four contract tests and Ruff lint and format checks passed.
An initial request used an ambiguous temporal clause interpreted as a
prerequisite. A regression test reproduced the blocked selection.
The frozen wording specifies validation order without creating a
dependency and the test verifies the two ready Spec Kit tasks.

The real offline Docker runner from 025 executed fourteen preflight
runs. Both broken starting points failed. Each reference solution passed
its own six tests and the combined reference passed both the twelve
public and six hidden checks. Reverting any one of the four edited
modules broke the private suite. Two additional controlled defects
passed the twelve public checks and failed the private checks. One
trimmed Unicode whitespace and the other accepted subclasses of int.
The direct and 025 scripted rehearsals produced identical checked
patches and no changes to the original files. These rehearsals used
zero model turns and supply no latency comparison.

To repeat contract checks and the core reference checks with an
already prepared local environment:

```sh
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -m pytest -p no:cacheprovider -q tests/acceptance/test_multifile_026.py
PYTHONPATH=tests/acceptance .venv/bin/python - <<'PY'
from multifile_026 import BASE, COUNT, GOALS, HIDDEN, REFERENCE, SCOPE, snapshot
from alveo.providers.runtimes.testbox import run_tests

def check(files, expected='passed', count=COUNT):
    assert run_tests(files, 'unittest', current=lambda: None) == dict(status=expected, tests=count)

for task in GOALS:
    files = snapshot(task)
    check(files, 'failed')
    check(files | {p: REFERENCE[p] for p in SCOPE[task]['editable']})
check(BASE | REFERENCE, count=12)
private = {k:v for k,v in (BASE | REFERENCE).items() if not k.startswith('test_')} | HIDDEN
check(private)
for path in REFERENCE:
    check(private | {path:BASE[path]}, 'failed')
PY
```

| Input | SHA-256 |
| --- | --- |
| Fixture | 6e22c314c6284f3d0d3b7f890c45211e789fad64ee9cac13eae2525a0adb277c |
| Contract tests | 17ecaae2d2650350ed944a823ef7972f6fb88590b39e30b48c5b70a740b78d8b |
| Local driver manifest | 1159465aeb9625178528fe7789421927c199e72a0c3f2b7ac1cf5db105b886ad |
| Local summary reader | 7f0c3100539ff52ec977db437921a79112b7cc2db32a9ebedf4a278a618ee557 |
| Fixture files delivered to the temporary project | 4f062369bcd8dc4d02d095b1fdf975515025fbfb4f0cd7f586b32ca61ad95e65 |
| 025 wheel | db7cf451328c64071b80f1e8c1b1411d1145e16e268389482404b5546524de45 |
