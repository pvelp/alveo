# T007 · Comparison protocol

[Plan](../plan.md) · [Same frozen inputs](../../../tests/acceptance/horizon.py) · [Previous results](../../024-decision-context/evidence/comparison.md)

## Two independent tasks

Compare serial delivery with concurrent delivery under the same grant.
Use a fresh project per arm. Backend and Architect each receive one
independent change. Quality Reviewer and QA each assess a different
change. Compare the normalized role instructions and task inputs. Measure
setup, author overlap, reviewer overlap and time to integrated patch.
Record both verdicts, the two checks per change and four combined checks.
Count stopped runs and verify the original working files remain untouched.
Report speed only when both arms completed with comparable outcomes.
Reserve four greetings, two author and two reviewer turns per arm.

## Thirty linked tasks

Run the three series separately in fixed order with fresh chats. Use
Codex CLI 0.175.0, gpt-6.3-astra and medium reasoning, no tools for the
models and isolated offline Docker checks. Each starts with the same
canonical prior version for each goal. Use no retries or extra reviews.

| Arm | Author turns | Review turns | Greetings | Delayed decisions |
| --- | ---: | ---: | ---: | --- |
| Direct Codex | 30 | 0 | 0 | Same persistent author |
| Balanced 024 | 30 | 30 | 2 | Explicit link |
| Balanced 025 | 30 | 30 | 2 | Named reference and verified example |

The host requests discovery on goals 11–15 and 26–30. It knows the expected
source for scoring but must pass no source identifier to 025. Check the
preview against the earlier objective, verify recipient, verify the author
did not receive the decision, and verify reviewer delivery of the example.
The harness supplies the previous canonical implementation even if an
earlier attempt stopped. Count a missing decision as blocked.

Score two different outcomes. First, the code must pass all six public,
six hidden and six retained cases per goal. Second, the workflow must
deliver a checked result, with independent approval in both Balanced arms.
Retain stopped goals in the denominator of 30. Grade recoverable proposals
after stops separately. Never let diagnostic checks turn a stop into
a delivered result. Measure goal-to-stop or last check, first fragment,
first complete author response, author and reviewer wait, other elapsed
time, setup and post-stop diagnostics. Report typed gaps only if observed.
The first fragment can be framing text. The target is 30 deliveries
and total goal time at most 1.30 times direct. A single fixed-order
comparison cannot establish causation or isolate provider variance.

## Preparation on 2026-12-21

Direct and 024 passed local preflight. The results reader reproduced all
24 recorded fields on the 60 archived direct and 024 rows. Rehearsal
with scripted replies on the two-task fixture passed the per-task and
integrated Docker checks in both orders. These checks do not measure
model latency or provide new completion rates.

| Local input | SHA-256 |
| --- | --- |
| Direct driver manifest | cbeb1d385de192646b46c1f57404302898dc939b2f2258cf8f8ce8d2f4056b08 |
| 024 driver manifest | fc9281880b982b788924001d37dc4f67d551aa8143b186e2ada3969d5ef70140 |
| 025 candidate driver manifest | 784df5a239a1e4514e23ce26fec0698ad3d6e39e45794e608c013cacee0c1462 |
| Two-task driver manifest | 7d11c5e3668a136728f014a6b20a2d065a94eb14cdd27b9d0ea0fa81b8e67f4a |

The owner authorized both trials on 2026-12-21 with a combined maximum
of 158 working turns and 12 greetings. Require a verified installed build,
unchanged earlier wheels and identical runtime constraints. No re-sends.
