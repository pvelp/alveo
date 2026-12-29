# Implementation and checks

[Requirements](spec.md) · [ADR-097](../../docs/project/adr.md#adr-097--company-intelligence-from-local-evidence)

Reuse Python 3.12+, existing workspace transactions, the Analytics room and
local Office assets. No dependency, storage schema or provider changes.
Each pure projection receives one workspace Record, returns a JSON Record,
does no I/O and excludes private text, receipts, chat identifiers, names,
titles, examples, values of facts and raw responses. Use current scope guards
and screened identifiers. Do not reconstruct events without evidence.
The shared boundary projects native projects separately and never passes
them to business modules. Use the existing staff and mission checks. Recheck
the workspace and all selected operations before a confirmed write. Deny
unknown fields, stale snapshots, blocked or duplicate plans. The owner approved local group preparation for synthetic tests under ADR-097.

## Dependencies and ownership

T001 → T002 → concurrent T003–005, T007–009, T011–013, T015–017,
T019–021. Independent Python tracks own focused tests. Integration owns
the common service, operating plan, opportunities, chat, Office and docs.
T003–005 → T006 (owner gate). T009 → T010. T013 → T014.
T017 → T018. T021 → T022. T005, T009, T013, T017, T021 → T023 → T024.
T024 → T025, T026. All authorized tracks → T027 → T028.
T028 → T029. The paired operator comparison covers each story after the local increment.
Record independent review, test counts, scope hashes and limitations in evidence.

## Read contracts

* bootstrap/workforce.py workforce(state) returns gaps, reuse and suggestions lists.
* orchestration/business_twin.py twin(state) returns nodes, edges, impacts and coverage.
* orchestration/company_replay.py replay(state) returns histories and scenarios lists.
* orchestration/company_intelligence.py combines the above with ranked opportunities
  and an operating plan. Analytics lazily loads the snapshot via both clients.
* Provide concise display fields on each row. Reject ambiguous identities or
  report incomplete coverage. Limit rendering and bound work for large graphs.

## Implementation notes

The Analytics projection is calculated on open. An invalid mission journal
is withheld from analysis. The work map discloses gaps, and an incomplete
map stops grouped work. The original workspace remains the only source of
truth. Preparations use the ordinary digest, lock and atomic save. Recheck
availability before commit. Role proposals must match exactly one canonical
profession. Do not introduce a new approval channel.

Operator qualification follows the [paired protocol](evidence/operator.md).
No operator metrics or causal claims are produced by the local tests.
