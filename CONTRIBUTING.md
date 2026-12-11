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
uv sync --locked --extra sidecar --extra mcp
uv run --locked --extra sidecar --extra mcp ruff check src tests scripts
uv run --locked --extra sidecar --extra mcp ruff format --check src tests scripts
uv run --locked --extra sidecar --extra mcp mypy
uv run --locked --extra sidecar --extra mcp pytest -q
```

Run `sh scripts/check_distribution.sh dist` with an empty output directory to build the
wheel and sdist, generate checksums and a dependency SBOM, and exercise both distributions
in isolated uv tool environments. Sync dependencies first for the offline test and build steps.

Tests for provider protocols and offline commands run without provider accounts. Live
integrations and release checks require their approved environments. See
[release acceptance](specs/011-release/plan.md) for the proof boundaries.
