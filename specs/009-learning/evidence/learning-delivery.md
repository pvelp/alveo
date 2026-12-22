# Delivery-based improvement checks

2026-12-15 · FR-009-011 · T011 local preview · macOS ARM64 · Python 3.13.8

The [opt-in command](../../../docs/learning-delivery.md) ran on disposable
Spec Kit projects with real local scheduler transitions, owner-provisioned
fixture authority, independent reviewer identities and digest checks of
synthetic artifacts. This is historical receipt validation. No live model,
customer delivery, transfer or activation was exercised.

The initial CLI tests failed because `--delivery` was unavailable. Additional
tests exposed stale preview output on cancellation during screening and
an unrelated cancelled peer blocking valid work. The preview now checks
the journal sequence after screening and excludes unbound runs.

Independent review found that an ineligible baseline could remain in the
draft even after exclusion from repeated feedback. Five new regression
cases initially produced a preview. Delivery mode now rejects any retained
source without qualified verification, a valid run and the selected
feature, policy, Skills and registry context. Tests also cover unchanged
provenance for multiple compatible sources without recurring observations.

```sh
.venv/bin/python -m pytest -p no:cacheprovider -q \
  tests/integration/test_learning*.py tests/integration/test_daily_learning.py \
  tests/integration/test_evolution*.py tests/integration/test_experience.py \
  tests/contract/test_learning_evals.py tests/integration/test_adopt_procedure.py
```

157 passed with uv offline and pytest plugin autoload disabled. The 23 new
tests cover a clean wheel installation, private preview receipt parity,
Skill and Power proposals, dependency preservation, two-task recurrence,
no-change replay, opt-out, rights, policy, cancellation and unavailable
verification. Ruff checks and formatting passed on all four files below.
Strict mypy passed on the three product modules.

Local working tree based on `c701f80`. Tested file SHA-256 digests follow.

```text
76b43b474e43530ed005fe5755c914e5a084d613031a69da06d7c464a65939b5  src/alveo/learning/delivery.py
405a89de8060963d47007bc7e6560fe2462ada4da27b852d33d0a83d012fc6c2  src/alveo/learning/improve.py
2450232070eab3a240669a1c20c54a08f71a11cd31611b72cbdc8b577630db9e  src/alveo/cli/daily_learning.py
5937c9617dafea80aca38467a1596d75b0397cceab8ede11e52edb3bc7628285  tests/integration/test_learning_delivery.py
```

Recurring classifications are owner observations and remain hypotheses.
The preview does not mine logs or infer a cause. It only uses previously
captured, rights-covered sources with matching registration and frozen
context. A verified delivery does not establish a skill improvement.
Paired real-task evaluation and approved cross-project reuse remain open.

## Paired observations

[ADR-057](../../../docs/project/adr.md#adr-057--delivery-evidence-for-private-improvement-previews)
also covers partial T012 evidence in the
[private comparison report](../../../docs/daily-learning.md#read-paired-results).
The initial hashes above identify the delivery-only revision. The following
rerun includes the additional paired report and supersedes those hashes.

The paired tests deliberately give two held-out projects opposite results.
Across four pairs there are two wins and two losses. The mean score change
is +250 with project means ranging from −500 to +1000. In a separate case
one of two explicit long-context checks regresses. Without that assertion
the field is null. These numbers are constructed test inputs and do not
measure the effectiveness of ALVEO.

Reordering observations preserves the result. Incomplete, duplicate,
unbound and ineligible evidence produces no comparison. Independent review
identified a successful run with a failed safety assertion. Two regressions
reproduced this reporting error for security and permissions. Both are now
counted as failed runs even if their outer status says pass. Candidate
eligibility rules remain unchanged.

On the same host, Python 3.13.8, uv 0.11.7 and pytest 9.2.0 with
`UV_OFFLINE=1` and `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` produced 202 passes
in 47.04 seconds in the following overlapping selection.

```sh
.venv/bin/python -m pytest -p no:cacheprovider -q --tb=short \
  tests/integration/test_{milestone,coordinator_waves,chat_planning,coordinator_decisions,group_advance,repair_context}.py \
  tests/acceptance/test_documentation.py tests/contract/test_learning_evals.py \
  tests/integration/test_{daily_learning,learning_delivery}.py
```

No real project comparison, uncertainty estimate for future projects or
activation is claimed. See the [subsequent T012 study](paired-review.md). T013 requires a separate transfer decision.

```text
57581af302a66b4514dbad44bd3965d1a9d72879f0173ea51a839b04018bd630  specs/009-learning/spec.md
bc3d1c29ef135c2cb92ab3969f6c744edfa6952809dd31798c1fdca516fccf04  specs/009-learning/plan.md
76b43b474e43530ed005fe5755c914e5a084d613031a69da06d7c464a65939b5  src/alveo/learning/delivery.py
bf27dbdfb886f1c2964bf0de943b1ae6ae9e1a58d156f45c7a98ee665acd8fa2  src/alveo/learning/improve.py
8d5677a422a1c73c25493bfe3f542ae42bb74f1c702d31652ae452cd82fc4916  src/alveo/learning/evaluate.py
2450232070eab3a240669a1c20c54a08f71a11cd31611b72cbdc8b577630db9e  src/alveo/cli/daily_learning.py
a1555aa89e9265bbc6d3ea731dde6c655c926fdfb54e1fd397a985d011c05442  tests/contract/test_learning_evals.py
bc050d0c7ac49dfd535d6dfc622811f209fc768fa96f76bf6dcd46e0322ed0de  tests/integration/test_daily_learning.py
5937c9617dafea80aca38467a1596d75b0397cceab8ede11e52edb3bc7628285  tests/integration/test_learning_delivery.py
d30dd5f5285fa685d50cfe7e19ba6463379ffe83146188157ef3fac84a94e4dc  docs/daily-learning.md
2d1d298dd0febc3370b93a44a8daa6c965fbb22a88ff893bb8e67621285efbd1  docs/learning-delivery.md
```
