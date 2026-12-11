# GitHub source publication preflight

## Snapshot scope

This preflight covers a GitHub source preview of AgentFactory `0.1.0.dev0`. The checkout has
English and Russian READMEs with reciprocal relative links, the Apache-2.0 project license,
the preserved Spec Kit MIT notice, contributor instructions and a private vulnerability
reporting policy. The READMEs summarize the current tested scope and link to the canonical
Spec Kit requirements, backlog and evidence.

The GitHub workflow has read-only repository permissions and pins each action to a full commit
SHA. Its three upstream manifests were reachable at the configured commits. The workflow was
checked locally. GitHub-hosted CI, authenticated runtime acceptance, current cross-platform
release evidence and production release approval remain open.

## Local verification

On 2026-12-11, macOS ARM64 with CPython 3.13.8, SQLite 3.54.1 and uv 0.11.7 passed all
**1,030 tests** without skips. Ruff lint and format, mypy, the generated Sidecar schema and
the pinned lock check passed. A standalone registration and the README ledger example ran
through an actual isolated `uv tool install .` and uninstall. The wheel and source distribution
passed separate uv installations, scoped CLI and authoring checks, project references and
standalone ledger verification.

Relative README links and local anchors resolved successfully. Ignore checks covered generated
registrations, SQLite and its sidecars, owner authority files, local environment and key files,
and build output. The public README, lockfiles and pinned Spec Kit resources stayed trackable.
The source archive contains both READMEs and the Apache license. The 167 packaged files in the
wheel matched their source bytes. Gitleaks reported no matches in the scanned Git history and
staged publication-preparation changes. Existing Git commits contain an author email in their
metadata. Publication of that history is a separate owner decision.

| Local artifact | SHA-256 |
|---|---|
| `agentfactory_cli-0.1.0.dev0-py3-none-any.whl` | `3caf72b4d4d53c6afe30ffa6d52191cc9ee628bcdeffddfca1fb653902da26f3` |
| `agentfactory_cli-0.1.0.dev0.tar.gz` | `af155069293777ed8440adb367d29286b840ea1a7b3e1012d28b035972b7ea17` |
| `sbom.cdx.json` | `18206775be706636d80c516c54e5fdcf0bd49028de440fed9921a732b7a46edb` |

Use `sh scripts/check_distribution.sh` with an empty output directory to reproduce the
distribution checks. Release gates remain tracked in the [canonical task list](../tasks.md).
