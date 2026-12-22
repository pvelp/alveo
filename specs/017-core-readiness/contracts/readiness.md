# Operator boundaries

Use the current startup and resume inputs. Added explanatory fields are
read-only and convey no authority. Do not copy prompts, thread IDs, paths,
credentials or patch contents into concise summaries. Existing command
approvals, exact manifests, journal identities, freshness checks and
host reservations are mandatory. A restart can reconstruct a decision but
cannot infer whether a remote call was delivered.

## Return from chat

The project-wide decision summary contains only the counts code_tasks,
verified, applied, unresolved and patches_ready. Applied is a subset of
verified. Unresolved is the complement of verified among recorded jobs.
A shared patch counts once. Future tasks stay outside the summary.
A selection decision requires owner input. Reassignment is advisory and
always needs a new, reviewed assignment.

For an already approved chat cycle, host_unavailable=true forbids a
cursor or thread observations. Local checks can proceed until the normal
host refresh boundary. A wait response has no calls or cursor. Reconcile
pending deliveries before proceeding. Recheck host observations after a
restart even if the journal position did not change.
