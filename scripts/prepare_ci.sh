#!/bin/sh
# Networked setup on disposable CI runners. Provider accounts are unnecessary.
set -eu
: "${VERIFY_PYTHON:?Choose the pinned Python version for this job.}"
case "$#:${1:-}" in
    0:|1:--core) ;;
    *) printf '%s\n' 'Usage: prepare_ci.sh [--core]' >&2; exit 2 ;;
esac
uv python install "$VERIFY_PYTHON"
if [ "${1:-}" = --core ]; then
    # The verifier uses Ed25519. The tool installs below use the base package only.
    uv sync --locked --extra registry --managed-python --python "$VERIFY_PYTHON"
    set --
else
    uv sync --project .specify/tooling --locked --managed-python --python "$VERIFY_PYTHON"
    uv sync --locked --all-extras --managed-python --python "$VERIFY_PYTHON"
    set -- --all-extras
fi

# A locked sync can bypass the index metadata needed by uv tool install.
cache_inputs=$(mktemp -d)
uv export --locked --no-dev --no-emit-project "$@" --no-header \
    --output-file "$cache_inputs/requirements.txt" >/dev/null
uv pip install --python .venv/bin/python --target "$cache_inputs/packages" \
    --require-hashes -r "$cache_inputs/requirements.txt"
