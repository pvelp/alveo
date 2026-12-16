# Verify a candidate

Run from the root of the reviewed checkout. Use a disposable worker, a prepared
uv cache and synthetic data. Keep evidence outside the checkout. Select a new
file for every run. The report identifies the working files by content, including
uncommitted source, tests, documentation and canonical feature files.

```sh
uv sync --locked --all-extras --offline
uv run --no-sync --offline python scripts/verify_scenarios.py \
    "$PRIVATE/new-report.json" --upstream "$REVIEWED_AIDLC_TREE"
```

For Core, prepare the same complete test environment including the pinned
Spec Kit toolchain. The test suite uses optional libraries to exercise local
protocols. The base CLI installs without those extras.

```sh
uv run --no-sync --offline python scripts/verify_scenarios.py \
    "$PRIVATE/core.json" --profile core
```

Leave campaign variables unset for Core. It excludes vendor sessions,
Docker deployments and unselected native AI-DLC cases, and lists each
exclusion. Any other skip, incomplete collection or changed candidate
blocks the run. Select `--profile core-codex` with the signed campaign below
to verify `codex`, `speckit-codex`, `skill-codex` and `work-codex` together.
That command reads evidence without starting a worker. The default `full`
profile retains the original platform and integration requirements.
See the [release checks](README.md#core-releases) for inventory and plan fields.

The optional upstream argument verifies all 33 stage files against the pinned
AI-DLC 2.12.0 catalog. For the native validation case set
`ALVEO_TEST_AIDLC_BINARY` and `ALVEO_TEST_AIDLC_RUNTIME` to the verified temporary
executable and runtime archive. See the [verification record](../../specs/005-orchestration/evidence/aidlc-upstream-contract.md).
Set `ALVEO_COMPOSE_TEST=1` only with permission to build and start the
[loopback service](../openbot-integration.md). Keep provider opt-ins unset
during an offline run.

A zero exit means the local collections ran successfully. Review the
per-file counts, skips, upstream record and observations separately. A skipped
required local check prevents completion. Journeys share some checks.
Journey 13 groups the workspace regression sequence. A local pass cannot
authorize a managed profile, release or distribution.

## Check live evidence before running the suite

From the reviewed checkout, list the required profiles, versions and checks.
The installed base CLI can also display this checklist. No credentials,
host access or project registration are needed.

```sh
alveo audit readiness --profile core-codex
alveo audit readiness --profile full --json
```

A checklist always reports zero verified observations. Core needs no live
campaign. To check a managed set, use the registry extra and an independently
reviewed candidate and campaign pin. Obtain the candidate from the reviewed
checkout with the same digest function as the suite.

```sh
CANDIDATE=$(uv run --offline --no-sync python - <<'PYTHON'
from pathlib import Path
from alveo.quality.scenarios import candidate_digest

print(candidate_digest(Path.cwd()))
PYTHON
)
uv run --offline --no-sync alveo audit readiness --profile core-codex \
  --candidate "$CANDIDATE" --campaign "$ALVEO_LIVE_EVIDENCE" \
  --campaign-sha256 "$ALVEO_LIVE_CAMPAIGN_SHA256" --json
```

Supply all three arguments together. The directory must be absolute.
The command ignores campaign environment variables unless passed explicitly.
Exit 0 means the requested checklist was displayed or the selected evidence
was verified. Automation must require `evidence_status` equal to `verified`.
Exit 1 identifies an incomplete set. Exit 2 indicates incorrect usage or a
missing verifier dependency. The earliest expiry covers verified observations
only and is given in Unix seconds in JSON.

For `untrusted-campaign`, recheck the candidate and independent file pin.
For `reused`, provide distinct signed outputs for each affected profile.
For missing, expired, changed or invalid observations, collect fresh evidence
with the authorized reviewers. The verifier reads the set twice and rechecks
the campaign pin. Keep the directory stable throughout qualification.
This check never starts workers, produces release receipts or grants approval.

## Independent observations

1. The owner selects the scope, disposable environment, permitted calls,
   contents and spending limit. Independently identify the operator and
   reviewer and verify both Ed25519 public keys. Keep private keys off the
   test runner. Record a fresh random 32-byte nonce, the report candidate
   and the digest of the scope document in a private `campaign.json`.
   Use the [Campaign model](../../src/alveo/quality/live.py) with
   `schema_version` 1. Encode digests, nonce and public keys in lowercase
   hexadecimal. The owner pins the exact file SHA-256 separately.
2. Run only authorized cases on their intended workers. For each profile,
   take the version and complete check set from `REQUIRED` in the same
   module. Keep raw transcripts and credentials private. For each check
   provide a distinct redacted result file under the evidence directory
   with a relative path and SHA-256. Include the observed behavior, versions
   and limitations. Leave unavailable profiles absent.
3. Build an `Observation` using version 1, `Campaign.digest`, profile,
   version, environment ID, integer observation and expiry times in Unix
   seconds (at most 24 hours apart), and check names mapped to file pins.
   The operator signs `Observation.message()`. After checking the actual
   evidence the reviewer signs the same bytes followed by the raw operator
   signature. Store `observation`, `witness` and `reviewer` in
   `<profile>.json` with both signatures in lowercase hexadecimal.
4. Set `ALVEO_LIVE_EVIDENCE` to the absolute private directory and
   `ALVEO_LIVE_CAMPAIGN_SHA256` to the independent file pin. Repeat the
   command with a fresh output path. Use
   `uv run --no-sync --offline pytest -q -rs tests/live` for focused checks.
   The complete campaign requires every named profile. A selected campaign
   with a missing profile fails verification. Without a selected campaign
   each observation remains unverified. A changed candidate requires new observations.

Signatures verify who attested to the bytes using the selected keys.
Independent human review establishes the operators' identities, the scope
and whether the results satisfy the [acceptance plan](../../specs/011-release/plan.md).
The [native Codex check](../../specs/006-runtimes/evidence/native-codex.md)
and [licensed deployment check](../openbot-integration.md) have separate
opt-ins. Never infer those results from an installed version or synthetic tests.

## Missing observations

A selected campaign is checked before running the collection. A missing
observation, an invalid signature or a changed output causes a nonzero exit.
The redacted report records a null pytest exit if the collection never ran.
An individually verified envelope in an incomplete campaign has no passing
receipt. Recheck the approved scope and collect the missing observations.
The verifier checks all receipts again before reporting campaign success.

On a reviewed Darwin ARM64 host, set `ALVEO_TEST_CODEX_SKILL_BINARY` to the
pinned executable for the [offline Skill discovery check](../../specs/004-registry/evidence/wheel.md#codex-app-server-discovery-on-2026-12-13).
It uses a temporary home and denies network access. The
[manual Codex exchange](../../specs/006-runtimes/evidence/manual-codex.md)
has separate controls for the owner and reviewer.

## Optional execution environments

[ADR-045](../project/adr.md#adr-045--explicit-optional-execution-checks-for-core)
lists provisioned Docker executions and the desktop Chromium interaction
separately from base installation. Core and Core with Codex retain installed
web, React, Next.js and visual review previews. Every selected case must
pass. The report names each excluded execution, including the approved
Astro inventory check. Full retains the original host and execution
requirements. A Core result cannot certify a browser or a Docker host.
