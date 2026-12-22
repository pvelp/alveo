# Recurring practices in code assignments

[FR-016-007 and FR-016-008](../spec.md) · [ADR-072](../../../docs/project/adr.md#adr-072--team-delivery-from-chat) · [Operator guide](../../../docs/daily-learning.md#carry-recurring-practices-into-the-next-assignment)

## Local verification

Darwin arm64, Python 3.13.8, pytest 9.2.0, Ruff 0.17.7, mypy 2.4.1.
The initial tests exposed the missing command, then the absence of guidance
and acceptance of an obsolete preview after source loss. A further failing
test covered recurrence of repairs. The final focused run passed 12 tests, including default startup journal selection.
Ruff and strict mypy passed on the indicated files.

```sh
export SPECIFY_FEATURE_DIRECTORY=specs/016-team-delivery SPECIFY_FEATURE_NO_PERSIST=1 UV_OFFLINE=1
.venv/bin/python -m pytest -p no:cacheprovider -q tests/integration/test_learning_practices.py
.venv/bin/ruff check src/alveo/{learning/practice,cli/learning,orchestration/project_chats}.py tests/integration/test_learning_practices.py
.venv/bin/mypy src/alveo/{learning/practice,cli/learning,orchestration/project_chats}.py
```

The intermediate regression included the original ten practice cases,
chat learning, chat delivery and milestone delivery. It passed 84 cases.
The installed milestone fixture could not open the offline uv cache in
the sandbox. The same test passed separately with approved cache access.

```sh
.venv/bin/python -m pytest -p no:cacheprovider -q tests/integration/{test_learning_practices,test_chat_learning,test_chat_delivery,test_milestone_delivery}.py
.venv/bin/python -m pytest -p no:cacheprovider -q tests/integration/test_milestone_delivery.py::test_installed_milestone_is_bound_to_preview
```

## Acceptance boundaries

- SC-016-007 counts an applied integration once. The sample contains at most
  eight matches from the latest 64 passing integrations. Two matches are
  needed for guidance. Two repaired integrations add a regression check.
  Fixtures cover one group with multiple jobs, absent consent, profile
  mismatch, cancellation, lost evidence and tampering.
- SC-016-008 verifies prompt minimization, revalidation of the supporting
  sources on approval, stale toolchain rejection and an operator-signed
  revocation using disposable keys. Negative Evolution decisions are a veto
  only. No signed release is consumed as authority.
- Only direct code assignments expose prompts for exact preview. Milestone
  plans and follow-up reservations do not acquire new guidance. This
  is local fixture evidence with synthetic host observations and test
  results. There was no live Codex session, model use, real project,
  publication, transfer, automatic activation or measured quality gain.

## SHA-256 at focused verification

```text
e3b67eb104d5732e7fb8b2d0be12d1d5fe1c963ddaecce5a1af6f5e3ba78864e  src/alveo/learning/practice.py
3cfdfb3a8019c94c6400f8f7a9eac93daa2e529de8de9864fbca5cb93a4db2de  src/alveo/cli/learning.py
5faf072ce664df8bc6ad370ba3230638b837321aed18adf7f6a46eac56ad8f4f  src/alveo/orchestration/project_chats.py
15e0f070142e77351032c07673023e8fc86632fcad91a40c319f724b32c4ea4a  tests/integration/test_learning_practices.py
ab37cd96e398f5caf5163ec94fa6024a56e39f88da3ad72aaa13b87b13ec79fc  specs/016-team-delivery/spec.md
0c8a8d4665c86159babdfc69d50d3a6662b1ae5c277a3299251f8fd8d0c30026  docs/daily-learning.md
```
