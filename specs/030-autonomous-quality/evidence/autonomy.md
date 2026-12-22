# T007 · Fifty code changes in one registered project

[Acceptance criterion](../spec.md) · [Executable trial](../../../tests/acceptance/autonomy_030.py) · [Earlier text-only trial](../../017-core-readiness/evidence/endurance.md)

## Scope

One temporary project retained its Spec Kit feature, coordinator, team
and private SQLite journal throughout. Ten milestones contained five
ordered Python tasks each. Every milestone began with a fresh preview and
an explicit simulated approval. Each produced one combined patch.
The fixture used a separate simulated owner decision to apply that patch
and check off only its five tasks. No single grant covered all 50 tasks.

The actual CLI executed the coordinator, snapshots, reservations, journal
replay, isolated Docker tests, integration and patch application. A local
script supplied staff identities, responses and owner decisions. It
made no provider requests. Reviewer verdicts were predefined approvals,
so this cannot establish model endurance, defect detection, human effort
or performance against direct Codex.

## Observed results · 22 December 2026

The installed 030 trial passed in 87.29 seconds. Ruff lint and formatting
passed. Time includes the test harness and synthetic host, so this is not
a live delivery latency measurement.

| Observation | Result |
| --- | ---: |
| Tasks tested, reviewed and applied | 50/50 |
| Dependent author prompts checked | 40/40 |
| Single-task Docker checks passed | 50/50 |
| Combined Docker checks passed | 10/10 |
| Distinct author and reviewer reservations | 50 + 50 |
| Duplicate reservations or pending jobs at finish | 0 |
| Milestone grants and separate patch approvals | 10 + 10 |
| Forced reconciliation in a fresh process | 1/1 |

Every milestone tested all five modules together before application.
The run did not execute a project-wide suite of all 50 modules at once.

## What the assertions cover

- Each chain starts with a distinct integer. Four successors import and
  increment the preceding module. Their author prompts must retain the
  original value and the names of all prior modules in that chain.
  Prior test files, the previous milestone's final module and private
  specification and plan text must stay out of those prompts.
- A second approval of each grant is refused. Replaying a stale cursor
  at T023 cannot dispatch a second author.
- At T025 a fresh CLI process sees an unresolved review reservation and
  requests reconciliation without emitting a call. The stale cursor
  fails, the original token remains pending and its matching reply
  advances the workflow. A repeat of the same reply is refused.
- At each patch boundary a repeat observation leaves the patch pending.
  The project files and checklist cannot change before explicit acceptance.
  The next milestone needs a fresh grant.
- A late replay of the first author receipt after T050 is refused.
  Full journal replay independently verifies the team, every task in
  sequence, unique reservation tokens, test counts, review and application
  receipts and absence of pending work.

## Reproduction

Run the explicit Docker trial from a trusted checkout. It requires the
existing pinned local unittest image. No fallback runner is used.
Set SITE to the candidate installation's site-packages directory.

```sh
export PYTHONPATH="${SITE:?}"
.venv/bin/python -B -c 'import alveo, os; assert alveo.__file__.startswith(os.environ["PYTHONPATH"])'
export SPECIFY_FEATURE_DIRECTORY=specs/030-autonomous-quality SPECIFY_FEATURE_NO_PERSIST=1
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
.venv/bin/python -B -m pytest -q -p no:cacheprovider -s --tb=short tests/acceptance/autonomy_030.py
.venv/bin/ruff check --no-cache tests/acceptance/autonomy_030.py
.venv/bin/ruff format --check --no-cache tests/acceptance/autonomy_030.py
```

## Trial identity

macOS ARM64, Python 3.13.8, pytest 9.2.0. Installed package files were
compared with the wheel before starting the trial. The local checkout
changed during early development runs, so the recorded trial uses the
separately installed, pinned build.

- Core wheel SHA-256 `c0a0fd5420b38b64b125a2329bbeba781a528c6046ca6a1eb6a8af02ea502cd8`
- Docker image `ghcr.io/astral-sh/uv:0.13.14-python3.13-trixie-slim@sha256:46bc0916a30aded96609f43290be9dd00e74ebc6e9a6cb70adc021205b17641a`
- Unittest command SHA-256 `108ccc93ac30fefeb9dd32d342bbd7c00ed7f3fa11e5154033fcc774f953f204`

```text
30b9324c111507df9737dc51bc6a010542fc5b41f10008d03802a6905bfccce0  tests/acceptance/autonomy_030.py
8b62b5b8bf7a0b61cccba4a047a6f2bd5a8e83981ff814db614065b25b72ab4f  tests/integration/test_team_chat.py
bc1b00eca3791ae999d472d2bbba7ed262e0b6a6ef1318164e8486d5775ae6f6  tests/integration/test_chat_cycle.py
44a35e132cc03d13a92f1dbc0e9c0d7614d4ea9d6dcd8b3010961fc6e440f093  tests/integration/test_chat_delivery.py
5b6168def8e3b0c3ca2da77d8eaef487297bd3e3b1106221441a6b00dc8d820c  tests/integration/test_foreground_coordinator.py
d0fee549d4fa60992f414c04cfa40d38ebe7354cb25c6a5b43c483ab4a62ea6a  specs/030-autonomous-quality/spec.md
26e03fec1b773d06ff8574ceb8ac32a09cbd9e1be4911ac98063576e3e206971  specs/030-autonomous-quality/plan.md
```

The plan hash records lines 1–17 at trial time. The later operator-kit addendum only concerns T005 and T006.
