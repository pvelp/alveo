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
