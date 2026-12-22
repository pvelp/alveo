# Local bootstrap verification

Date 2026-12-11. macOS ARM64, Python 3.13.8, SQLite 3.54.1 and uv 0.11.7.
Distribution: `agentfactory-cli 0.1.0.dev0`. These results cover the initial local paths
of platform tasks T001–T004 and T007. See the [canonical task list](../tasks.md) for acceptance
and remaining prerequisites. The policy evaluator contract suite covers one part of
[002/T001](../../002-security/tasks.md).

## Observed checks

- `uv run --locked --offline pytest -q`: 99 passing test cases. The suite covers YAML and JSON
  validation, local policy decisions, read-only discovery, provider ambiguity/incomplete
  inventory, preview/apply and refusal of conflicting local writes.
- `uv run --locked --offline ruff check src tests` and
  `uv run --locked --offline ruff format --check src tests`: passed.
- `uv run --locked --offline mypy`: passed for 11 source files.
- `uv build`: built source distribution and wheel. Installed from checkout and then from wheel
  via `uv tool install` using distinct temporary tool and bin directories.
- Both clean installations invoked the actual `agentfactory` executable, checked version,
  offline doctor, explicit zsh completion and a real completion request, manifest validation,
  software dry-run and unregistered status. `uv tool uninstall agentfactory-cli` removed the
  binary in both environments. PyPI resolution was used for the clean installs.
- Installation from the pinned local Git source `4805be726a91a67697d1b84413bbe146b3c13efe`
  completed through uv. The installed version and doctor ran, and uv removed the executable.

The local suite does not establish support on Linux or WSL2. Project setup currently accepts
one registered root and creates one product-owned registration file after digest-bound owner
confirmation. Runtime execution, live providers, lifecycle and rollout, wizard parity and
the broader portability and recovery scenarios remain pending their feature evidence.

## Reproduce from a checkout

```sh
uv sync --locked
uv run --locked ruff check src tests
uv run --locked ruff format --check src tests
uv run --locked mypy
uv run --locked pytest -q
uv build

af_test=$(mktemp -d)
export UV_TOOL_DIR="$af_test/tools" UV_TOOL_BIN_DIR="$af_test/bin"
uv tool install .
"$UV_TOOL_BIN_DIR/agentfactory" --version
"$UV_TOOL_BIN_DIR/agentfactory" doctor --json
"$UV_TOOL_BIN_DIR/agentfactory" completion zsh
uv tool uninstall agentfactory-cli
```

Repeat with the built wheel as the source in a fresh tool directory to verify the wheel path.
