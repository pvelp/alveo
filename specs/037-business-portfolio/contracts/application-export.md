# Company activity export v1

[US6](../spec.md#us6--fr-037-06--connect-reported-outcomes) ·
[ADR-100](../../../docs/project/adr.md#adr-100--project-data-for-the-company-dashboard)

## Scope

The operator selects one open team and one known channel in Company. The
workspace generates an opaque dataset identifier (`data-` and 24 lowercase
hexadecimal digits) from the workspace identity, team and channel. Use the
provided value verbatim. It identifies a destination and confers no authority.
The application assigns a stable random source ID (`src-` and 16 lowercase
hexadecimal digits) to its feed for that scope. A source may bind to only
one dataset and mapping in the company. Use different IDs for other feeds.
Do not derive IDs from people, contact details or booking numbers.

Select one visible, non-sensitive, project-relative regular JSON file up to
1 MiB. No links, directory discovery, remote locations or archives. All keys
are required unless described as optional. No unknown or repeated fields,
comments, non-finite numbers, free text, credentials or customer information.
The following example illustrates the exact shape with invented identifiers.

```json
{
  "version": 1,
  "source": "src-0123456789abcdef",
  "dataset": "data-0123456789abcdef01234567",
  "start": "2026-01-01",
  "end": "2026-01-08",
  "as_of": "2026-01-08T02:00:00Z",
  "completeness": {"funnel": "complete", "cash": {"EUR": "complete"}},
  "events": [
    {"id":"ev-0000000000000001","time":"2026-01-02T10:00:00Z","channel":"website","kind":"lead"},
    {"id":"ev-0000000000000002","time":"2026-01-02T12:00:00Z","channel":"website","kind":"sale","lead":"ev-0000000000000001"},
    {"id":"ev-0000000000000003","time":"2026-01-03T08:00:00Z","channel":"website","kind":"receipt","minor":10000,"currency":"EUR"},
    {"id":"ev-0000000000000004","time":"2026-01-04T10:00:00Z","channel":"website","kind":"refund","minor":2000,"currency":"EUR"}
  ]
}
```

## Meaning and limits

A snapshot covers complete UTC days from `start` inclusive to `end`
exclusive. Use ISO dates. The cutoff is at most today's midnight UTC.
Use exact UTC seconds for `time` and `as_of`. The latter is the production
time from the cutoff through the present. The operator can inspect these
dates and the local acceptance date. The daily feed is stale if it does
not cover yesterday or if intake was disabled. A recent production date
cannot make old observations fresh.

At least one coverage group is required. Omit unsupported groups.
`funnel` covers new leads and all qualification and sale transitions for
those leads. `cash` covers receipts and refunds in each declared currency
(USD, EUR, GBP or RUB). Explicitly incomplete groups are invalid.
Every event has an opaque, stable `ev-` plus 16 lowercase hexadecimal digits,
an occurrence time, the selected channel and one declared kind.
Use at most 1,000 events including retries. The same ID and content count
once. A different payload under one ID inside a file is invalid.

- Each `qualified` or `sale` references a lead in this snapshot by its
  `lead` field. A transition cannot precede its lead. Order in the array
  is immaterial. A sale need not pass through qualification.
- Each `receipt` or `refund` needs a declared currency and a positive
  integer `minor` up to 99,999,999,999,999 in hundredths of that currency.
  Count distinct transfers even if amounts and dates match. No cross-currency
  totals. A sale says nothing about settlement.
- Calculate conversions from unique sold leads divided by distinct leads
  acquired in the selected window, through the cutoff. Count each stage
  at most once per lead. Zero leads means no rate. Do not claim a final
  ratio with gaps, stale sources or mixed unverified coverage. Report zero
  for a fully covered empty measure, unknown for an unavailable one.
  Cash flow uses recorded receipts less refunds and recorded expenses.
  Profit requires separately reported revenue and cost.

## Reconciliation

Review a single cumulative snapshot. Subsequent snapshots for this source
must retain the start date, mapping and all prior identities. A newer
snapshot may extend coverage. A missing row never deletes history.
Reject backdated or incomplete revisions. Reordered identical data is a
no-op. A changed event or late addition for a day already declared complete
requires a new as-of time and a separate explicit correction preview. The event identity and kind stay fixed. Preserve the
earlier normalized versions. A manual entry or another active authority
in an overlapping measure, currency, team, channel and period blocks the
batch until the operator explicitly reconciles it. Apply the same rule to
later manual input. Disabled data retains its scope until excluded.

Use the existing workspace lock and confirmation digest. Bind the exact
bytes, target, mapping, projected effect and current workspace revision.
Persist only normalized event changes, coverage and local provenance in
the private journal. Keep paths, raw files and external event IDs out of
saved state and replies. The owner can disable a source, retaining dated
history, then separately exclude that source's contribution. Keep its audit
trail and reject later imports under that ID. A new feed requires review.
No imported event can trigger an assignment, publication or provider call.
