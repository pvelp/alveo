# Implementation plan

[Spec](spec.md) · [Tasks](tasks.md) · [Previous results](../026-overlapped-delivery/evidence/comparison.md)

Bind the optional strict evidence_review flag to a new Balanced assignment
and its grant. Validate typed responses against the postimage before journal
commit and on consumption. Store only bounded structured details in status.
Keep legacy readers on their current grants. Document reader upgrades.
Build deterministic summaries and branch selection independently of response
validation. Bind recovery to the recorded reason and the exact reserve.
Use test-first implementation, independent review and offline Docker
rehearsals. Freeze wheels, public and withheld fixtures and workload scope
before live turns. Never publish or apply project patches.

Owner approval on 2026-12-21 covers synthetic ephemeral Codex sessions
without model tools, with isolated offline Docker checks. Up to 227 work
turns and 24 greetings total. No silent retries. Run timing arms sequentially.
See [protocol](evidence/protocol.md).
