# Core compatibility review

ALVEO is in public beta. The owner-approved baseline flags changes for review before the
first stable release. It does not declare existing experimental integrations
stable. Start with [CLI usage](cli-guide.md) or [team setup](team-library.md).

| Interface | What the local checks compare | Additional evidence needed |
|---|---|---|
| CLI | Command paths, visible arguments, aliases, defaults, required flags, types, choices, counts and numeric bounds | Review behavior, exit status, prompts and JSON consumers on representative installed versions. |
| Configuration | All nine generated manifest schemas, including defaults and examples | Load older valid documents and preserve user-owned files through migration and rollback. |
| Project chat | Startup request, actions, cycle and journal event schemas | Reopen existing journals and verify current grants, pending work and duplicate prevention. |
| HTTP | Checked-in sidecar v1 OpenAPI document | Compare generated routes, authorization and streaming behavior with supported clients. |
| MCP | Separate input and output schemas for base tools, workforce readers and owner decisions | Verify protocol negotiation, identity, scope withdrawal and explicit approval. |

## Reviewing a change

Run with the locked development dependencies and optional MCP and sidecar
extras available in the local environment.

```sh
.venv/bin/pytest -q tests/contract/test_public_surfaces.py tests/contract/test_schema.py \
  tests/contract/sidecar/test_mcp.py tests/contract/sidecar/test_http_api.py \
  tests/contract/sidecar/test_ag_ui.py tests/contracts/test_canonical_ports.py
```

[The contract test](../tests/contract/test_public_surfaces.py) compares the
installed parser definition and schema generators with a [versioned snapshot](../tests/contract/public-surfaces.json).
MCP fingerprints live in the [optional host suite](../tests/contract/sidecar/test_mcp.py).
A difference identifies a surface to inspect. Compare both definitions in
detail, document affected clients and test the old inputs before changing
an expected value. Check migration and recovery for a breaking change.
Preserve existing grants. The owner reviews material contract decisions.

A matching digest alone cannot establish semantic compatibility. In
particular, usage examples, error text and hidden CLI options may change
without altering the command fingerprints. See the [qualification record](../specs/017-core-readiness/evidence/interfaces.md).

## Foreground chat sessions

[ADR-077](project/adr.md#adr-077--reusing-the-coordinator-process) adds
`--session` to `alveo team chat` for clients with a private duplex pipe.
The flag defaults to false. Omitting it preserves the one-command parser,
output and exit codes. A session binds to the first journal, registration
and team. Use the same coordinator for the entire session. Read the
response before writing the next request. Send UTF-8 JSON Lines, with
at most 512 KiB before the newline per line. Close stdin to exit.

```json
{"command":{"action":"status"},"timings":true}
```

The response wraps the normal output under `result`. For an approved
operation put its exact digest in the optional frame field `approve_plan`.
No approval carries over. Invalid requests terminate the session with a
nonzero exit code. On disconnect or error use the original one-shot
`--status` and reconcile pending operations before continuing.
Older clients can keep using the one-shot interface. Downgrade by
closing the pipe and resuming from the journal.

Optional `timings_ns` contains monotonic durations for decoding, validation,
coordination and total processing before serialization. History loading
and journal append times are nested in coordination and accumulated per
request when present. Do not add nested durations together. Host waits,
output flushing and model calls are outside the measurement. No timings
are saved to the journal.

For Balanced continuation use `cycle` instead of `command`, passing the
same object as `team coordinate --chat`. The whole frame before the newline
must fit 65536 bytes. No approval field is allowed. The same runner lease,
cursor checks and host availability rules apply. When present, `replay`
and `checks` report cumulative journal replay and local test durations
within coordination. Test time may include history reads.

## Adaptive execution

[ADR-078](project/adr.md#adr-078--adaptive-authorship-and-bounded-follow-up)
adds optional Balanced assignment fields. The following example previews
an existing source change in a host that can run tool-free author turns.
Supply the actual coordinator and current roster snapshots.

```json
{
  "action": "assign",
  "mode": "balanced",
  "request": "change.md",
  "code": {"change.md": {"editable": ["app.py"], "context": ["test_app.py"]}},
  "coordinator_author": true,
  "repair_limit": 2,
  "mutation_checks": true
}
```

The example omits host identifiers. The preview names the selected recipient.
Only a host capable of isolating a text-only author turn may request
`coordinator_author`. Handle a reserved `propose_in_coordinator` locally.
Observe its real turn once. A worker handles ineligible work. The separate
reviewer, integration check and owner acceptance remain required.

[ADR-079](project/adr.md#adr-079--exact-replacements-in-balanced)
adds an optional preview outcome for the same coordinator assignment.
A unique [exact line replacement](cli-guide.md#adaptive-balanced) can
return `local_edit` (path, one-based line, before, after), `proposal_sha256`
and an empty `calls` list. Approve only the reviewed digest. The response
state is `recorded` with a group. Continue the group normally. The proposed
receipt has a null turn and identifies local preparation. No author message
is pending. There is no new event type. Use a host that understands this
outcome before selecting coordinator authorship. Older hosts should omit
the option. A subsequent repair still requires a genuine author turn.

A new Balanced team can set `repair_limit` on startup (0–2). The default
project limit is one. Assignment defaults to one even with a higher ceiling.
The lower limit applies. A repeated proposal on a two-repair grant stops it.
Old groups retain their approved limit. A new approval cannot extend them.

`mutation_checks` requires one explicit unittest scope. The grant pins the
runner in `mutation_profile`. Passing author checks record `mutations`
only when selected. An empty array indicates unsupported edits. At most
three changed expressions are sampled. A kill requires an assertion failure
and matching test counts. A survivor needs inspection. Other results may
be inconclusive. A lost execution blocks continuation. Samples never replace
the ordinary tests or independently justify accepting a change.

Default requests omit the new fields on serialization. Existing journals
remain readable. Older strict readers cannot consume new opt-in records.
Keep a compatible reader with an opted-in journal. Finish pending groups
before changing clients. Never strip fields or replay an approval.

## Grouped work and evidence continuity

[ADR-080](project/adr.md#adr-080--grouped-proposals-and-evidence-continuity)
adds opt-in chat commands and journal records. Existing assignments still
use distinct workers. On a new Balanced assignment, `group_author: true`
allows two or three ready parallel Spec Kit tasks for one named worker.
Use explicit scopes and one profile. Show the combined message to the
owner. A single token binds the reply, a JSON object keyed by task ID.
A `group-report` records the separately checked proposals together.
Review, repair and integration still use task-level evidence.

A single noncritical review finding with valid analysis, path and line
but no excerpt can return `reference-required`. The same reviewer can
complete the excerpt once. Use action `reference` with the original
coordinator, token and current idle thread. Require a separate preview
and approval. A changed assessment stops continuation. Keep a client
that supports the new `reference` and `group-report` journal records.
An older strict reader cannot resume a journal containing these records.

Use `{"action":"status","memory":true}` for at most 32 current outcomes.
This optional projection excludes pending and stale results. Use regular
status to reconcile. The new `registry import-skill` command only imports
inactive text. See the [local import guide](../specs/022-efficient-teams/evidence/import.md).

### Feature 023 · Review continuity

[ADR-081](project/adr.md#adr-081--adaptive-review-and-recovery-in-balanced)
adds optional strict booleans `parallel_review` and `review_recovery` on
new Balanced assignments. Both default to false. A grant can persist
`reviewers` (task ID to bound chat ID) and `review_recovery`. A failed
review report can carry `reassess: true` once for the grant. This keeps
the revision pending independent assessment. An explicit stop still
appears in history. The original reviewer field remains the primary
reviewer. Hosts must handle every call returned by a review reservation
and match each observation to its token and thread.

Legacy grants keep their original recipients and limits. Defaults are
omitted on serialization. Update strict readers before enabling these
options. An older client cannot resume the new records. Complete the
group using a compatible version before rolling back and retain its
private journal. See the [host workflow](cli-guide.md#review-independent-changes-from-chat).

### Decision context and participating roles

[ADR-082](project/adr.md#adr-082--reviewed-decision-context-and-minimum-participation)
adds optional `assign.review_from` for one fresh Balanced code job. Its
preview includes `review_context` with source, SHA-256, text and reviewer.
The grant retains a `decision` pin with the source task, proposal token,
parent digest and fact hash. Marked objectives can produce a
`decision_objective` digest on the code pin. No decision text is stored in
the grant. The optional `team` preview summarizes route, reason, participants
and reviewers. Hosts must bind approval to the new preview digest. Existing
unmarked messages omit absent fields. Upgrade strict journal readers before
creating marked assignments. Finish those groups before downgrading.

### Incomplete review detail

An incomplete review can return an optional `gap` from the fixed set in
the [CLI guide](cli-guide.md#understand-an-incomplete-review).
`unspecified` is an output fallback for legacy receipts only. Unknown
values and prose are rejected. An omitted reason preserves the previous
journal shape. Strict event readers must support the new optional field
before resuming a group that records one.

### Behavioral evidence

[ADR-083](project/adr.md#adr-083--evidence-before-independent-review)
reserves `assign.review_from: "auto"` for unique named references and
adds optional `assign.behavior_checks` (strict boolean, default false).
The `behavior` preview lists source, example, coverage, public and
supplemental counts and SHA-256. A grant and its successful test and
integration events carry the same `behavior` digest. Older grants omit
the field. Refresh previews and upgrade strict readers before using this
option. Complete open groups before downgrading. See the
[guide](cli-guide.md#check-one-example-before-review).

[ADR-084](project/adr.md#adr-084--bounded-recovery-and-overlapping-delivery)
adds optional strict booleans `combined_checks`, `coverage_recovery` and
`overlap` on new Balanced assignments. All default to false and are omitted
when false. Combined previews include `combined_tests`. Conditional recovery
adds `reserve` with example, trigger, count and digest. Grants pin the
initial `bundle` digest and optional `reserve` digest. Passing executions
record the active digest in `bundle`. Overlap grants record `overlap: true`.
Existing grants cannot acquire these options. Upgrade strict readers before
opting in and [preview a new group](cli-guide.md#recover-a-coverage-gap).

[ADR-085](project/adr.md#adr-085--actionable-independent-assessment)
adds the strict opt-in `evidence_review` to a new Balanced assignment
and its grant. False is omitted. Review reports can include one typed
`scenario` on an insufficient-coverage stop or `advice` on an explicit
approval. Each uses `path`, positive integer `line` and a finite
[`kind`](../src/alveo/orchestration/review_gap.py). The current code
status exposes these details on the relevant attempt. Upgrade strict
readers and preview again before opting in. Older grants retain their
original prompts, evidence selection and response format.

[ADR-086](project/adr.md#adr-086--checked-repair-and-repeated-delivery-measurements)
adds optional `repair_check` on new single Balanced assignments. Grants
pin the string and `repair_digest`. The preview contains the exact suite.
An activated check journals a `reproduction` event with the proposal
token, snapshot, check digest and state (checking, reproduced or blocked).
A confirmed repair reservation returns `reproduction: verified`.
Upgrade strict readers first. No check is added to existing grants.
On eligible idle teams `availability.reuse` reports the verified roles,
profile and preflight requirement. The coordinator can suggest test or
review during an approved overlap window.

[ADR-087](project/adr.md#adr-087--minimal-plans-and-bounded-waiting)
keeps the existing command and grant formats. Balanced availability can
accept an explicit `code` map for one to three existing edits. Use the
returned `availability.assignment` with its ordinary `plan_id`. An
independent new-file pair can instead offer `availability.pipeline`,
with its own `settings`, `reviewers` and `plan_id`. Neither identifier
authorizes a send. Resume and chat cycle may add `wait_guidance`.
The optional paired Office input accepts local [attention intervals](cli-guide.md#compare-operator-effort-in-office).
The separate three-arm campaign reader still requires manual totals.

[ADR-088](project/adr.md#adr-088--required-project-regressions) adds the
optional `required_checks` list and `use_known_checks` selection to fresh
Balanced assignments. Grants record the resolved examples and
`required_digest`. Tests and integration record individual outcomes
by suite identity in `required_results`. Missing or incompatible evidence
blocks replay. The fields default to omitted. Existing conditional
`repair_check` grants keep their original trigger. Upgrade strict readers
before enabling these [project checks](cli-guide.md#require-known-examples-before-review).


## Interactive Office (ADR-092)

Under ADR-093, `alveo office [DIRECTORY]` opens a foreground pixel Office
for a universal project or the default software team. The positional directory
and `--root` are mutually exclusive. Both default to the current directory. [Session options and client prerequisites](universal-projects.md#interactive-office)
apply to the development build. The private page protocol is internal.
Existing `alveo team office` exports retain their command and defaults.
