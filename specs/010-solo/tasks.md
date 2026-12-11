# Tasks: Standalone agents and personal finance

**Input**: [Specification](spec.md), [implementation plan](plan.md), and [project dependencies](../../docs/project/index.md#backlog-and-dependency-graph).

Write the referenced test before implementation and verify the expected failure, then run it after the change. Track results and the integrated revision in the evidence record. Review scopes and prerequisites before scheduling parallel work.

## User Story 1 — Record a transaction with one local agent

- [x] T001 [US1] Deliver FR-010-001 in `src/alveo/finance/standalone.py` and `src/alveo/cli/solo.py`. Verify SC-010-001 with `uv run --locked pytest tests/integration/test_solo_mode.py` and record that recording one simple offline expense creates only one logical agent and no new spec or review worker. [Evidence](../011-release/evidence/sidecar-standalone.md#completed-task-evidence).
- [x] T002 [US1] Deliver FR-010-002 in `src/alveo/finance/ledger.py`. Verify SC-010-002 with `uv run --locked pytest tests/unit/test_finance_ledger.py` and record that duplicate source events remain single entries, ambiguous transfers require confirmation and reconciliation separates currencies and transfer legs. [Evidence](../011-release/evidence/offline-coordinator.md#completed-task-evidence).
- [x] T003 [US1] Deliver FR-010-003 in `src/alveo/finance/reports.py` and `src/alveo/finance/policy.py`. Verify SC-010-003 with `uv run --locked pytest tests/integration/test_finance_reporting.py` and record that monthly totals and forecast reports match synthetic fixtures and a payment-permission request is denied. [Evidence](../011-release/evidence/offline-coordinator.md#completed-task-evidence).

## User Story 2 — Import, export and schedule private reports

- [x] T004 [US2] Deliver FR-010-004 in `src/alveo/finance/csv.py`. Verify SC-010-004 with `uv run --locked pytest tests/integration/test_finance_csv.py` and record that valid rows round-trip, invalid currencies and dates are reported consistently, repeated imports are deduplicated and export escapes code-like text. [Evidence](../011-release/evidence/offline-coordinator.md#completed-task-evidence).
- [x] T005 [US2] Deliver FR-010-005 in `src/alveo/finance/scheduling.py` and `src/alveo/catalog/powers/`. Verify SC-010-005 with `uv run --locked pytest tests/integration/test_finance_schedule.py` and record that timezone changes and repeated ticks respect quiet hours, pause, event keys and correct reporting periods. [Evidence](../011-release/evidence/sidecar-standalone.md#completed-task-evidence).

## Dependency order

Use the global feature dependencies in the project index. Within the feature, finish shared typed interfaces and deterministic controls before workflows or integration cases. Parallel tasks require disjoint write scopes and frozen inputs.
