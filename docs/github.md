# GitHub task links and CI observations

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
own permissions. The CLI has no network transport. If the connector cannot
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
