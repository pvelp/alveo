# Declarative journal hooks

Use hooks with a registered Spec Kit project and its existing private run journal. The
local owner reviews each policy revision. A pre-hook can veto an exact capability and
operation in the normal effect claim path. It cannot confer permission. A post-hook
records a redacted observation of an exact committed event kind, with a pointer to the
original event and no copied payload.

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
