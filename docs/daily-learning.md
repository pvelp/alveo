# Improve and reuse an agent procedure

Use the development build with the registry extra for signed operations.
These commands reuse the [local Evolution process](cli-guide.md) and its
owner-controlled journal. They never install a Skill or contact a model.

## Learn from accepted Codex work

With learning enabled in the source registration, `team accept` returns a
private `learning` suggestion after a verified patch is applied. Approval
of a preview alone is insufficient. Learning failure leaves the applied
patch intact. Use the same command below for recovery or earlier work.

```sh
alveo learning chat-lessons --root "$SOURCE" --store "$SOURCE_STORE"
```

The command replays ALVEO's local journal. It does not connect to Codex or
read conversations. One owner-applied integration produces one suggestion.
For example, passing tests for two changes and separate reviewer approvals
still require a check of the combined result. Test counts cannot identify
specific test cases or prove that a new Skill improves agent performance.

### Carry recurring practices into the next assignment

When project learning is enabled, `team chat` checks earlier applications as
it prepares a code assignment. After two matching applications the owner
preview includes `practice` with the sample count, source receipts and a
short review reminder. Only the fixed reminder enters the proposed employee
prompt. Check the preview and use the normal approval process. A change to
the supporting receipts or advice invalidates the preview.

To inspect the same evidence without assigning work, run

```sh
alveo learning practices --root "$SOURCE" --store "$SOURCE_STORE" \
  --profile unittest --tasks 1
```

Omit `--store` when startup chose the default journal. Set `--tasks` to
the planned number of tasks. Single changes and groups
match separately. The test profile and its toolchain digest must match.
The report uses up to eight matching owner-applied results among the
latest 64 passing integrations. One integration counts once, even with
several reviewers, repairs or tasks. If at least two results needed repair,
the reminder also suggests checking a regression case before drafting.
Counts describe the sample and do not measure effectiveness.

To turn a recurring practice into a private draft in the development build,
select one matching `source_sha256` and review its license and attribution.
Repeat the same command with `--draft "$SOURCE_SHA" --license "$LICENSE"
--attribution "$ATTRIBUTION"`. The command rechecks recurrence. One source
provides the fixed procedure and its private provenance. The other receipts
support recurrence only. The draft stays on standard output. Continue with
the normal candidate review before any release or activation.

Keep `sources` private. A missing receipt cannot contribute. Cancelled or
invalid evidence suppresses automatic advice. A rollback, revocation,
failed evaluation or withdrawal recommendation for the corresponding
review Skill version also suppresses it. These reminders apply to ordinary
code assignment previews, including Balanced groups. They leave text
assignments, milestone itineraries, reviews and repairs unchanged. They
cannot activate a Skill, grant authority or move data between projects.

### Select a lesson for private review

Review the proposed steps. Select the corresponding `source.source_sha256`
as `SOURCE_SHA`. For later pages, repeat the same `--after-sequence` and
`--limit` on all commands. Preserve these outputs in private storage only.

```sh
alveo learning chat-lessons --root "$SOURCE" --store "$SOURCE_STORE" \
  --setup "$SOURCE_SHA"
```

### Prepare the signers

The setup report contains incomplete templates. It writes no files and
generates no keys. Existing policies must be reviewed before any change.
Keep private keys in the respective owners' or services' secure stores.
Only public Ed25519 keys go into the authority documents.

| File | Location | Decisions to make |
| --- | --- | --- |
| `candidate-authority.json` | Source journal | Verify source license and attribution. All six policy layers start at deny. Each must independently allow intake. |
| `promotion-authority.json` | Source journal | Verify the baseline procedure digest. Pin distinct actor IDs and public keys for the reviewer, grader, human approver and release service. Keep the candidate writer separate. |
| `adoption-owner.json` | Destination journal | Pin the destination owner's public identity. Use the source human identity only for the explicit same-owner mode. |

The templates contain nulls until configured. Do not treat template hashes
as trusted pins. A second key held by the writer cannot supply independent
review. Keep both projects' stores outside their checkouts.

### Review one exact draft

Use only reviewed license and attribution values. Save the private JSON
from the first command in a new protected file referenced by `DRAFT`.
Use the reviewed candidate policy's SHA-256 for `AUTHORITY`.

```sh
alveo learning chat-lessons --root "$SOURCE" --store "$SOURCE_STORE" \
  --draft "$SOURCE_SHA" --license "$LICENSE" --attribution "$ATTRIBUTION"
alveo learning candidate prepare "$DRAFT" --root "$SOURCE" --store "$SOURCE_STORE" \
  --authority-sha256 "$AUTHORITY"
```

Review the returned procedure and reasons before repeating the second
command with `--approve "$RECEIPT_ID"`. This records intake only. The
private source stays bound to its original application receipt. Changed
instructions, mixed scheduler references, cancellation, missing receipts
or changed authority invalidate reuse. Scheduler discovery and delivery
modes still require scheduler evidence.

### Sign the final review as the ALVEO operator

New setup previews select `"review_mode": "operator"` in
`promotion-authority.json`. The user identified by `human` makes **one
review decision** for the exact version. All four signing identities
and keys are distinct.

| Step | Signer | Effect |
| --- | --- | --- |
| `assess` | Technical reviewer (`reviewer`) | Records an independent assessment. |
| `evaluate` | Grader (`grader`) | Compares the baseline and candidate. A failed evaluation blocks review. |
| `review` | ALVEO operator (`human`) | Approves this version for private release. |
| `promote` | Release service (`release`) | Releases it privately while the operator approval is current. |

Each signer uses the exact command bytes from `skills preview` and submits a
detached 64-byte Ed25519 signature with `skills apply`. The grader supplies
the same evidence packet for both operations. After evaluation, set
`PROMOTION` to the reviewed SHA-256 of the promotion authority and choose
a Unix deadline within 24 hours. Inspect the final review locally.

```sh
alveo skills preview "$RECEIPT_ID" review "$DEADLINE" \
  --root "$SOURCE" --store "$SOURCE_STORE" \
  --authority-sha256 "$AUTHORITY" --promotion-sha256 "$PROMOTION" \
  --summary --evidence "$EVALUATION"
```

Check the Skill or Power text, version, comparison, signers and deadline.
The report must match the grader's signed evidence. If you agree, save
the decoded ASCII value of `signing_ascii` without a trailing newline
in a new private file. Only that value is signed. It is also the exact
output of the same preview with both `--summary` and `--evidence` omitted.
Sign externally using your operator identity and submit the decision.

```sh
alveo skills apply "$COMMAND_FILE" "$OPERATOR_SIGNATURE" \
  --root "$SOURCE" --store "$SOURCE_STORE" \
  --authority-sha256 "$AUTHORITY" --promotion-sha256 "$PROMOTION"
```

Check for `approved`. No second `approve` action is accepted. If you
disagree, withhold the signature. Private release, [transfer](#select-a-private-release-in-another-project)
and publication remain separate. Nothing is installed automatically.

**Existing policies.** A policy without `review_mode` keeps the original
`review → evaluate → approve → promote` sequence. Its service signs
`review` and the human signs `approve`. Keep that policy pinned for existing
records. Select operator mode for a new immutable version. A policy change
cannot convert or replay an existing approval.

## Suggest a revision

Select a private candidate JSON with a stable numeric version and exact
independently accepted sources. The project must allow learning and have
a reviewed candidate authority with rights for those sources. Run

```sh
alveo learning improve baseline.json --root . --store "$STORE" \
  --authority-sha256 "$AUTHORITY"
```

ALVEO checks the baseline and reads only matching structured signals.
For example, follow-up feedback adds an independent review step and a
case for missing review. Failed, blocked or skipped tests and a
retrospective requesting improvement have distinct rules. Existing steps
are preserved. No new step means no revision. The proposal increments
the patch version and passes through normal screening and rights checks.

For a specific accepted task, [preview a delivery-based revision](learning-delivery.md).
This requires verified source receipts for every retained reference.

### Find lessons from other completed tasks

To look beyond the sources already listed in the baseline, run

```sh
alveo learning improve baseline.json --discover --root . --store "$STORE" \
  --authority-sha256 "$AUTHORITY"
```

Discovery only reads private records in this registration. A task must
have independent acceptance, an existing `learning capture` record and
structured feedback from `learning observe`. Its frozen feature, skills
and policy lock digests, and registry binding must match a baseline source. The pinned
authority must cover its exact digest with the same license and attribution.
Discovery never records new experience or grants source rights.

Each entry in `lessons` links one proposed step and evaluation case to
an observation kind, label, source event and SHA-256. These observations
remain hypotheses. When feedback repeats, ALVEO prefers a baseline source,
then the most recently accepted matching task. The draft keeps the
baseline sources and adds only those needed for new steps. The existing
eight-source limit still applies. With no new step, discovery returns
`no-change` and omits the draft.

### Evaluate the proposed revision

Keep the output in the private source project. The draft includes source
references. Supply the returned digests to an independent grader. Repeat
the same command with `--evidence evaluation.json` to compare exact baseline and candidate
runs, including unseen fixtures, behavior, security and permissions.
An incomplete comparison fails. A missing packet leaves the result
at `needs-evidence`. A pass is advisory. Submit only the reviewed draft
through `learning candidate prepare`. Technical assessment, independent evaluation, operator review
and release are separate `skills` transitions.

Check `versions`, both procedure digests and `plan_sha256` before using a
comparison. The advisory `next_step` is `collect-evidence` before grading
or `replace-evidence` when the packet cannot support a comparison. A
comparable failure recommends `reject`. Keep the baseline and discard
the proposed draft. A pass recommends `independent-review`. Neither
decision writes to the journal. If the proposed version has since been
released privately, use the operator-signed `rollback` procedure below.

### Read paired results

For complete eligible synthetic evidence, `paired` compares the two versions
on each held-out fixture and repetition. Training projects are excluded.
A missing or invalid pair suppresses the summary. Always read `evaluation`
and `issues` before using the numbers. A failing revision can still provide
useful comparisons.

- `runs` requires a passing result and a pass on every assertion, including
  security and permissions. It counts passes, recoveries and regressions. A regression means
  the baseline passed and the candidate failed on the same pair.
- `assertions` groups paired checks by behavior, security and permission.
  Each declared check counts once per fixture and repetition, even if a run
  has several checks in one category. Missing categories have no observations.
- `scores` shows the two held-out means and the required minimum gain.
  A higher candidate mean cannot excuse a failed permission check.
  A lower mean on any one held-out task across its paired repetitions
  yields `held-out-quality-regression` and blocks the candidate even when
  overall quality rises. A single lower-scoring repeat remains visible
  in `losses`. Mandatory failures always block the candidate.
- `quality` counts wins, ties and losses by score. The mean is the
  candidate score minus the baseline score, averaged over pairs.
  The smallest and largest project means describe observed variation.
  They do not measure confidence in results on future projects.
- `sensitivity` recalculates the mean quality change after dropping
  each held-out project in turn, together with all its repetitions.
  The minimum and maximum are the remaining paired means. If
  `direction_changes` is true, the result can switch from a gain to a
  loss depending on which project is left out. A false value alone
  cannot establish an improvement. This check is descriptive and has
  no effect on promotion.
- `long_context` uses only the behavior assertion named
  `long-context-correctness` in the original evaluation plan. It is
  `null` if no held-out fixture included that check.
- `reported_tokens` sums counts from the supplied observations. The
  separate context benchmark estimates input size. Neither count
  establishes that an employee remembered the right facts.

The command does not run models, verify a real-world cohort or promote
a revision. Keep the underlying fixtures, declared assertions and grader
records for independent review.

## Select a private release in another project

### Check the two projects

Run the setup check before collecting signatures. Add `--same-owner`
when both projects belong to the same person.

```sh
alveo learning check-transfer --root "$SOURCE" --store "$SOURCE_STORE" \
  --target "$TARGET" --target-store "$TARGET_STORE"
```

Read `state` and `blockers` in the JSON report. A successful command can
report `blocked`. The check never creates a store, opens the event database,
prints public keys or grants trust. Even `needs-verified-preview` leaves
`authorized` and `release_checked` false. The signed release must still be
verified against your independently pinned authority digests.

| Blocker | What to check |
| --- | --- |
| Registration or store | Use distinct registered roots and existing private directories owned by you. |
| `source-learning` | Check the source owner's opt-in. The destination can leave experience collection off. |
| A JSON filename | Supply a valid public authority document in the correct store. The daily command never substitutes the `skills adopt` file `adoption-authority.json`. |
| Candidate rights or binding | Review the registration, journal binding, permissions and source licenses. |
| `independent-owner` or `same-owner` | Check the selected mode and the approved public signers. |

For scheduler sources, start with `learning sources` and the
[verified delivery requirements](learning-delivery.md). For an applied
Codex integration use [chat lessons](#learn-from-accepted-codex-work). Review the
candidate and evaluation separately before promoting it privately.
A merged chat patch or a completed task checkbox alone is insufficient.

### Default transfer between independent owners

Use separate project registrations and stores. Provision the destination's
trusted public signer in its private store as `adoption-owner.json`
with `actor` and `key` fields. The key is hex-encoded Ed25519 public
material. Obtain the expected SHA-256 independently from that owner.
Keep the source authority digests and destination signer fixed for each step.

```sh
alveo learning transfer --root "$SOURCE" --store "$SOURCE_STORE" \
  --authority-sha256 "$AUTHORITY" --promotion-sha256 "$PROMOTION" \
  --target "$TARGET" --target-store "$TARGET_STORE" --owner-sha256 "$OWNER" \
  --expires-at "$DEADLINE"
```

1. Choose a Unix deadline within 24 hours. Save only the returned `pin`
   object as a private JSON file. Review the procedure and release digests
   against the approved source release and check the destination.
2. The source human and independent destination owner each sign the exact
   ASCII value of `signing_ascii`, without a newline, outside ALVEO.
3. Replace the deadline option with `--pin selection.json --export-signature
   export.sig --adoption-signature adopt.sig` using detached 64-byte
   signatures. This stores an immutable selection in the destination.
4. Repeat with `--pin selection.json` alone to retrieve the sanitized
   procedure. Every use requires both projects and rechecks the signatures,
   rights, dependencies and withdrawal status. Raw source experience and
   the source journal remain private. Existing locks are preserved.

### One person owns both projects

Use `--same-owner` explicitly at **every step**. In the destination
`adoption-owner.json`, pin exactly the source promotion policy's human
actor and public key. The writer, reviewer, grader and release authority
stay separate. This mode combines only export and acceptance.

```sh
alveo learning transfer --same-owner --root "$SOURCE" --store "$SOURCE_STORE" \
  --authority-sha256 "$AUTHORITY" --promotion-sha256 "$PROMOTION" \
  --target "$TARGET" --target-store "$TARGET_STORE" --owner-sha256 "$OWNER" \
  --expires-at "$DEADLINE"
```

Review the two project scopes, release, version slot, procedure, owner
and deadline in the `alveo.learning-owner-adoption.v1` pin. Save just
`pin` as `selection.json`. Sign the exact ASCII value of `signing_ascii`
outside ALVEO without a newline. Keep private keys outside both projects.

* To adopt, replace `--expires-at "$DEADLINE"` with
  `--pin selection.json --owner-signature owner.sig` using the 64-byte
  Ed25519 signature. Independent signatures cannot be substituted.
* To read, remove `--owner-signature owner.sig`. The approval deadline
  bounds adoption only. Reading still checks the current release and
  signature. The destination stores the signed pin, with no automatic
  installation or access changes.
* To withdraw, have the source human sign the reviewed `skills preview`
  command for `rollback` or `revoke` and submit it via `skills apply`.
  Repeat the read and confirm it fails. Withdrawal blocks future
  resolution. It cannot retract text that someone already read.

### Return to a previous version

After signed rollback, confirm the new pin fails. Select the previously
approved promotion policy and its original destination pin explicitly.
Verify the returned procedure matches the recorded baseline digest.
If the old release or its permissions have been withdrawn, stop. The
resolver rechecks both projects and cannot renew a grant. Both version
histories remain available. [Local proof](../specs/017-core-readiness/evidence/evolution.md).
