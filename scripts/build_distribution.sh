#!/bin/sh
# Run from a reviewed checkout using a pre-populated uv cache.
set -eu
output=${1:?Supply an empty directory for the verification artifacts.}
shift
case "$#:${1:-}" in
    0:|1:--core) ;;
    *) printf '%s\n' 'Usage: build_distribution.sh DIR [--core]' >&2; exit 2 ;;
esac
mkdir -p "$output"
if [ -n "$(ls -A "$output")" ]; then
    printf '%s\n' 'The artifact directory must be empty.' >&2
    exit 2
fi

export_dependencies() {
    uv export --locked --offline --no-dev "$@" --format cyclonedx1.5 \
        --output-file "$output/sbom.cdx.json" >/dev/null
    uv export --locked --offline --no-dev "$@" --no-emit-project --no-hashes --no-header \
        --output-file "$output/constraints.txt" >/dev/null
}

if [ "${1:-}" = --core ]; then
    uv build --offline --no-create-gitignore --out-dir "$output"
    export_dependencies
else
    uv build --offline --out-dir "$output"
    export_dependencies --all-extras
    uv export --locked --offline --no-dev --extra sidecar --no-emit-project --no-header \
        --no-annotate --output-file "$output/sidecar-requirements.txt" >/dev/null
fi
uv run --no-sync --offline python scripts/verify_distribution.py checksums "$output" "$@" \
    > "$output/SHA256SUMS"
