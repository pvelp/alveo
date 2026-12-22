# T004 and T005 · Approved behavior checks and discovery

[Plan](../plan.md) · [Decision](../../../docs/project/adr.md#adr-083--evidence-before-independent-review)

The read-only candidate selector resolves an explicit name only against
marked objectives for this project, feature and reviewer. Eligibility
requires successful testing, an approved review and a completed integration.
It rejects missing and duplicate matches, compound references and stale
records. It checks project, coordinator and recipient before reading the
objective. No thread messages, project-wide filesystem search or model
calls are used.

On the [frozen inputs](../../../tests/acceptance/test_behavior_examples.py)
it selected 10 correct source tasks out of 10 delayed references. It
returned no match on the other 20 goals. This is a deterministic check
of a limited grammar. It does not measure model recall.

A [synthetic journal check](../../../tests/integration/test_behavioral_review.py)
connected an approved 17-cent rule to a 60-cent baseline and previewed
43 cents. Changing the source invalidated that preview. The plan also
checks its digest and distinguishes an already-covered case from exactly
one missing check. Synthetic reports exercise the count and failure logic
without executing a generated test. The internal selection and preview
do not dispatch an assignment or change the journal.

## Dispatch and isolated checking

[ADR-083](../../../docs/project/adr.md#adr-083--evidence-before-independent-review)
was approved on 2026-12-21. The nine [dispatch contract cases](../../../tests/integration/test_behavior_dispatch.py)
initially had five failures and four denials. All nine then passed with
a deterministic runner and in the Docker-enabled suite. Only the
round-trip cases use the real container. A correct change with a typed
public assertion ran one test, a correct change with incomplete public
coverage ran two, and a wrong change that passed its public test failed
the supplemental example. The extra file never entered the patch.

Four further tests check the same evidence on reassessment, stale source
rejection at owner acceptance, both execution pins during replay and a
wrong recorded count. The latter initially reproduced a missing count
check. The plan now compares passing reports with the expected total
across the repair chain.

The [verification record](verification.md) includes the build and commands.
The installed wheel also completed a scripted rehearsal of goals 1, 11,
21 and 26 with isolated Docker checks, including example delivery at 11
and 26. These checks are separate from live model measurements.
