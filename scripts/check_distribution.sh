#!/bin/sh
set -eu

output=${1:?Supply an empty directory for the verification artifacts.}
mkdir -p "$output"
if [ -n "$(ls -A "$output")" ]; then
    printf '%s\n' 'The artifact directory must be empty.' >&2
    exit 2
fi

uv run --locked --extra sidecar --extra mcp --offline ruff check src tests scripts
uv run --locked --extra sidecar --extra mcp --offline ruff format --check src tests scripts
uv run --locked --extra sidecar --extra mcp --offline mypy
uv run --locked --extra sidecar --offline python scripts/export_sidecar_schema.py --check
uv run --locked --extra sidecar --extra mcp --offline pytest -q

uv build --offline --out-dir "$output"
uv export --locked --offline --no-dev --format cyclonedx1.5 \
    --output-file "$output/sbom.cdx.json" >/dev/null
uv export --locked --offline --no-dev --no-emit-project --no-hashes \
    --output-file "$output/constraints.txt" >/dev/null
uv run --locked --offline python scripts/verify_distribution.py checksums "$output" \
    > "$output/SHA256SUMS"
# A fresh tool resolver may need index metadata that locked project sync did not fetch.
uv run --locked --offline python scripts/verify_distribution.py smoke "$output" \
    --constraints "$output/constraints.txt" --require-wal > "$output/installation.jsonl"
