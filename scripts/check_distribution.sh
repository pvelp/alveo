#!/bin/sh
set -eu

output=${1:?Supply an empty directory for the verification artifacts.}
case "$#:${2:-}" in
    1:|2:--core|3:--wsl2-tests) ;;
    *) printf '%s\n' 'Usage: check_distribution.sh DIR [--core | --wsl2-tests REPORT]' >&2; exit 2 ;;
esac
mkdir -p "$output"
if [ -n "$(ls -A "$output")" ]; then
    printf '%s\n' 'The artifact directory must be empty.' >&2
    exit 2
fi

if [ "${2:-}" = --core ]; then
    export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
    uv run --locked --extra registry ruff check src tests scripts
    uv run --no-sync ruff format --check src tests scripts
    uv run --no-sync pytest -q tests/contract/test_core_distribution.py \
        tests/contract/test_public_surfaces.py tests/contract/test_schema.py \
        tests/contract/test_distribution_checksums.py tests/integration/test_installed_workspace.py \
        tests/integration/test_release_gates.py tests/integration/test_chat_session.py
    # Keep verification receipts outside the exact inventory shipped to users.
    sh scripts/build_distribution.sh "$output/core" --core
    uv run --no-sync python scripts/verify_distribution.py smoke "$output/core" --core \
        --constraints "$output/core/constraints.txt" --require-wal > "$output/installation.jsonl"
    exit 0
fi

uv run --locked --extra sidecar --extra mcp --extra registry --offline ruff check src tests scripts
uv run --locked --extra sidecar --extra mcp --extra registry --offline ruff format --check src tests scripts
uv run --locked --extra sidecar --extra mcp --extra registry --offline mypy
uv run --locked --extra sidecar --extra mcp --extra registry --offline python scripts/export_sidecar_schema.py --check
if [ "${2:-}" = --wsl2-tests ]; then
    # Keep test evidence outside the empty artifact directory until the build succeeds.
    .venv/bin/python scripts/verify_wsl.py --tests "${3:?Supply a temporary test report path.}"
else
    uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q
fi

sh scripts/build_distribution.sh "$output"
uv run --no-sync --offline python scripts/verify_distribution.py smoke "$output" \
    --constraints "$output/constraints.txt" --require-wal > "$output/installation.jsonl"
