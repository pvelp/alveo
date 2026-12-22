# Same-chat guidance during an approved repair

Partial evidence for [T049](../tasks.md#us2--successive-coordination)
and [FR-005-036](../spec.md#us2--coordinating-successive-waves) on 2026-12-15.
The checkpoint in [ADR-055](../../../docs/project/adr.md#adr-055--decisions-before-a-balanced-wave)
uses the repair in [ADR-041](../../../docs/project/adr.md#adr-041--chat-first-startup-and-bounded-balanced-delivery)
and the limits in [ADR-046](../../../docs/project/adr.md#adr-046--same-chat-context-recovery)
and [ADR-047](../../../docs/project/adr.md#adr-047--advisory-coordination-and-offline-project-views).

The original author receives a short checkpoint inside an eligible repair.
It states whether testing failed or the reviewer requested changes. It names
the current test profile and uses a bounded Spec Kit task ID when available.
For a Markdown request, it refers to the current objective without adding
the request path. If the proposal omitted approved new files, the checkpoint
gives their count and asks the author to check which are required.

The same reservation retains the original task and source digests, code
scope and prior attempt reference. The prompt digest covers the checkpoint.
The author and chat must still match. Guided requires approval of the fresh
preview. Balanced retains the original repair limit. An omission alone
cannot initiate a repair. No separate reminder, automatic resend, new
conversation or additional attempt is enabled.

## Reproduction

The local working tree included changes over
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`. Tests used macOS ARM64,
Python 3.13.8, pytest 9.2.0, disposable project roots, synthetic host
observations and a simulated test runner. No live chat or proposal was run.

```sh
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -m pytest -p no:cacheprovider -q --tb=short \
  tests/integration/test_repair_context.py tests/integration/test_group_advance.py \
  tests/integration/test_balanced.py tests/integration/test_same_chat.py \
  tests/integration/test_chat_delivery.py tests/integration/test_chat_conflicts.py
```

All 78 tests passed in 48.15 seconds. The seven new cases cover failed
tests, omitted files, changes requested by review, replay, exhaustion,
zero allowance, unchanged or stale Guided approval and an inconsistent
author binding. The initial checks exposed missing guidance and a repair
builder that relied on its caller to check the original chat. The builder
now independently refuses a changed recipient. Ruff lint and formatting
passed on both Python files. Mypy passed on the delivery module.

SHA-256 digests of the checked sources and feature inputs follow.

```text
91b6575b15f21188fefc10c2ee26471698226f42a9676aaf611641212bf44919  src/alveo/orchestration/chat_delivery.py
1c937f9da09afd656a04cb0d5dd30430dad976aebcecefda2cc26370a478c195  tests/integration/test_repair_context.py
d07b5200f68b1957a5badbd3d1ebcc136ed4b5f7384a23a4147a71fc35c78462  specs/005-orchestration/spec.md
0b3175ceccac65ac690e553652c802851ec892c140d6f8172f3f8ae702777075  specs/005-orchestration/plan.md
```
