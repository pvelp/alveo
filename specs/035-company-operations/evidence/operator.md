# Company operations operator run

Use the [feature scope](../spec.md), [decision and authority limits](../../../docs/project/adr.md#adr-096--project-memory-and-measured-company-operations)
and [local evidence](local.md) together. The example is a fictional travel agency.
The owner wants to reduce the time required to prepare a quote from ten hours to four.

## Repeat the local exercise

Use the repository's existing development environment. From the repository root, run

```sh
export SPECIFY_FEATURE_DIRECTORY=specs/035-company-operations SPECIFY_FEATURE_NO_PERSIST=1
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1
.venv/bin/python -m pytest -p no:cacheprovider -q tests/integration/test_company_journey.py
```

The [journey test](../../../tests/integration/test_company_journey.py) uses a temporary
home, a real private workspace journal, the chat CLI and the Office session API.
It supplies fictional chat metadata and two replies through the coordinator's
ordinary claim and report requests. A test operator computes hours from a separate
fictional log and submits only the observations. No provider, external data
connection, browser or personal account is needed. A passing run demonstrates
the local workflow. It cannot establish a real business outcome or elapsed time
for a new operator.

## Walk through the company

Use a fresh disposable home and project for the manual walk-through. Keep this
terminal open so both clients use the same private journal. From the repository
root, preview the company using

```sh
DEMO_HOME="$(mktemp -d)"
ROOT="$DEMO_HOME/agency"
mkdir "$ROOT"
run_demo_agency() {
    HOME="$DEMO_HOME" "$PWD/.venv/bin/alveo" "$@"
}
BRIEF='{"work":{"action":"company","idea":"Start a travel agency with sales and marketing"}}'
printf '%s\n' "$BRIEF" | run_demo_agency start --root "$ROOT" --chat
```

Read the proposed departments, staff, available tools, first assignments, rule
and conversion indicator. If you approve that exact plan, replace `DIGEST` below
with the returned digest. A changed preview needs a fresh review.

```sh
printf '%s\n' "$BRIEF" | run_demo_agency start --root "$ROOT" --chat --approve-plan DIGEST
printf '%s\n' "$BRIEF" | run_demo_agency start --root "$ROOT" --chat
printf '%s\n' '{"work":{"action":"company-view","room":"analytics"}}' | run_demo_agency start --root "$ROOT" --chat
run_demo_agency office "$ROOT"
```

Expect `saved`, then `resume`, then an empty mission list. Keep the Office link
private. Use **Review** and read the complete proposal before confirming each
change. Leave all client connections disabled for this local walk-through.

1. In **Studio**, check that first work has an employee, a project and a clear
   criterion. Inspect the corresponding task. If a separate authorized host
   has connected an employee, review **Connect untouched starter tasks** before
   proceeding. Complete any authorized binding before creating a mission.
2. In **Training**, select `travel-agent` and name the proposal `offer`. Use
   `Price: 40 USD; Expiry: Friday` as the worked example. Choose **Compare a new case**.
   Enter `Price: 60 USD; Expiry: Monday` for the expected and proposed outputs,
   and `Price: 60 USD` for the current output. Check for one of three current
   checks and three of three proposed checks. These are owner-reported examples.
   The assignment and its installed procedure must remain unchanged.
3. In **Analytics**, create `quotes` for `sales` and `travel-agent`. Enter
   `Reduce quote turnaround in hours`, starting value `10`, target `4`, deadline
   `2099-12-31`, and hypothesis `A short checklist reduces missing details`.
   Confirm that progress and effort are unavailable before the first reading.
   Select **Record measurement** and enter the pilot row below. Use
   `Timing log pilot` as the source. **Review next experiment** prepares one
   local draft. Confirming it must leave the draft open and unsent.
4. In **Meetings**, choose `sales-manager` and `marketer` by keyboard or drag
   one employee into the room and select the other. Use ID `retro` and title
   `Review quote timing`. Inspect the two assignments and confirm. Check that
   both remain open. No call should start.
5. Without an authorized sender, stop at the unsent draft. Use the automated
   exercise above for reply, acceptance and evidence checks. End Office with
   Ctrl+C. Keep the temporary home private and separate from any personal profile.

## Compare two sources

Use a fresh disposable company with a sales department. In the demo
folder, create two new fictional text files without overwriting existing
files. Put `Price: 890 EUR` in `catalogue.md` and `Price: 950 EUR` in
`quote.txt`. Ask the coordinator to compare the price and keep the supplier
quote. Use this exact request in the same disposable environment.

```sh
PRICES='{"work":{"action":"company-work","command":"fact-documents","project":"sales","id":"tour","version":"0","expires":"2099-12-01","field":"Price","document":"catalogue.md","other":"quote.txt","choice":"second"}}'
printf '%s\n' "$PRICES" | run_demo_agency start --root "$ROOT" --chat
```

Check both values, both file revisions and the proposed choice. Edit a
fictional file before approving to check that the original digest fails.
Preview again and approve only the chosen revision. In Library expect the
supplier value. Prepare a follow-up and repeat the import with version 1
and an updated price. Verify the impact list. Once approved, the old draft
must be blocked. No automatic folder scan or background update occurs.

For a separate startup timing exercise use a new empty directory containing
a single `brief.md` with one line starting with `Brief: `. Pass
`{"work":{"action":"company","document":"brief.md","field":"Brief"}}` to
the same CLI with that directory. Repeat separately with “Start a travel
agency”, “Launch a marketplace store” and “Start a video production studio”.
Record time, help requests, mistakes and the first task the operator judged
useful. Stop if the proposed team is inappropriate. Keep failed attempts.

## Follow two reviewed drafts through the six rooms

The following sequence describes the simulated exercise. A live run needs the
separate approvals below. Never copy a fictional thread ID into a real binding.

| Observation | Start and finish on the same UTC day | Hours | New operator minutes | Progress | Accepted drafts at entry |
| --- | --- | ---: | ---: | ---: | ---: |
| pilot | 08:00 to 16:30 | 8.5 | 30 | 25% | 0 |
| repeat | 08:00 to 15:00 | 7 | 15 | 50% | 1 |
| final | 08:00 to 12:00 | 4 | 15 | 100% | 2 |

Use a distinct sample ID for each row and source `Timing log` followed by that
ID. Progress is `100 × (latest − 10) / (4 − 10)`. Record only active effort since
the preceding observation. Missing effort leaves the hourly rate unavailable.

After the pilot reading, select the experiment in Office and choose **Start task**.
A separately authorized run uses **Codex chat**, **Review request** and **Send once**
for the exact recipient and message. The coordinator must verify the bound
chat, claim once and report the matching reply. Stop on a changed binding,
pending decision, expired input or uncertain delivery. Reconcile an unknown
outcome with the original client before any further action.

In **Decisions**, inspect the reply with **Show reply**. Only **Accept draft**
after reviewing its contents. A received reply alone earns zero accepted drafts.
The first synthetic answer is `Check expiry first.`. In **Library**, use that
accepted request as the source of `terms` in `sales`. Enter
`Check expiry before quoting` and expiry `2099-12-31`. Prepare a follow-up
for `travel-agent`. Revise the fact to `Check expiry and currency`. Verify
the impacted task in the preview. After confirmation, the old assignment
must be blocked in **Studio** and flagged in **Decisions**.

Enter the repeat reading. Prepare the second experiment. Under **Include one
accepted reply**, select the first experiment. Choose **Preview handoff** and
confirm the exact reference before authorizing a second request. No worked example,
private note or timing source should appear in that message. After reviewing
the second reply and accepting it, enter the final reading. **Analytics** must
show `target-reached` and no further experiment. Two accepted drafts divided by
60 reported minutes equal two drafts per reported hour. This measures reviewed
work, without attributing the change in quote time to the checklist.

Reopen Office on the same project. Compare the room views with the read-only
chat request above, substituting `owner`, `library`, `training`, `analytics`,
`work` and `meeting`. Record mismatches without copying raw replies or examples.

## Evidence needed for a live decision

Obtain explicit owner approval for the data source, exact fields, recipient,
isolated client, spend ceiling, number of requests and stop conditions before
using an external source or provider. The local exercise confers no such
authority. Use a disposable project and a consenting operator. Keep commercial
registrations outside the exercise.

For each run, retain the reviewed build and specification revisions, operating
system, client and tool versions, UTC start and end, source custodian, unit,
observation window, source revision, sample IDs, active minutes and accepted
task references. Record approvals and outcomes separately. Keep detailed
receipts private. Compare a baseline and pilot with the same definition of an
accepted result. Report missing observations, corrections, unsuccessful attempts
and time spent reviewing. Validate each measured outcome independently against
the approved source. Entering a value in Analytics leaves it unverified.

Measure a new operator's elapsed time from the initial request until they
identify and confirm the first useful work. State what they considered useful.
Repeat with separate fresh projects for travel, marketplace and video. Compare
each elapsed time with the five-minute target. Record setup and provider delays
separately. Local startup timings alone cannot satisfy that target.

The combined live decision also requires authorized document selection and
conflict handling, reconstruction from existing assets, independently evaluated
and signed Evolution evidence, controlled adoption and withdrawal, and observed
handoffs and meetings across real clients. Each needs its own approved scope
and current evidence. Keep these results separate from the simulated exercise
and record unresolved checks in the [canonical acceptance record](../tasks.md).

## Verify the isolated skill lifecycle

Use the repository's existing development environment with a supported
SQLite build. Run the signed integration tests on disposable data only.

```sh
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 \
  .venv/bin/python -m pytest -p no:cacheprovider -q tests/integration/test_teaching_evolution.py
```

The [fixture](../../../tests/integration/test_teaching_evolution.py) uses
temporary signers and independently constructed evaluation inputs. Inspect
the before and after cases, stale signature refusal and private withdrawal.
The [bridge](../../../src/alveo/learning/teaching_evolution.py) is a trusted
Python integration. Its caller must keep the workspace stable through each
operation. There is no activation button in Office. Do not replace disposable
keys with personal release credentials.

## Later provider pilot

Use two isolated participants on a disposable project with the same mission
and a third role for independent review. Identify the existing recipients,
confirm they cannot read other projects and establish their supported clients
before the pilot. Preview a single shared question and separate participant
drafts. Obtain specific approval for each real send and for any assessment
that uses a provider. Compare the observed identities and revision in chat
and Office. On a lost response, reconcile the original receipt before any
new request. Cancel one handoff preview and check that it produces no
attachment. Confirm a different preview and check that the cue names the
correct roles. A separate delivery decision must still be needed.

For a real learning trial, record the independently approved evidence and
baseline, controlled recipient, role, version and receipt. Confirm the
target runtime supports the exact recipe before adoption. Re-evaluate the
adopted procedure on new cases, withdraw it at the origin and verify that
the target stops using it. Stop if a role resolver does not support the
recipe. The isolated test does not demonstrate adoption or interoperability.
