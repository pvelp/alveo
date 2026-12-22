# Decision context verification

[Scope](../spec.md) · [Decision](../../../docs/project/adr.md#adr-082--reviewed-decision-context-and-minimum-participation) · [Tests](../../../tests/integration/test_decision_context.py)

## T001 · Source and approval

The initial positive test failed at command parsing. The new `review_from`
field names the prior task. An approved grant binds the previous proposal,
parent digest and fact hash. A reviewer-approved integration can supply
a fact even before owner application. The preview shows the exact sentence
without including it in the serialized grant or author call. The same
project, feature and reviewer are required. Spec Kit checks the marked
task summary against the digest captured on assignment, so checking the
box does not silently authorize a changed sentence. Standalone requests
reuse their original routing and content digest.

The extractor accepts one marked sentence. Independent review caught
negated markers and ambiguous abbreviations. Negative tests and a
single-digit boundary case now cover these failures. Use one unambiguous
sentence per marked rule. A host must inspect the preview before approval.

## T002 · Delivery and recovery

The coordinator rebuilds evidence before review and reassessment in the
original chat. The author receives no copied decision. The assigned
reviewer receives the historical text as data. The original task remains
the authority. Critical findings and unresolved evidence still block.

Independent review found a correction path bypassing the stale check,
a conflict resolution path needing the same guard, and a way to echo
historical text via repair feedback. The focused tests reproduced stale
correction, repair disclosure and blocked reassignment. Review reference
correction, shared owner acceptance and conflict handling now check
the link. Repairs on these assignments receive locations and fixed
guidance without reviewer prose. A fresh approved plan can supersede an
otherwise eligible stale proposal. A separate read-only review rechecked
the fixes.

## Local checks

On 21 December 2026 the final decision-context selection passed all 17
tests. The installation, conflict resolution, delivery and assignment
selection passed 35 tests. The schema inventory changed only for chat
commands and events. Ruff lint and formatting passed across 691 files.
Mypy passed on 301 source files. The [team](team.md) and [timing](timing.md)
checks have their own results. Do not sum overlapping suites.

The offline wheel rehearsal checked the real CLI and Docker runner with
reference proposals and scripted acknowledgments for goals 1, 11, 21
and 26. It checked the two historical decisions against the exact
review messages and the absence of that evidence in the author messages.
No timing from this rehearsal enters the live comparison.

The combined regression selection passed 322 tests in 220.29 seconds.
It started before the final numeric boundary test was added. That test
is included in the separate 17-test result above. The combined selection
used the following command in Zsh with the project environment active.

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 ALVEO_TEST_CHAT_DOCKER=1 python -m pytest -q -p no:cacheprovider --tb=short tests/integration/test_{decision_context,review_timing,minimum_team,review_continuity,review_depth,review_reference,review_coverage,chat_accept,balanced,balanced_validation,chat_cycle,office_controls,coordinator_receipts,group_advance,foreground_coordinator,post_review,grouped_proposals,adaptive_balanced,adaptive_execution,chat_memory,repair_chains}.py tests/contract/test_public_surfaces.py tests/acceptance/test_horizon.py
```
