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

Tests for provider protocols and offline commands run without provider accounts. Live
integrations and release checks require their approved environments. See
[release acceptance](specs/011-release/plan.md) for the proof boundaries.
