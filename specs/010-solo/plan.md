# Implementation Plan: Standalone agents and personal finance

> Use Superpowers test-driven development, independent review and verification within the
> [canonical tasks](tasks.md).

**Specification**: [spec.md](spec.md) | **Date**: 2026-12-11

## Summary

Build a deterministic SQLite ledger and optional reporting workflow on the shared local CLI.

## Technical Context

Python 3.12+, typed application services, uv, pytest, and the local-first platform described in
the [platform plan](../001-platform/plan.md). Use actual provider contracts and fixtures.
Separate executable use cases from server and CLI transport.

## Constitution Check

Require exact canonical refs and appropriate authorization. Retain private provenance under its
original scope. Do not equate protocol shape, environment capabilities and deployed verification.
Record owner approvals for material effects and evidence before acceptance.

## Source structure

finance/ledger.py stores audited events, finance/reports.py derives summaries, finance/csv.py implements validated import/export, and scheduling.py provides the optional continuous workflow. Reuse shared scheduler and local policy.

## Proposed interfaces

Ledger.record(request, idempotency_key) -> Receipt. Ledger.transfer(request, approval) -> Receipt. Ledger.monthly(period, currency) -> Report. ReportScheduler.register(scope, schedule) -> ScheduleRef.

## Implementation boundaries

Keep ledger state separate from project indexes and private learning. Make both legs of a transfer one transaction. Identify duplicates by source and stable request key. Record corrections as corrections. Define rounding and currency scale at ingestion. Reject missing transfer information.

## Review focus

Check mixed currencies, invalid leap day, idempotency conflict, ambiguous direction, spreadsheet consumer and DST changes.

## Dependencies and verification

Follow the [project graph](../../docs/project/index.md#backlog-and-dependency-graph).
The [tasks](tasks.md) name the verification suite and expected behavior for each requirement.
