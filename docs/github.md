# GitHub task links, draft PR previews and CI observations

Ask the coordinator to link a Spec Kit task to an existing GitHub issue
or pull request. ALVEO prepares one top-level comment containing the
relative task file, task ID and a stable marker. The private journal
records the approved intent and the verified permalink. Canonical task
text, status, code, diffs and chat history stay local.

## Review a link

Set `STORE` to the existing private directory for this project. Substitute
your own feature, task and exact target URL.

```sh
alveo project github --root . --store "$STORE" --feature specs/001-site \
  --task T001 --url https://github.com/example/widgets/issues/14
```

For a pull request use a URL ending in `/pull/21`. Omit fragments and query
parameters. This command works offline. A new link starts as `unverified`.
For a preview the coordinator must check the repository, audience, account,
issue or pull request and existing comments using a trusted connector.
Add `--revision 2026-12-15T12:34:56Z` using the observed UTC update time.
Check whether the relative feature name may be disclosed to that audience.

Review the exact destination, comment and digest. After explicit owner
approval, refresh the target and repeat the same command with the current
revision and `--approve-plan DIGEST`. Changed canonical inputs, journal
identity or target metadata invalidate the digest. A fresh `reserved` result
permits the trusted host to post the displayed text once, subject to its
own permissions. Comment handling stays offline. If the connector cannot
verify and post to the selected kind of target, keep the draft local.

## Confirm or reconcile

The host reads the complete comment back, checks its author and marker,
and supplies its exact `url` and `body` as one JSON object on stdin. Repeat
the original command with `--receipt` instead of approval. The permalink
must identify the same target and end in `#issuecomment-` followed by the
numeric comment ID. Reopen the original command to see `linked` and the
permalink.

A reservation without a receipt returns `reconcile`. Look up the exact
comment on the original issue or pull request. If delivery is uncertain,
keep the reservation open. Never send again or switch stores to bypass it.
An observed receipt can resolve that historical intent even if the task
has since changed. The host supplies the observations. The CLI cannot
authenticate them or make a remote check and write atomic. This workflow
does not create issues, push branches, merge changes or close tasks.

## Preview a draft PR offline

Use `--draft` to prepare a candidate for an open Spec Kit task in a complete
feature with its specification, plan and task list. Supply the
exact repository URL, head branch and commit, and one or more required
GitHub App ID and check name pairs. Provide the remaining scope as one
private JSON object of up to 8 KiB on stdin. The example uses synthetic
identifiers. Obtain the actual repository node ID, visibility, account
and base revision independently.

```sh
alveo project github --root . --store "$STORE" --feature specs/001-site \
  --task T001 --url https://github.com/example/widgets --draft \
  --branch feature/api --head abcde12345abcde12345abcde12345abcde12345 \
  --required-check 42:build <<'EOF'
{
  "version": 1,
  "repository_id": "R_sample123",
  "visibility": "PRIVATE",
  "account": "example-owner",
  "base": "main",
  "base_head": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
}
EOF
```

Both revisions must be distinct full lowercase commit SHAs. Use different
base and head branch names in the same repository. Choose `PRIVATE`,
`INTERNAL` or `PUBLIC` for visibility. Never supply credentials or logs.

Review the proposed title and body, including the task ID, commit and
marker. Keep the rest of the report private. The digest changes with the
reviewed scope, canonical task inputs, project registration or journal
identity. The command cannot authenticate those GitHub inputs or verify
branch protection. It makes no reservation, launches no tool and rejects
`--approve-plan`. A separate owner decision is required before any GitHub
connection or write.

## Create one reviewed draft and follow its CI

The connected path has been tested with synthetic GitHub responses only.
Use it from an owner-controlled terminal with a trusted GitHub CLI in
`/opt/homebrew/bin`, `/usr/local/bin` or `/usr/bin`. The client must already
be signed into the selected GitHub.com account. Keep its configuration
and executable outside worker control. ALVEO ignores credentials and
host overrides from the environment. Restrict the account to the selected
repository and the reads and draft creation the owner approved.

1. Repeat the offline example with `--draft --connect` and the same scope
   on stdin. This reads the local executable to pin its SHA-256. It makes
   no GitHub request. Check the resulting `create-draft` plan and confirm
   the audience, account, app IDs, both commits and the exact message.
2. Keep the two branches and client account stable throughout the operation.
   The remote creation request names branches. The prior SHA checks and
   creation are separate requests. If another writer could move either
   branch during creation, keep the draft offline.
3. Only after explicit owner authorization for this connection and write,
   repeat the connected preview with `--approve-plan DIGEST`. The digest
   from the offline example cannot authorize it. ALVEO uses fixed
   `gh api graphql` calls to verify the account, repository, visibility,
   both refs and absence of an open matching PR, then reserves one
   draft before dispatch. It checks the response and reads the open
   draft back before returning `draft` and its URL.
4. To check the result after interruption, repeat the connected preview
   without approval. A `reconcile` result blocks another creation. Replace
   `--draft --connect` with `--follow --connect` and retain the original
   arguments, private journal and stdin. Review the new `reconcile` plan.
   After authorization, repeat with its own `--approve-plan DIGEST` for one
   read. A missing, ambiguous or changed PR requires owner investigation.
   Never retry the write or switch journals to bypass the reservation.
5. Once a receipt exists, `--follow --connect` previews `inspect-ci`.
   Approve a fresh digest for each read. ALVEO checks the same open draft
   and both revisions. It requires a complete response of at most 100
   check contexts and exactly one result per selected app and name.
   The journal records the head and ordered outcomes. Use the advice
   table below. Independently verify the revision before acceptance.

Stop with Ctrl-C or withhold the next approval. An interrupted mutation may
already have reached GitHub. A reservation is permanent for the repository
ID and branch in this project. Changes to the task, source, either ref or
reviewed scope halt follow-up. This mode cannot push, merge, approve
reviews, execute log text, retry CI, change permissions or close tasks.

Keep the private `.github-*` checkpoint with the journal. A missing database,
an older database or an interrupted checkpoint update can leave the two out
of sync. In that case the connected path stops before any further calls.
Preserve both files and reconcile with the owner. Restoring both together
from an old backup can hide later activity. Check actual remote outcomes
independently before using any restored state.

## Inspect a PR check snapshot offline

Use `--ci` with an open Spec Kit task and an existing pull request from the
same repository. Choose the exact URL, head branch, full lowercase commit
SHA and required GitHub App IDs and check names independently of the
observation. Repeat `--required-check` for each required app and name pair.
Do not pass comment approval, revision or receipt options.

This example builds a synthetic snapshot for an isolated test project.
It requires the original private journal directory in `STORE`.

```sh
sha=abcde12345abcde12345abcde12345abcde12345
alveo project github --root . --store "$STORE" --feature specs/001-site \
  --task T001 --url https://github.com/example/widgets/pull/21 \
  --ci --branch feature/api --head "$sha" --required-check 42:build <<EOF
{
  "version": 1,
  "url": "https://github.com/example/widgets/pull/21",
  "state": "open",
  "repository": "example/widgets",
  "branch": "feature/api",
  "head": "$sha",
  "observed_at": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "checks": [
    {"repository": "example/widgets", "head": "$sha", "app_id": 42,
     "name": "build", "status": "completed", "conclusion": "success"}
  ]
}
EOF
```

Provide one private UTF-8 JSON object up to 64 KiB on stdin. The PR and
its 1–64 required checks must come from the same observation, taken within
the last five minutes. Preserve the actual UTC observation time. Never
refresh a cached timestamp. Include each required check exactly once,
without optional checks, logs, links to logs, commands or credentials.
Missing, ambiguous, stale or mismatched evidence returns exit code 2.
For pending work use a null conclusion and a status of `queued`, `pending`,
`waiting`, `requested` or `in_progress`.

The advisory JSON lists outcomes in the order of the required check options.

| State | What to do |
|---|---|
| `investigate` | Reproduce a failure or timeout independently before proposing a repair. |
| `blocked` | Resolve cancelled, skipped, neutral or action-required checks with the owner. |
| `wait` | Refresh the full snapshot after pending checks finish. |
| `review` | All selected checks report success. Recheck the head and obtain independent verification. |

Exit code 0 means the CLI produced advice. It cannot authenticate the
observation, infer repository ownership or discover branch protection.
The report grants no authority, records no claim and makes no network call.
It leaves the checkout and task unchanged.

## Prepare a local repair

Use the development build after an approved connected follow-up has
recorded a failed check. Supply the original repository URL, branch,
commit, feature, task and ordered required checks. Replace the follow-up
flags with `--repair` and supply a private JSON object on stdin. Include
the original scope object under `draft`, the coordinating chat ID under
`coordinator`, fresh local `threads` as for a Balanced assignment, one
`author` role and a `scope`. For example, the scope alone could be
`{"profile":"unittest","editable":["app.py"],"context":["test_app.py"]}`.

The latest GitHub journal entry must be a verified CI receipt from the
past five minutes. Pending, cancelled, skipped and timed out checks block
repair. Only existing, tracked Python unittest or standalone web files
with read-only tests are supported. The verifier needs a local branch,
a supported Git index matching the commit tree and a loose commit object.
A packed-only commit, missing host observations or mismatched contents
stop the preview. No GitHub operation runs during repair. The local
receipt does not certify the current remote head indefinitely.

Review the failed checks, recipients and exact file contents. Submit
the same input with `--approve-plan DIGEST` only after approval. Deliver
only the newly reserved calls through the authenticated host. Continue
that Balanced group through isolated tests, independent review and patch
verification. Reconcile any uncertain host effect. Applying the patch,
pushing a branch and checking CI again are separate decisions.
