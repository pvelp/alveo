# T013–T020 · Offline specialist qualification

2026-12-20 · Darwin arm64 · Python 3.13.8 · [US3](../spec.md)
· [Operator example](../../../docs/team-library.md#compare-a-specialists-guidance)

The [reader](../../../src/alveo/bootstrap/start_team.py) compares the verified
baseline with an inactive [procedure](../../../src/alveo/catalog/specialties.py)
for one task. The action and the subject must match. A recognized second role,
negation, unrelated work or an unrecognized action leaves the reference in place.
This is a conservative keyword heuristic with English and Russian triggers.
It cannot establish intent or grant access. Normal assignment does not use it.

The checks below qualify **written coverage and local selection only**. All
five points are required on the same held-out case. The controls assess
positive instructions, a changed fact, refusal, relevance and tool withdrawal.
The [fixed scoring](role-rubric.md#fixed-scoring) predates the first candidate
review. Each reviewer saw masked strings after freezing the assignment, with
identical capability and check lists. Length could still suggest the revised
arm. Totals do not predict accuracy or time saved by a model.

| Task | Role | Version | Final case | Candidate | Points |
|---|---|---|---|---|---:|
| T013 | analyst | 0.1.5 | [New pilot](analyst-validation.md) | A | 5/5 |
| T014 | architect | 0.1.2 | [Third round](role-assessment-3.md) | A | 5/5 |
| T015 | frontend | 0.1.2 | Third round | A | 5/5 |
| T016 | backend | 0.1.2 | Third round | B | 5/5 |
| T017 | qa | 0.1.2 | Third round | A | 5/5 |
| T018 | appsec | 0.1.2 | Third round | B | 5/5 |
| T019 | devops | 0.1.2 | Third round | B | 5/5 |
| T020 | quality-reviewer | 0.1.2 | Third round | A | 5/5 |

## Failed checks and changes

1. [First assessment](role-assessment.md) on [round one](role-arms-1.json)
   found no explicit rule for ambiguous work or lost capabilities.
2. [Round two](role-assessment-2.md) found missing owner boundaries,
   keyboard activation, replayed responses and cross-layer consistency.
   Three candidate procedures covered all five checks.
3. [Round three](role-assessment-3.md) found that the analyst needed
   evidence from affected users before prioritizing unverified requests.
   [A separate assignment](analyst-assessment.md) exposed missing fallback
   criteria and incompatible counting units. The [known-case recheck](analyst-recheck.md)
   documents revisions without counting them as fresh evidence.
   A separate reviewer then froze and scored the final analyst example.
4. Code review found that a single role word could select QA for a sorting
   request or miss discovery work. The opt-in reader now checks the action
   and subject. The operational router and the default team are unchanged.

The [fixture set](../../../tests/acceptance/test_role_evaluation.py) and
[comparison tests](../../../tests/acceptance/test_specialist_candidates.py)
exercise the roles, negative triggers, ambiguous or unknown scope, verified
Skill pins, required capabilities, withdrawn capability preflight, mandatory
checks, unchanged registration and grants. An installed wheel also returned
the comparison and then used the original instructions for chat setup.
The test run passed 179 cases with the two Docker-backed journeys enabled.
Docker and Git were real. The author and reviewer in those journeys were
synthetic. No account or real prompt dispatch was used.

```sh
ALVEO_TEST_CHAT_DOCKER=1 .venv/bin/pytest -q tests/acceptance/test_{role_evaluation,specialist_candidates,start_installed}.py tests/unit/test_start_team.py tests/orchestration/test_chat_routing.py tests/contracts/test_superpowers_profile.py tests/integration/test_start_interactive.py
```

[Independent behavioral comparisons](../../016-team-delivery/agent-plan.md#how-to-qualify-a-change)
on new unseen projects, measured gain, rollback and separate approval are
still required before any default promotion. No adoption, performance or
release decision can be based on the instruction scores.

| Input | SHA-256 |
|---|---|
| specialties.py | 6be20e7f16acd4c3c853f4012ef03774eb44ef2f94d80564c051ca660684acb6 |
| start_team.py | fe5300c63d92220bf1d92bf590c69d4b26c584090d738662114b3cc9c52271a6 |
| cli/start.py | 5acb0d2c1fd041fd6e09dc3bbcf24a74349405585be6963e30e8d7726158d2a2 |
| superpowers.py | 9ab3ba2bfef66381cd741a13f15abcf30851a549595678201ae30b1e4e4f9c82 |
