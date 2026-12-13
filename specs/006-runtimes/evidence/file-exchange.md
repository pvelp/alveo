# Assigned request exchange and independent acceptance

## Prepare a manual exchange

Use an assigned provider-free request and an approved [private owner snapshot](task-preparation.md).
Keep the project, Workspace store, run journal, empty outbox and return inbox separate.
Provision private directories with mode 0700. Install the registry extra for Ed25519 verification.

The owner reviews the objective and role in the owner snapshot, then provisions
`exchange-authority.json` in the private run journal. Pin its exact SHA-256 from
the trusted owner channel. Never take policy or keys from the return folder.
This example shows the JSON shape for one worker. Replace the angle-bracket fields.
Both public keys must be distinct 32-byte Ed25519 keys in lowercase hex. Keep the
private keys under separate custody. Each layer lists only its authorized operations.
Missing layers fail closed. An empty array denies everything at that layer.

```json
{
  "schema_version": 1,
  "run_id": "<run digest>",
  "owner_packet": "<sha256 from run prepare>",
  "destination": "team-desktop",
  "audience": "portable",
  "worker": {"actor": "alex", "key": "<worker public key>"},
  "reviewer": {"actor": "sam", "key": "<reviewer public key>"},
  "outputs": ["answer.md"],
  "layers": {
    "platform": ["read", "export", "return", "review"],
    "user_org": ["read", "export", "return", "review"],
    "project": ["read", "export", "return", "review"],
    "role": ["read", "export", "return", "review"],
    "skills_powers": ["read", "export", "return", "review"],
    "task": ["read", "export", "return", "review"]
  }
}
```

The worker must be the current assigned employee. The optional `parent` is a
distinct current request run ID in the same project and journal. Choose
`desktop-local` only for an authorized relative source reference. The portable
audience excludes the reference and rejects embedded slash paths. Both audiences
include the text of the single reviewed request. Neither includes other sources,
private directory names or runtime permissions. The v2 manifest lists the request
hash, input estimate in bytes, assignment, policy, output names and criteria.

From the project directory, set the shell variables for these paths and digests.
Review the preview, including its destination, audience and packet hash. Use the
two separate returned approval values only after both decisions.

```sh
exchange_request() {
  alveo run exchange "$RUN" --store "$STATE" --workspace-store "$WORKSPACE" \
    --outbox "$OUT" --authority-sha256 "$PIN" --json "$@"
}
exchange_request
exchange_request --approve "$APPROVAL" --approve-destination "$DESTINATION_APPROVAL"
exchange_request --check "$SHA"
```

The approved packet appears only in the outbox. `SHA` is its own SHA-256.
Keep the ready receipt's `event_id` for the worker. Staging confirms no delivery,
client entitlement, folder mount or cloud transfer. The 24-hour validity window
starts at owner preparation. To retire the exact file, even after expiry or
withdrawal, use `alveo run exchange "$RUN" --store "$STATE" --outbox "$OUT" --remove "$SHA"`.
Edited files survive cleanup. Copies outside the private outbox remain the
operator's responsibility.

## Check returned work

Place a signed UTF-8 `result.json` of at most 16 KiB and its declared artifacts
in the separate private inbox. Use one to eight distinct lowercase, single-component
Markdown or text filenames from the authority, each at most 64 KiB. No links or
group-writable files are accepted. Input is data only. ALVEO never executes or
merges these files. The following Python fragment describes the worker's signing
contract with a separately held Ed25519 private key and the JSON ready receipt.

```python
import hashlib
import json
import time

body = {
    "schema_version": 1,
    "package": ready["sha256"],
    "run_id": ready["run_id"],
    "previous": ready["event_id"],
    "actor": ready["employee"],
    "state": "review",
    "source_sha256": ready["source_sha256"],
    "base_revision": ready["base_revision"],
    "changes": [{"name": "answer.md", "sha256": hashlib.sha256(answer_bytes).hexdigest()}],
    "satisfied": ready["criteria"],
    "unresolved": [],
    "blockers": [],
    "next_action": "review",
    "submitted_at": int(time.time()),
}
raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
signature = private_key.sign(b"alveo-exchange-v1\x00" + raw).hex()
document = json.dumps({"body": body, "signature": signature})
```

Use `exchange_request --check "$SHA" --inbox "$IN"` to validate and journal the
submission. Progress reports may use `in-progress` or `blocked` with partial outputs
and criteria. Supply stable IDs for unresolved work, blockers and next action.
A blocked report needs a blocker. Every update names the immediately preceding
receipt. The limit is 64 signed receipts per packet. Review requires all declared
artifacts and criteria in order and no open work. It remains pending.

For acceptance the independent reviewer inspects the exact bytes and evidence,
sets `actor` to the reviewer ID, `state` to `done`, `previous` to the review event ID,
and updates the next action and timestamp. Sign the new body using the reviewer's
own key. Repeat the inbox check. A plain check revalidates the signed receipt
chain and current request. Supply the inbox again to compare present artifacts.
A mismatch needs human reconciliation. Preserve the old evidence and reissue
with a new approved snapshot for changed work.

The signed acceptance covers only the specified files for this request. It cannot
change a source, close a Spec Kit task, publish anything or authorize a worker.
The authoritative project and employee come from the stored assignment. The
journal holds signed metadata and digests, keeping artifact bytes in the inbox.
The trust model assumes cooperating local processes, an owner-controlled clock,
trusted journal and independently held keys. Automated text checks supplement
the owner's review. The entitled-client exercise remains in T014.

## Verification

On 2026-12-12, 187 tests passed with no skips on macOS ARM64, Python 3.13.8.
These included 33 exchange tests, old native projections and privacy checks.
The focused run used disposable Git repositories, actual Workspace bindings,
Ed25519 signatures, private files and the local SQLite journal through the CLI.
Ruff lint and formatting and strict mypy passed for the changed implementation.
No remote service was contacted and no content was transferred.

```sh
.venv/bin/pytest -q --tb=short -rs tests/integration/runtimes \
  tests/contract/runtimes tests/security/test_privacy_flow.py
```

The checks covered distinct content and recipient consent, single-copy instructions,
path and secret screening, denied policy layers, expiry, withdrawal and edited
file preservation. Acceptance tests rejected stale source bytes, a changed artifact
between submission and review, unauthorized signers, links, path traversal, missing
criteria, future times and stale predecessors. Two concurrently submitted branches
against one predecessor yielded one committed event. Replaying a signed decision
returned the same receipt. No artifact body or request modification was necessary.

Review identified an inaccurate estimate, contradictory criterion claims and
reserved device filenames. Regression tests reproduced each case. The CLI now
reports the rendered package byte count separately from the owner snapshot size.
Contradictory claims and device names fail before journal advancement.

This evidence covers local audience policy and explicit export of one owner-approved
request. The broader network and secret-resolution controls in 002 and live client
qualification in T014 remain independent. They cannot be inferred from local results.

| Reviewed input | SHA-256 |
| --- | --- |
| `src/alveo/providers/runtimes/exchange.py` | `ad84936e10b31281d770967a183cda2ece15160064dcb73b4233329943a8ee0d` |
| `src/alveo/providers/runtimes/exchange_returns.py` | `d4afd096777b310ef147f25a4e1f9d461a944d6bee44882b9e1f316c37e14e81` |
| `src/alveo/cli/runs.py` | `b47350d5830979658ea60f1ea602a4979db4ceed70a807d23794596a12060cad` |
| `src/alveo/orchestration/task_files.py` | `ec93c8c6c3bb3f08652eb7faa23287a70073f983bef1d4bb4ae671838454fcf1` |
| `src/alveo/providers/runtimes/_packet_store.py` | `6214c58e8cd09e5e48376aa80bd9e428900e077d860f800e55872a567f3f7ec6` |
| `src/alveo/providers/runtimes/task_packet.py` | `5963c53b5ed308673a9d263446a02fa80e9c71c0f2967f617f8ac14dc513bbbe` |
| `tests/integration/runtimes/test_exchange.py` | `98c8dcca35e99f48e48fb6a8f46096d538ea3744ecddcbd6f71d571854522dae` |
| `specs/006-runtimes/spec.md` | `58180d6f13fd149300d8faa145c5040f7b757a1d7c2db6d51afd330aa5a7848c` |
