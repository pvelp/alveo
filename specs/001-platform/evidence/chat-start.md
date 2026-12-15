# Conversational startup and Balanced delivery

Verified locally on 2026-12-15 against [ADR-041](../../../docs/project/adr.md#adr-041--chat-first-startup-and-bounded-balanced-delivery).
This record covers [platform](../tasks.md), [chat orchestration](../../005-orchestration/tasks.md)
and the installed portion of [release qualification](../../011-release/tasks.md).
The owner deferred merging and both publication destinations.

## Inputs

macOS ARM64, Python 3.13.8, uv 0.11.7, pytest 9.2.0, Ruff 0.17.7 and
mypy 2.4.1. The development checkout is dirty relative to the private development baseline. The
local Core wheel retains the checkout's 0.1.0a1 metadata. Its SHA-256 is
`a2fbef49bed9c8747b9cfa87922145acb5c8084b94687c3925848dbfad14dffc`.
All 306 package members matched their source files byte for byte.
SHA-256 prefixes for the platform, orchestration and release specifications
are `c24824cc11f9fbb0`, `376044fd050ddd15` and `b77662dd9e5ed23c`.
The ADR file prefix is `e4c7d994d1b027f4`. The shipped Skill prefix is
`ae63675de19469c2`. Concatenating the nine test files below in sorted
repository-relative path order gives SHA-256
`48253cdb97feda891fc9c1002a945c8c1dc575a01871bcafcca51d5bbb6433af`.

## Reproduction

Use an offline uv cache containing the locked build and test dependencies,
including the sidecar extra. The installed Docker test requires the pinned
Python image locally. The CLI runs inside a temporary uv tool installation.

```sh
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
python -m pytest -q tests/unit/test_start_*.py \
  tests/integration/test_start.py tests/integration/test_chat_team.py \
  tests/integration/test_team_chat.py tests/integration/test_balanced.py \
  tests/acceptance/test_release_artifacts.py
ALVEO_TEST_CHAT_DOCKER=1 python -m pytest -q tests/acceptance/test_start_installed.py
ruff check src tests
ruff format --check src tests
mypy src
git diff --check
```

143 focused checks and 3 installed journeys passed. Ruff checked formatting
for 482 files. Mypy passed for 229 source files. The working diff passed
whitespace checks. Independent static review identified four improvements.
The fixes bind the role list to journal history, enforce the same 8,000-byte
request boundary at creation and handoff, report tool-only changes and
surface net concurrency and automatic repair limits. Follow-up review
reported no outstanding blockers.

## Platform

- T019 and T020. A fresh wheel returned the packaged guide without an
  installed project Skill. The CLI accepts one bounded JSON request, rejects
  duplicate fields and invalid input without echoing its contents and
  defaults to Balanced. Guided remains selectable. Reopening kept the Skill
  inode and modification time. A different existing Skill stops setup.
- T021. The coordinator supplies a structured draft in the conversation.
  Standalone Markdown includes a brief, architecture, first assignment and
  optional follow-ups. Provider-owned plans and tasks stayed intact.
  Invalid or unsafe content, alias collisions and stale approvals failed.
- T022 and T023. Size counts the coordinator once. Explicit roles, solo,
  focus, registration caps and a distinct reviewer were exercised. The
  wheel returned the verified practice text and role guidance. Prepared
  guidance grants no tools and does not attest a model followed it.
- T024. The startup digest covers the reviewed setup and chat intent.
  A changed greeting could not reserve calls. A simulated interruption
  after document creation preserved subsequent owner edits on restart.
  Outstanding work blocked duplicate reservations. Only a fresh reservation
  returns executable host arguments. No assignment was sent by startup.
- T025. Tested private directory creation, identity drift, symlinks,
  missing Docker, changing tool availability and cache reuse. Separate
  installed smoke checks on empty synthetic folders prepared web, React
  and Next.js from previously verified local archives and images with
  zero downloads. A repeated approved setup reported no changes.

## Orchestration

- T029. The installed Balanced case used real local Git and offline Docker
  with synthetic author and reviewer observations. The first square
  implementation failed its test. One repair went to the same author.
  The retest passed, a distinct reviewer returned approval and the combined
  test passed. The CLI emitted a patch, retained the original checkout and
  reported no acceptance. Further tests covered peer drift, changed host,
  expired authority, replay, incomplete groups, cancellation boundaries,
  exhausted repairs and uncertain execution. Guided requires its own steps.
- T030. Tested explicit employees for a non-solo, untemplated OpenBot
  registration with Spec Kit. The installed path reserved one frontend chat
  and retained the original registration and feature bytes. Permission was
  confined to chat routing. A changed role, rewritten checksum, deleted
  binding, copied store or replaced registration could not inherit the
  previous chat history. No OpenBot batch authority was added.

## Real project boundary

The owner selected an existing Astro site. A read-only local preview from
the isolated uv installation matched the source CLI output. It proposed
no registration edits, retained OpenBot and Spec Kit and recognized the
existing private journal. This initial inspection made no changes.
This does not qualify native delivery, Astro compilation or publication.
No user project path, private ID, prompt or response is recorded here.

### Native coordinator

On 2026-12-15 the owner explicitly requested a coordinator for the
existing site. The local project matched the selected root exactly.
Native project and chat listings showed no existing coordinator there.
One project-local Codex coordinator was created. Native turn status
reported completion, the returned chat was idle in the expected folder
and the final answer confirmed the role. The coordinator used no file
or messaging tools. The verified development installation matched all
306 wheel members. Its startup preview used the new chat identifier
and proposed two employees. The original OpenBot registration and
Spec Kit specification, plan and tasks retained their SHA-256 digests.

### Native employee chats

After the owner approved the roster, a fresh startup preview matched the
reviewed plan byte for byte. The installed CLI reserved two calls. The
host created a frontend chat and a quality reviewer chat in the selected
local project. Both returned a completed first turn with the expected
correlation marker. Both observations were recorded as ready.

A separate CLI invocation recovered the original coordinator, both
employee IDs and two observed turns with no pending operations or work
groups. A repeated startup preview returned zero calls, reused the
binding and journal and found the local Skill unchanged. The Skill matched
the packaged guide byte for byte. The registration, specification, plan
and tasks matched their preflight digests. This stage sent no assignments.

### First live Balanced assignment

On 2026-12-15 the owner separately approved one native Balanced group for
two new TypeScript files. The installed CLI verified all six cached web
archives and the pinned local image. The approved group had one author,
one independent reviewer and one repair. Native Codex calls were made
from the supervising conversation using the registered coordinator's
binding. This does not demonstrate autonomous operation from the
coordinator's chat.

The author returned a proposal. Four offline Node tests passed, covering
two cases repeated under two labels. The reviewer requested changes.
The canonical objective also required framework configuration and a site
build outside the approved scope. The repair imported Astro, unavailable
in the standalone web profile. The second check failed before running
any tests. Both isolated snapshots matched the corresponding two-file
responses byte for byte. The runner reports a status and count only.

A fresh status read confirmed one repair, an exhausted group, no
pending calls, no acceptance and no patch. The checkout retained the
original registration, specification, plan and task hashes. Neither
proposed file appeared there. For the next attempt, match each canonical
assignment to its approved paths and available runner before dispatch.
An exhausted group cannot authorize another attempt. The [subsequent live run](../../011-release/evidence/native-chat-delivery.md) used a newly approved plan.

## Integrated regression

With the final startup implementation frozen, `python -m pytest -q -rs`
passed 3,090 tests and skipped 82 in 607.35 seconds with the Docker
profiles disabled. This run includes the release artifact byte comparisons.
The installed Balanced Docker journey above was also run separately.
Counts from overlapping runs are never added together.

The earlier Docker-enabled regression used ALVEO_TEST_CHAT_DOCKER=1
and the prepared ALVEO_WEB_STORE and ALVEO_BROWSER_STORE. It passed
3,150 tests, skipped 14 and failed one byte comparison in
`test_optional_components_and_licenses_match_release_inputs`. That run
started before the review fixes. The original wheel and later source
differed in bootstrap/start.py at byte 4577. The check correctly rejected
the mismatch. A fresh build passed all nine release artifact checks with
the same opt-in variables, including the comparison. The full Docker run
was not repeated on the final revision. Its skipped checks require a
native AI-DLC CLI or Sensor, Compose opt-in or live provider and host
environments. No publication or live account authorization is inferred.
