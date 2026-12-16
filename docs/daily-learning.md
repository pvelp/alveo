# Improve and reuse an agent procedure

Use the development build with the registry extra for signed operations.
These commands reuse the [local Evolution process](cli-guide.md) and its
owner-controlled journal. They never install a Skill or contact a model.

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
through `learning candidate prepare`. Signed review, evaluation, approval
and release are separate `skills` transitions.

### Read paired results

For complete eligible synthetic evidence, `paired` compares the two versions
on each held-out fixture and repetition. Training projects are excluded.
A missing or invalid pair suppresses the summary. Always read `evaluation`
and `issues` before using the numbers. A failing revision can still provide
useful comparisons.

- `runs` requires a passing result and a pass on every assertion, including
  security and permissions. It counts passes, recoveries and regressions. A regression means
  the baseline passed and the candidate failed on the same pair.
- `quality` counts wins, ties and losses by score. The mean is the
  candidate score minus the baseline score, averaged over pairs.
  The smallest and largest project means describe observed variation.
  They do not measure confidence in results on future projects.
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
