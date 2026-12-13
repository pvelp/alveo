# Contributing to ALVEO

Start at the [project index](docs/project/index.md). Each feature uses its Spec Kit
specification, implementation plan, task list and linked evidence. Record changes to
requirements and task status there, and record architecture decisions in the
[ADR](docs/project/adr.md).

Use the [pinned Spec Kit toolchain](.specify/tooling/README.md). Write the focused test first,
verify the expected failure, implement the smallest complete change, and run independent
review and the relevant regression suites. Preserve existing project artifacts and attach
reproducible verification evidence before checking off a task.

```sh
uv sync --project .specify/tooling --locked
uv sync --locked --extra sidecar --extra mcp --extra registry
uv run --locked --extra sidecar --extra mcp --extra registry ruff check src tests scripts
uv run --locked --extra sidecar --extra mcp --extra registry ruff format --check src tests scripts
uv run --locked --extra sidecar --extra mcp --extra registry mypy
uv run --locked --extra sidecar --extra mcp --extra registry pytest -q
```

Run `sh scripts/check_distribution.sh dist` with an empty output directory to build the
wheel and sdist, generate checksums and a dependency SBOM, and exercise both distributions
in isolated uv tool environments. Sync dependencies first for the offline test and build steps.
Git must be on PATH for the temporary pinned-source test. The uv cache also needs
package index metadata for a fresh tool install. A locked project sync alone may
leave that metadata absent. On a disposable connected runner use
`VERIFY_PYTHON=3.13.18 sh scripts/prepare_ci.sh` for the networked setup phase.
For the artifacts alone, use `sh scripts/build_distribution.sh dist` with an
already synced environment. [Check artifact identity and host requirements](docs/releases/README.md#verify-built-artifacts).

Tests for provider protocols and offline commands run without provider accounts. Live
integrations and release checks require their approved environments. See
[release acceptance](specs/011-release/plan.md) for the proof boundaries.

## Secret checks

Install the [Kingfisher 2.22.0 release](https://github.com/mongodb/kingfisher/releases/tag/v2.22.0)
for your platform. Verify the archive digest before using it. Put the executable
on PATH as `kingfisher` or in the local Git directory as
`alveo-tools/kingfisher-2.22.0`. Run these commands from the checkout.

```sh
sh scripts/install_secret_hook.sh
sh scripts/scan_secrets.sh staged
```

This opt-in step installs a standalone copy in this repository only. Repeat
it after cloning. If you already manage hooks, call `sh scripts/scan_secrets.sh staged`
from your existing pre-commit hook. The installer refuses to overwrite a hook.
Review the installed copy against the source before removing it to upgrade.
Run `sh tests/contract/secret_hook.sh` with the pinned binary on PATH for a
disposable Git test.

The local hook checks staged changes, disables online validation and update
checks, and blocks commits on a finding or scanner error. Review findings
privately. Keep credentials, private journals and client responses outside
the checkout. Only use placeholders in tracked environment examples.

GitHub Actions scans the full history reachable from the checked-out commit
before the build matrix. The historical baseline contains one fingerprint
for the synthetic localhost credential in the original code-contract test.
Staged changes and distribution scans never use that baseline. Keep GitHub
Secret Scanning and Push Protection enabled as independent safeguards.

## Code and supply chain checks

The Verify workflow runs CodeQL for Python and Actions with the
security-extended suites. Review findings in GitHub Code scanning.
Trivy 0.75.0 analyzes both uv lockfiles and a fresh local build of the
OpenBot example image. Download the Trivy reports from the workflow run
within seven days. Missing package inventories and fixable high or critical
findings fail these jobs. Review the remaining findings before release.
The [release host](docs/releases/README.md#verify-built-artifacts) separately
scans the actual offline Sidecar image. The hosted jobs publish no image.

## Release PRs

Use [Conventional Commits](https://www.conventionalcommits.org/) for merge
titles. Use `feat:` for new capabilities, `fix:` for corrections and
`feat!:` or a `BREAKING CHANGE:` footer for incompatible changes. Use
`docs:`, `test:` and `chore:` for supporting work. Keep secrets and
private paths out of titles, descriptions and generated changelogs.

[Release Please](https://github.com/googleapis/release-please) prepares
the version and changelog in a draft PR. Review the final automated commit
after the Python and lock versions agree. The owner approves the exact PR
head before merging. See [Core publication](docs/releases/publishing.md).
