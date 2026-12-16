# Accepted lesson discovery

2026-12-15 · macOS ARM64 · Python 3.13.8 · ADR-047

```sh
.venv/bin/python -m pytest -q tests/integration/test_learning*.py tests/integration/test_daily_learning.py tests/integration/test_evolution*.py tests/integration/test_experience.py tests/contract/test_learning_evals.py tests/integration/test_adopt_procedure.py
```

134 passed, including nine discovery cases. Initial command tests
failed without the discovery flag. Review identified a policy-only
change that still produced a revision. The regression test now verifies
that an incompatible frozen policy excludes the source.

The proposal uses structured evidence for the same feature, skills and
policy locks and registry binding. Tests cover newest accepted source,
baseline precedence, replay, changed attribution, missing rights or
capture, pending review and unchanged journal and activation. An owner
observation remains a hypothesis. The eight-reference bound and separate
evaluation and release controls still apply. No model or external project
participated.
