# Implementation and verification

[Scope](spec.md) · [Decision](../../docs/project/adr.md#adr-095--coordinated-work-in-office)

Retain one workspace transaction, status projection and authenticated Office
session. Reuse the current employee assignment digest, goal dependency and
draft receipts, activity views, role library, work review and business event
operations. Build pure policy before enabling confirmed changes. No new
dependencies or provider adapters. Require owner consent for new authorities.

## Dependency graph

T001 → T002, T006, T010, T014 and T017 in parallel. T002 → T003 → T004 → T005.
T006 → T007 → T008 → T009. T010 → T011 → T012 → T013.
T014 → T015 → T016. T017 → T018 → T019. All local paths → T020 → T021.
Each track owns one policy module and its tests. Integrate the browser,
workspace and journal changes centrally. T005 reuses registered component inspection and the approved local text
selection. File uploads and live provider tests remain outside this approval. Keep evidence in this feature.

## Checks

Exercise malformed requests, replay, binding changes, conflicting revisions,
withdrawn procedures and missing receipts. Verify the browser and authenticated
loopback endpoints on temporary projects, with no outside traffic. Reuse the
registered two-worker software fixture. Never include commercial data in
fixtures. Run focused tests before integration, then review and replay the
affected regression suite. Record evidence before updating a checkbox.
