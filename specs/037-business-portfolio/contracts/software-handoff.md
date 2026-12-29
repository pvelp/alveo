# A business request with signed revision feedback

[US2 / SC-02a](../spec.md#us2--fr-037-02--p0--direct-the-work) ·
[ADR-101](../../../docs/project/adr.md#adr-101--business-brief-and-signed-software-feedback)

Design only. A travel agency can request a new offer page. Its owner wants
to know which revision contains the change. The company must not gain the
ability to edit or inspect the website repository. No new transport, path
reader, API or public schema is part of T017.

## Control flow

1. The business owner selects one already accepted brief and its acceptance
   criteria. Show the exact, screened outbound text, intended software
   registration, responsible role and expiry. Reject private fields.
   Hash the approved bytes. No folder, employee history or other documents
   accompany it. An expired or superseded brief invalidates the plan.
2. The destination operator separately opts into receiving requests for one
   registered project from one company. Before work, show the selected
   request, base revision, intended local task and permissions. If the
   receiver has no approved intake binding, transfer nothing. Even a single
   owner must make both scope decisions. No auto-discovery.
3. Reserve a random, single-use 256-bit request identity durably at the
   sender. Target reservation is keyed by the two registrations and that
   nonce. A second delivery of identical bytes returns the existing intake
   state. Different bytes under the same identity stop for investigation.
   Never assume a distributed transaction. An interrupted or uncertain send
   stays pending until status is reconciled through the authorized binding.
4. Only the target coordinator can create or link one work item in its
   existing canonical backlog. Existing software grants, isolated tests,
   independent review, owner acceptance and the apply boundary still apply.
   The company keeps an opaque reference. Acceptance of a brief is neither
   test evidence nor consent to change software.
5. The destination verifies the exact applied revision and test, review
   and acceptance records locally. Its separately pinned signing identity
   signs one terminal outcome. Only an authoritative refusal may be signed
   as rejected. Unavailable evidence, busy, pending, timeout, an uncommitted
   patch or an unknown outcome is never translated into a terminal outcome.
   An applied revision conveys no deployment, publication or commercial claim.
6. Recheck both grants, source freshness and signer status under the
   receiving journal lock. Show verified feedback and a separate decision
   to the operator. Store only its digest and scoped outcome against that
   request. A later source or policy change marks it historical. Withdrawal
   stops new work and invalidates outstanding grants, retaining prior history.
   It cannot undo already applied software or recall bytes already delivered.

## Proposed verification boundary

Canonical bytes are UTF-8 compact JSON with sorted ASCII keys and ASCII
escaping, no whitespace outside strings or duplicate or extra keys. Each
pin uses a full lowercase SHA-256 digest. The local approval challenge has
exactly these fields, reconstructed from trusted current state.

| Field | Binding |
| --- | --- |
| company, software | Separate immutable registration instance and configuration pins |
| brief, task | Approved brief bytes and scoped work reference with acceptance criteria |
| base | Reviewed target base commit, 40 or 64 lowercase hexadecimal characters |
| policy | Both time-bounded decisions, disclosure, allowed feedback and pinned target key |
| nonce, expires | Unique request identity and exclusive UTC Unix-second expiry |

The signed feedback has exactly four fields. The request is the SHA-256 of
the canonical challenge. The result is applied or rejected. Revision is
a different full commit in the same object format for applied work, null
for a refusal. Evidence is the digest of the target's private decision and
verification inventory. The target must check revision existence and
lineage before signing. Neither a hash nor a signature proves code quality.

Sign the fixed ASCII prefix `alveo.company.revision-feedback.v1`, one
zero byte and the canonical feedback (at most 1,024 bytes). Verify the
detached Ed25519 signature with the pinned receiver key. Never accept a key
from the receipt. Use the existing strict decoder and verification primitive.
Do not accept a promotion, release or chat approval signature in this domain.
Keep untrusted payloads out of logs. Recognize an identical terminal digest
as a no-op, reject a conflicting second receipt, and reconcile missing ones
without sending work again. Record feedback and deduplication together.

## Design checks

Run `python -m pytest -q specs/037-business-portfolio/evidence/test_revision_feedback.py`
with the registry extra. The [executable examples](../evidence/test_revision_feedback.py)
use ephemeral signing keys, synthetic approval pins and no project data.
They test validation of already-assembled inputs. They do not prove transport,
operating-system isolation, target Git lineage, durable reservation, revocation
propagation or execution. Those require an implementation decision, independent
review and crash tests with two disposable registrations before any live trial.
