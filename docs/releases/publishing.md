# Publishing ALVEO Core

A Release PR proposes changes. Merging one produces a candidate. Only
a separately signed decision and a protected deployment can publish it.
The Core scope includes macOS ARM64 and Linux ARM64 and x86-64.
Live runtime qualifications, WSL2 and Sidecar are outside this scope.

## Stable Core 1.0

Keep the integration branch on the last published version, `0.1.0-beta.1`
in the manifest and `0.1.0b1` in the Python package and lock. The integration
change selects default versioning, disables prereleases and requests
`1.0.0` once through the Release Please configuration. Do not merge the
local rehearsal branch. Its files are unsigned and cannot be published.

Review the generated proposal for exactly four changes. The changelog
must describe the stable release. The manifest, package and lock must
agree on `1.0.0`. Expect tag `v1.0.0` without a prerelease flag. Reject
a different version, unrelated dependency changes or an incomplete CI run.
Compare against the [support matrix](core-1.md) and
[Core release gates](../../specs/017-core-readiness/tasks.md#core-10-release-path).
Keep PyPI deferred. After the stable GitHub release, remove the one-time
`release-as` override before starting the next version.

## One-time setup

For the public `pvelp/alveo` repository, keep workflow permissions read-only
by default and enable GitHub Actions PR creation. Require the owner as
reviewer of both `github` and `pypi` environments. Permit only the `main`
branch in each. Set the repository variable `RELEASE_OWNER_PUBLIC_KEY` to
the trusted lowercase hex Ed25519 **public** key used for release review.
Keep the signing key offline. On [PyPI](https://pypi.org/manage/account/publishing/)
configure a pending GitHub publisher for `alveo-cli`, owner `pvelp`,
repository `alveo`, workflow `publish.yml`, environment `pypi`. Check the
publisher on the project after the first upload. Never put PyPI tokens in CI.

## Review a candidate

1. Merge [Conventional Commits](../../CONTRIBUTING.md#release-prs) into
   `main`. Keep the manifest in SemVer and both Python files in PEP 440.
   The integration change selects the release strategy.
2. Review the bot's draft PR, including the changelog and the final lock
   adjustment. If needed, rerun **Release PR**. Run **Verify** and **Core
   candidate** manually against the proposal branch for a rehearsal.
   The owner must approve the final head and merge the Release PR directly
   to main. Rehearsals cannot publish. Do not edit the generated branch.
3. For the merge revision, check **Verify** and **Core candidate**. Candidate
   builds one distribution. It runs the [local journeys](qualification.md),
   [distribution scans](README.md#verify-built-artifacts) and the three
   installation jobs before attestation. For 1.0.0, each install job also
   checks the public beta.1 wheel against its pinned checksum before running
   the offline upgrade and rollback probe. Require all three `upgrade-*`
   reports to match the candidate wheel and preserve team state. Verify
   the previous installation was restored. Download the `core` artifact,
   reports and receipts from the same successful run. Retain the five
   files under `core/` outside fingerprinted inputs. Keep the GitHub run
   ID and full merge SHA. If artifacts expire, requalify the candidate.
4. Work in a clean registered checkout of that revision. Review the
   evidence and [prepare the release plan](README.md#prepare-the-files).
   Pin the inventory and the destination separately for each operation.

## Authorize one destination

Use a private working directory outside the clone for the plan, intent
and dispatch files. Set `ROOT`, `STATE`, `PRIVATE`, `RUN` and `REVISION`
to the registered checkout, private store, external evidence directory,
candidate run ID and full merge SHA. Run from the checkout with the
registry extra installed. Start with `DEST=github` and repeat for
`DEST=pypi` only after verifying the GitHub release.

```bash
umask 077
DEST=github
args=(--root "$ROOT" --dist "$PRIVATE/core" --destination "$DEST" --run "$RUN" --revision "$REVISION")
uv run --offline --no-sync python scripts/core_publication.py subject "${args[@]}"
```

Set the plan's `destination_sha256` to the printed digest. Prepare the
Core record and [sign its digest](README.md#detached-owner-decisions)
with purpose `publish`, the printed subject and your selected reason.
Store this single signed object in `$PRIVATE/intent.json`. Set `PIN` to
the independently reviewed SHA-256 of `$PRIVATE/plan.json`.

```bash
uv run --offline --no-sync python scripts/core_publication.py ticket "${args[@]}" \
  --store "$STATE" --plan "$PRIVATE/plan.json" --policy-sha256 "$PIN" \
  --intent "$PRIVATE/intent.json" > "$PRIVATE/dispatch.json"
gh workflow run publish.yml -R pvelp/alveo --ref main --json < "$PRIVATE/dispatch.json"
```

The ticket rechecks the private journal and signed decision. Only the
destination, run ID, record digest, reason ID and signature leave the host.
Review the workflow summary and exact revision before approving the matching
environment. The independent job checks the owner's signature and GitHub
provenance. Publisher jobs receive the verified files without a checkout.

## Recovery

Check GitHub Releases and PyPI before retrying an uncertain upload.
Do not overwrite a tag, delete artifacts, or reuse a PyPI version. If only
GitHub succeeded, dispatch only the separately authorized PyPI operation
against the original run. If the upload succeeded but verification failed,
rerun only the failed read-only verification. Check both file digests
against the approved checksums. A partial upload needs owner review and
a fresh version. For an installed alpha use `uv tool install --compile-bytecode alveo-cli==0.1.0a1`
only once that version is published.

### Post-publication proof

After either protected job succeeds, the read-only confirmation job
rechecks the approved checksum inventory. For GitHub it compares the tag
revision, release flags and downloaded files against the reviewed build.
For PyPI it checks both distribution hashes before a version-pinned install
by package name. Each path uses a fresh uv tool directory. The job compares
the installed ALVEO package files to the approved wheel, checks the CLI
version and opens the chat guide and web practice without sending a task.
The GitHub proposal label is retired only after confirmation succeeds.
A failure here can occur after an upload succeeded. Follow the recovery
procedure above and preserve the original candidate.
