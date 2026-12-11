# Feature Specification: Standalone agents and personal finance

**Feature**: `010-solo` | **Created**: 2026-12-11 | **Status**: Draft

**Input**: [ALVEO master brief](../../docs/project/index.md#intake-provenance), §§1, 7, 10 and acceptance 6.

## User Scenarios & Testing

### US1 — Record a transaction with one local agent (Priority: P1)

A user can keep an offline ledger and get totals with deterministic calculation.

**Acceptance**

1. **Given** a standalone workspace and a stable source reference, **when** the user records or repeats a valid transaction, transfers between accounts or corrects a record, **then** the ledger remains consistent, deduplicated and auditable.

### US2 — Import, export and schedule private reports (Priority: P2)

A user can reconcile data and opt into a continuous reporting workflow with pause and resume.

**Acceptance**

1. **Given** ledger entries, a forecast and a local schedule with timezone and quiet hours, **when** the user imports or exports CSV and triggers or pauses scheduled reporting, **then** totals stay correct, forecast and realized balances stay separate, and disabled services report an explicit state.

### Edge Cases

Unknown currency precision, sign and date ambiguity, missing transfer account, input duplicate, offset or DST boundaries, disabled scheduler and CSV untrusted text.

## Requirements

### Functional Requirements

- **FR-010-001** — Support one logical AgentInstance without a repository, SDD, daemon, hidden delegation or an independent review claim based on self-check. Support direct mode and user-approved plan-execute for complex requests and enforce budget and explicit scope.
- **FR-010-002** — Persist typed transactions with Decimal or integer minor units, explicit currency and dates, source/idempotency keys and deterministic totals. Preserve timestamps and correction audit. Treat transfers as balanced movements and require confirmation for ambiguous operations.
- **FR-010-003** — Provide explicit actual and forecast data, reliable monthly reporting and reconciliation. The local permission profile MUST exclude banking credentials, movement of money and trading by default. Private entries MUST stay outside prompts and project learning beyond explicitly authorized local context.
- **FR-010-004** — Support versioned, validated CSV imports and exports. Preserve audit records for conflicts, reject invalid amounts and protect spreadsheet consumers from interpreted formula cells in exported text fields.
- **FR-010-005** — Expose report schedules, timezone, quiet hours, pause, edit, manual runs and durable deduplication through the scheduler when active. Report inactive service or missing capability explicitly. Keep records local and separate from global learning.

### Key Entities

AgentInstance, Schedule, Account, Transaction, Transfer, Forecast, Adjustment, ImportReceipt.

## Success Criteria

### Measurable Outcomes

- **SC-010-001** — The linked test suite proves that recording one simple offline expense creates only one logical agent and no new spec or review worker.
- **SC-010-002** — The linked test suite proves that duplicate source events remain single entries, ambiguous transfers require confirmation and reconciliation separates currencies and transfer legs.
- **SC-010-003** — The linked test suite proves that monthly totals and forecast reports match synthetic fixtures and a payment-permission request is denied.
- **SC-010-004** — The linked test suite proves that valid rows round-trip, invalid currencies and dates are reported consistently, repeated imports are deduplicated and export escapes code-like text.
- **SC-010-005** — The linked test suite proves that timezone changes and repeated ticks respect quiet hours, pause, event keys and correct reporting periods.

## Assumptions

Use the [constitution](../../.specify/memory/constitution.md), [project index](../../docs/project/index.md) and [ADR](../../docs/project/adr.md). Capabilities that lack verified prerequisites remain explicitly unavailable.
