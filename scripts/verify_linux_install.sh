#!/bin/sh
# Install an existing reviewed Python distribution without a source checkout or Git in Docker.
# ALVEO_LINUX_CACHE must name a trusted offline cache as documented in docs/releases/README.md.
set -eu
case "$#:${4:-}" in
    3:|4:--core) ;;
    *) echo 'Usage: verify_linux_install.sh arm64|amd64 DIST MANIFEST_SHA256 [--core]' >&2; exit 2 ;;
esac
arch=$1
case "$arch" in
    arm64) machine=aarch64 ;;
    amd64) machine=x86_64 ;;
    *) echo 'Choose arm64 or amd64.' >&2; exit 2 ;;
esac
cache="${ALVEO_LINUX_CACHE:-}/$arch/cache.tar"
case "${ALVEO_LINUX_CACHE:-}" in
    /*) ;;
    *) echo 'Supply an absolute ALVEO_LINUX_CACHE.' >&2; exit 2 ;;
esac
if [ ! -f "$cache" ] || [ ! -s "$cache" ]; then
    echo "Missing trusted offline cache for $arch." >&2
    exit 2
fi
package=$2
pin=$3
shift 3
python3 scripts/verify_distribution.py verify "$package" --manifest-sha256 "$pin" "$@" >/dev/null
if [ "$#" = 0 ] && [ ! -f "$package/sidecar-requirements.txt" ]; then
    echo 'Expected the Sidecar dependency inventory. Use --core for a Core build.' >&2
    exit 2
fi

# Never expose the checkout, other host artifacts or private review evidence to the container.
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/dist"
cp scripts/verify_distribution.py scripts/verify_workspace.py "$work/"
cp "$package"/*.whl "$package"/*.tar.gz "$package/SHA256SUMS" "$package/sbom.cdx.json" \
    "$package/constraints.txt" "$work/dist/"
if [ "$#" = 0 ]; then
    cp "$package/sidecar-requirements.txt" "$work/dist/"
fi
python3 scripts/verify_distribution.py verify "$work/dist" --manifest-sha256 "$pin" "$@" >/dev/null

image='ghcr.io/astral-sh/uv:0.13.14-python3.13-trixie-slim@sha256:46bc0916a30aded96609f43290be9dd00e74ebc6e9a6cb70adc021205b17641a'
docker run --rm --platform "linux/$arch" --network=none --pull=never \
    -v "$work:/inputs:ro" -v "$cache:/cache.tar:ro" \
    -e UV_CACHE_DIR=/tmp/cache -e UV_PYTHON_INSTALL_DIR=/tmp/python \
    -e UV_OFFLINE=1 -e UV_PYTHON_DOWNLOADS=never "$image" sh -ec '
    test "$(uname -sm)" = "Linux $1"
    pin=$2
    shift 2
    tar xf /cache.tar -C /tmp
    cd /inputs
    python verify_distribution.py verify dist --manifest-sha256 "$pin" "$@" >&2
    uv venv --managed-python --python 3.13.18 /tmp/check
    uv pip install --python /tmp/check/bin/python --constraints dist/constraints.txt dulwich
    /tmp/check/bin/python verify_distribution.py smoke dist --manifest-sha256 "$pin" \
        --constraints dist/constraints.txt --require-wal "$@"
' sh "$machine" "$pin" "$@"
