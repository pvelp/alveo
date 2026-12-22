# Product cycle on an owner-selected Astro project

2026-12-18 · macOS 26.6.2 ARM64 · T018 · ADR-041, ADR-051 and ADR-058

The installed ALVEO 0.1.0a4 ran an explicitly approved Balanced group on
a registered project. The author and the quality reviewer used separate
existing Codex app chats. Neither the pinned native Codex CLI nor a
managed worker was used. This observation does not qualify those paths.

The coordinator recorded running turns and verified terminal receipts.
The author proposed a collection configuration and updated home page.
The offline Astro check passed twice on the proposal and twice on the
combined patch. The two variants covered a published entry with a hidden
draft and an empty collection. The independent reviewer approved without
a repair. The owner separately accepted the two changed files and one
checklist edit. The recorded postimage matched both files and the
checklist. Only the two authorized temporary examples were removed after
verification. A fresh resume reported four open tasks, one ready task
and zero outstanding calls. No new assignment followed.

The external project, raw turns, agent IDs, source, paths and actual
receipts remain private. Compare these SHA-256 values with the operator's
records when auditing the campaign.

| Artifact | SHA-256 |
| --- | --- |
| Assignment | `79b06e40340597bbe6257064897ead71cb2f238869ae7876c2fc3d62f2790449` |
| Proposal body | `9e1302ef896584fbc4106260c89ee014cc959707cd37dfc21a86ce9fd653b4a3` |
| Independent review body | `dd7da4e4cdab70d58f69e2b0578988cac2f127680e30d4b3007fa853f4583cb7` |
| Integrated and applied patch | `33ef9baf0f4eafe9fa1fb63607daf6f08cfb880e0ec6442315d39d213e1cc51b` |
| Acceptance plan | `442f4932e69643650bbf641b669a498d5606b2aa8d2ab9e4353880a26f51758a` |

## Independent second opinion

Under [ADR-061](../../../docs/project/adr.md#adr-061--independent-desktop-review-of-a-completed-chat-integration)
the owner approved development and then the exact prompt for one
isolated OpenBot Desktop 0.92.0 agent. The existing Codex-only team
binding remained unchanged. This used the development CLI and the local
[verified adapter](desktop-092.md), separate from the installed alpha.
Desktop discovered the selected recipient. One authorized delivery went
from queued to completed. A receipt replay returned identical JSON.
The installed CLI still reported zero pending calls and no blockers.
No second model request, project write or new acceptance followed.

| Private evidence | SHA-256 |
| --- | --- |
| Approved UTF-8 prompt without trailing export newline | `15f4824cc9950082843db284693590759863eaed9db0b592a4f9a976e57dc0d9` |
| Advisory reply text | `a93951d7429df72f09a5868e8303b63a8987c2bdec1a4fbfb16187face13cfc7` |
| Terminal CLI response | `6642c079b4d1117f25314668735fb5ddc51bf1b954a32e0c1b405ceb42d26180` |

The reviewer identified whitespace-only titles and date coercion of null.
It correctly said the separate filter implementation was outside its
diff. It suggested testing both collections populated exclusively with drafts.
Two disposable offline Astro 7.5.1 experiments used the 266 verified
cached packages and the same ALVEO collection runner. The original
validation accepted blank titles and coerced null to epoch time. Trimming
before the minimum length check and limiting coercion to date, string or
number inputs rejected both cases in the proposed schema. Valid and
omitted dates remained accepted. Each experiment passed a populated
draft-only variant and an empty variant. These were synthetic checks.
The stricter schema remains a proposal and the user project was unchanged.

The authenticated campaign demonstrates an owner-operated Codex app
cycle followed by a separate Desktop opinion. The app host did not report
a build number. This records neither a managed two-worker deployment nor
a native Codex CLI, cloud, multi-wave or release qualification. No project
sources or transcripts are included in this repository.

## Local review boundary

T049 · FR-006-027 and SC-006-027. The [operator guide](../../../docs/client-delivery.md#ask-for-a-second-opinion-on-an-applied-patch)
documents preview and receipt recovery. The initial local tests failed
on a missing command. Independent review identified private path disclosure,
baseline drift and reuse of the approval digest in transport. Additional
tests demonstrate host path rejection, absence of the entire temporary
fixture pair only, checked current inputs, an independent transport ID,
one POST to a disposable listener, rejection of a repeated dispatch and
readback without a second send. Missing acknowledgement or marker and
a stale session stop. The historical Astro observation preceded the
additional path and pair checks. The final CLI successfully reread that
receipt. The [qualification record](../../005-orchestration/evidence/milestone-delivery.md)
identifies the local implementation, test inputs and commands.
