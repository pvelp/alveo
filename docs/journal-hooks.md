# Declarative journal hooks

Use hooks with a registered Spec Kit project or a registered project using local requests
without a specification provider. Select its existing private run journal. The
local owner reviews each policy revision. A pre-hook can veto an exact capability and
operation in the normal effect claim path. It cannot confer permission. A post-hook
records a redacted observation of an exact committed event kind, with a pointer to the
original event and no copied payload.

Subscribe to `run.planned` and `run.cancelled` to observe local request intake. Each
observation belongs to the project registration that approved the hook policy. Reattaching
the same project requires a new policy review.

Save a policy such as `hooks.json` in the project.

```json
{
  "schema_version": 1,
  "pre": [
    {"id": "freeze-contracts", "capability": "contracts", "operation": "update"}
  ],
  "post": [
    {"id": "observe-receipts", "kind": "effect.consumed"}
  ],
  "timeout_ms": 1000,
  "max_retries": 3,
  "max_causation": 16
}
```

```sh
alveo hooks configure hooks.json --store ../run-state
alveo hooks replay --store ../run-state --limit 16
alveo hooks status --store ../run-state
```

To configure the reviewed policy, repeat the first command with `--approve-plan` and the
preview digest. A new revision starts its replay after the configuration event. Replay
processes at most 64 matching events per invocation. It records progress in the journal
and reuses committed observations after interruption. Hooks cannot subscribe to hook events.
Events with unavailable or excessive causation are recorded as blocked observations.
Drain pending observations before replacing the active revision. Policy approval also binds
the workspace registration instance. The journal checks write deadlines before commit and
uses the remaining time to bound SQLite lock waits.

## Choose the event to observe

Use the same private journal for the producer and the hook policy. A single committed
transition can match multiple labels. Each subscribed rule receives its own durable
observation. Use a separate ID for each rule. A replay observation cannot grant access,
approve work, activate a Skill or authorize publication.

| Post-hook kind | Source and meaning |
| --- | --- |
| `project.attached` | First attachment of the current registered checkout to this hook journal during an approved `hooks configure`. A later reconfiguration of the same registration reuses that receipt. |
| `task.created`, `task.ready`, `task.started`, `task.before_complete`, `task.accepted`, `agent.failed` | Committed scheduler transitions. Entry into review produces `task.before_complete`. Independent acceptance remains a separate gate. |
| `team.proposal`, `approval.requested` | Two views of one local request. Add `--request-review` to `alveo workflow decision` for a pending recommendation. Omit `--action`, `--approve` and `--step`. The request records a digest only. The owner still reviews and records a decision separately. |
| `tool.before_call`, `tool.after_call` | A committed broker dispatch claim, then an applied, unapplied or uncertain receiver outcome. Inspect the source kind for the outcome. A claim alone cannot prove delivery. |
| `artifact.stale`, `file.changed`, `spec.changed` | A committed knowledge reconciliation batch. File and specification labels require observed changed bytes. An unavailable source alone only marks the artifact stale. These events cover tracked dependencies and outputs. |
| `context.compacted` | Successful leased context assembly after optional examples were removed to meet a byte budget. |
| `memory.before_write` | Proposed private experience capture or observation after consent checks. The attempt may be denied. |
| `skill.proposed`, `skill.released` | A sanitized Skill enters private review or reaches signed private promotion. A proposal conveys no activation right. A historical promotion receipt cannot establish current authorization. |
| `release.verified` | Add `--record-verification` to `alveo audit release` to retain the digest of a successfully prepared record. The default verification remains read-only. No upload occurs. |

To stop new experience captures and structured observations, add the following object
to the policy's `pre` array and approve the updated policy.

```json
{"id": "pause-learning", "capability": "memory", "operation": "write"}
```

The check runs before the experience write, including scheduled captures. A policy
change before commit forces fresh validation. An existing record remains readable
under its original access rules. The redacted attempt and denial remain available
for auditing. The hook system runs built-in checks and journal observations only.
It does not load executable project hooks or send external notifications.
