# Runtime admission and bounded process verification

The [shared local run](../../002-security/evidence/broker-boundary.md) records 196
passing checks, exact commands, environment, independent review and input hashes.
The profile contract uses synthetic verifier responses. The process integration
uses real disposable Python children. Both provider formats use scripted responses.
No vendor, native credential helper or OS isolation profile was qualified.

## T002

FR-006-002 and FR-006-003. The initial contract test failed because the admission
port had no independent runtime receipt. The coordinator now joins fresh runtime
and isolation evidence for the same host, executable identity, configuration,
version, workload and boundary. The runtime verifier must authenticate the evidence,
verify executable content, entitlement, supported flags and measured capabilities,
and check revocation. The enforcement verifier independently checks the required
controls. A receipt structure carries the verifier's observations and has no
authority when supplied by a worker.

The synthetic contract matched the reviewed combination and rejected partial or stale
receipts, changed executable or configuration, absent version, unknown or unsupported
capabilities, missing flags and unavailable enforcement. Process admission adds the
actual selected command flags to the minimum profile requirements. The
[read-only inventory](local-preflight.md) still treats installation paths and help
captures as hints. The project ships no verifier credentials, vendor receipts or
execution grants. A matching admission is only one prerequisite for dispatch.

## T003

FR-006-001, FR-006-003 and FR-006-007. The first process checks failed on the missing
transport. A cleanup regression reproduced Darwin reporting a permission error for
a group with only an exited leader. The runner now reaps the leader and checks that
the group disappeared in that case. The tests observed the following behavior.

- A real child consumed 200,000 input bytes while producing diagnostics. It received
  the selected working directory and no inherited test secret. The diagnostic marker
  was absent from plan and result representations. Commands use direct argv. The
  environment contains a fixed locale and either a dedicated private HOME or
  `/dev/null`. The process receives no ambient API keys.
- Bounded concurrent pipes limit input and output to 1 MiB each, stderr and individual
  records to 64 KiB, and the parser to 2,048 records. Malformed or unfinished UTF-8,
  missing terminal records, overflowing streams, timeout and nonzero exit withheld
  the terminal result and artifacts. A changed schema or executable stopped launch.
- Cancellation stopped a parent and its same-group descendant before a delayed file
  write. A terminal record without process exit could still be cancelled. A later
  cancellation left the completed result unchanged.
- Codex and Claude adapter fixtures required the consumer to acknowledge the start
  event while the child was running. Early collection was denied. Exit 0 exposed a
  validated proposal, session and usage. Exit 7 withheld the proposal despite valid
  output. Cleanup closed access. These tests use no provider software or accounts.
- A durable claim precedes launch. A successful process receipt covers the invocation
  only. Failed or cancelled runs and post-dispatch configuration drift left the effect
  unknown. Reopening the journal blocked replay. An interrupted claim also requires
  independent reconciliation before another attempt. The journal stores references
  and digests, excluding raw prompts, stdout, stderr and proposed content.

## Enforcement limits

The host must keep executable and directory paths immutable through launch and
exclude ambient configuration. The verified boundary must restrict egress, sockets,
mounts, host credentials, resource consumption and descendants that leave the process
group. Private HOME requires independent approval and enforcement. A selected
`--settings` also requires the `native-api-helper` control for an immutable,
approved helper in the isolated worker. Static flags cannot prove these guarantees.

The coordinator must surface live configuration, account and credential changes in
the binding, invalidate receipts and signal cancellation for active work. A final
authority check withholds results after observed drift. The process runner cannot
undo a disclosure or detect a credential change hidden by its verifier. Unknown
remote effects need separate receiver evidence. Linux, WSL2, authenticated sessions
and actual isolation controls remain outside this local result.
