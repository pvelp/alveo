# Suggest a procedure from an accepted delivery

Use the [private improvement workflow](daily-learning.md) with a stable
Skill or Power baseline. The project must already allow learning. Select
one captured scheduler acceptance in the original journal. Set
`ACCEPTED_EVENT` to its `scheduler-…` event ID. The reviewed authority
must cover that event and the baseline sources with matching license
and attribution.

```sh
alveo learning improve baseline.json --root . --store "$STORE" \
  --authority-sha256 "$AUTHORITY" --delivery "$ACCEPTED_EVENT"
```

This optional preview checks the historical result, independent review
and verification receipt against the accepted package. The run must still
be valid. An ordinary review reference, a chat patch or a completed
checkbox alone cannot supply this proof. The command does not collect
new observations or read an employee's conversation.

The suggested procedure records the verified result and independent
review together for the same task version. Its evaluation case checks
that a review for another version fails. When the same issue was reported
on a second verified task, the preview can add a further step and test
case. For example, two `test-outcome` observations labeled `failed` suggest
comparing failed tests with the baseline. Repeating an annotation on a
single task does not count.

The preview preserves every baseline source. Each must have an independent
verification receipt and a valid run in the same feature, with matching
frozen policy, Skills and registry bindings. A cancelled, unverified or
incompatible baseline source blocks the entire preview. Other tasks outside
the baseline can contribute only if they also qualify.

A recurring lesson cites both sources and remains a hypothesis.
The independent verification applies to the
accepted results. It does not certify the owner's explanation for an error.

Keep the output private. The `lessons` and `draft` fields contain source
references. Inspect the generalized text in `preview.procedure`. Power
dependency pins carry over unchanged. If all proposed steps already
exist, the command returns `no-change`. A new draft needs evaluation
and the usual separate review before any release.

Omit `--delivery` to skip this mode. The existing `--discover` option is
a separate selection. Disabling project learning prevents the preview.
No report changes the journal, installs a procedure or enables reuse.
